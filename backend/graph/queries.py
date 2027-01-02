import uuid
from collections import Counter
from datetime import date as Date, datetime, timedelta
from typing import Optional

from graph.schema import get_connection
from lang import grouped


def _now() -> str:
    """Local time with its offset, so that the first 10 characters match date.today()."""
    return datetime.now().astimezone().isoformat()


def days_ago(days: int) -> str:
    return (Date.today() - timedelta(days=days)).isoformat()


def create_user(name: str, language: str = "ua", age: Optional[int] = None, user_id: str = "") -> str:
    conn = get_connection()
    user_id = user_id or str(uuid.uuid4())
    conn.execute(
        "CREATE (u:User {id: $id, name: $name, age: $age, language: $lang, created_at: $ts})",
        {"id": user_id, "name": name, "age": age or 0, "lang": language, "ts": _now()},
    )
    return user_id


def get_user(user_id: str) -> Optional[dict]:
    conn = get_connection()
    result = conn.execute(
        "MATCH (u:User {id: $id}) RETURN u.id, u.name, u.age, u.language, u.created_at",
        {"id": user_id},
    )
    row = result.get_next() if result.has_next() else None
    if row is None:
        return None
    return {"id": row[0], "name": row[1], "age": row[2], "language": row[3], "created_at": row[4]}


def user_exists(user_id: str) -> bool:
    return get_user(user_id) is not None


def owns_node(user_id: str, node_id: str) -> bool:
    """True if the record is linked to this user, whatever its type."""
    rows = _query_all(
        get_connection(),
        "MATCH (u:User {id: $uid})-[]->(n) WHERE n.id = $nid RETURN count(n)",
        {"uid": user_id, "nid": node_id},
    )
    return rows[0][0] > 0


def _by_type(rows: list) -> dict[str, list[dict]]:
    records: dict[str, list[dict]] = {}
    for (node,) in rows:
        fields = {k: v for k, v in node.items() if not k.startswith("_") and v is not None}
        records.setdefault(node["_label"], []).append(fields)
    return records


def export_user(user_id: str) -> dict[str, list[dict]]:
    """Every record of the user, grouped by type."""
    conn = get_connection()
    rows = _query_all(conn, "MATCH (u:User {id: $uid})-[]->(n) RETURN n", {"uid": user_id})
    rows += _query_all(
        conn,
        "MATCH (u:User {id: $uid})-[:DID_SESSION]->(:WorkoutSession)-[:LOGGED_EXERCISE]->(n:ExerciseLog) RETURN n",
        {"uid": user_id},
    )
    return _by_type(rows)


def get_records(user_id: str, since: str) -> dict[str, list[dict]]:
    """The records that were made or finished since a day, grouped by type."""
    return _by_type(_query_all(
        get_connection(),
        "MATCH (u:User {id: $uid})-[]->(n) WHERE n.date >= $since OR n.created_at >= $since OR n.done_at >= $since RETURN n",
        {"uid": user_id, "since": since},
    ))


# What a person can correct in a saved record
EDITABLE = {
    "Transaction": {"amount", "currency", "category", "description"},
    "CheckIn": {"sleep_hours", "mood", "energy", "notes"},
    "FoodEntry": {"name", "calories"},
    "LearningSession": {"duration"},
    "WorkoutSession": {"duration", "notes"},
}
CAN_BE_UNKNOWN = {"CheckIn": {"sleep_hours", "mood", "energy"}, "FoodEntry": {"calories"}, "WorkoutSession": {"duration"}}


def change_record(record_id: str, fields: dict) -> bool:
    """False if a record of this kind does not have one of the fields, or cannot be without it."""
    conn = get_connection()
    [[kind]] = _query_all(conn, "MATCH (:User)-[]->(n) WHERE n.id = $id RETURN label(n)", {"id": record_id})
    unknown = {field for field, value in fields.items() if value is None}
    if not fields or not fields.keys() <= EDITABLE.get(kind, set()) or not unknown <= CAN_BE_UNKNOWN.get(kind, set()):
        return False
    conn.execute(
        f"MATCH (n:{kind} {{id: $id}}) SET " + ", ".join(f"n.{field} = ${field}" for field in fields), {"id": record_id, **fields}
    )
    return True


def delete_record(record_id: str) -> None:
    """Any record, whatever its type. A workout takes its exercises with it."""
    conn = get_connection()
    conn.execute("MATCH (:WorkoutSession {id: $id})-[:LOGGED_EXERCISE]->(e:ExerciseLog) DETACH DELETE e", {"id": record_id})
    conn.execute("MATCH (u:User)-[]->(n) WHERE n.id = $id DETACH DELETE n", {"id": record_id})


def delete_user(user_id: str) -> None:
    """Delete the user with every record linked to them."""
    conn = get_connection()
    conn.execute(
        "MATCH (u:User {id: $uid})-[:DID_SESSION]->(:WorkoutSession)-[:LOGGED_EXERCISE]->(e:ExerciseLog) DETACH DELETE e",
        {"uid": user_id},
    )
    conn.execute("MATCH (u:User {id: $uid})-[]->(n) DETACH DELETE n", {"uid": user_id})
    conn.execute("MATCH (u:User {id: $uid}) DETACH DELETE u", {"uid": user_id})


def get_all_users() -> list[dict]:
    conn = get_connection()
    rows = _query_all(conn, "MATCH (u:User) RETURN u.id, u.name, u.language")
    return [{"id": r[0], "name": r[1], "language": r[2]} for r in rows]


def set_user_language(user_id: str, language: str) -> None:
    """The reminders come without a request, so they take the language from here."""
    get_connection().execute(
        "MATCH (u:User {id: $id}) WHERE u.language <> $lang SET u.language = $lang", {"id": user_id, "lang": language}
    )


def add_goal(user_id: str, domain: str, description: str, deadline: str = "", status: str = "active") -> str:
    conn = get_connection()
    goal_id = str(uuid.uuid4())
    conn.execute(
        "CREATE (g:Goal {id: $id, domain: $domain, description: $goal_desc, deadline: $dl, status: $st})",
        {"id": goal_id, "domain": domain, "goal_desc": description, "dl": deadline, "st": status},
    )
    conn.execute(
        "MATCH (u:User {id: $uid}), (g:Goal {id: $gid}) CREATE (u)-[:HAS_GOAL]->(g)",
        {"uid": user_id, "gid": goal_id},
    )
    return goal_id


def get_user_context(user_id: str) -> dict:
    """Full cross-domain context for LLM — health, finance, learning, goals, patterns."""
    conn = get_connection()
    user = get_user(user_id)
    if not user:
        return {}

    goals_result = conn.execute(
        "MATCH (u:User {id: $uid})-[:HAS_GOAL]->(g:Goal) RETURN g.domain, g.description, g.status",
        {"uid": user_id},
    )
    goals = []
    while goals_result.has_next():
        row = goals_result.get_next()
        goals.append({"domain": row[0], "description": row[1], "status": row[2]})

    week = days_ago(6)
    checkins = get_recent_checkins(user_id, since=week)
    sessions = get_learning_sessions(user_id, limit=100, since=week)
    spending = get_spending(user_id, since=week)
    food_entries = get_recent_food_entries(user_id, limit=100, since=days_ago(0))

    health_ctx: dict = {}
    if checkins:
        last_day = [c for c in checkins if c["date"][:10] == checkins[0]["date"][:10]]
        known = {
            "avg_mood": average(checkins, "mood"),
            "avg_sleep": average(checkins, "sleep_hours"),
            "last_sleep": next((c["sleep_hours"] for c in last_day if c["sleep_hours"] is not None), None),
            "last_mood": next((c["mood"] for c in last_day if c["mood"] is not None), None),
        }
        health_ctx = {"recent": checkins, **{k: v for k, v in known.items() if v is not None}}

    learning_ctx: dict = {}
    if sessions:
        learning_ctx["recent"] = sessions
        learning_ctx["total_minutes"] = sum(s["duration"] for s in sessions)
        learning_ctx["session_count"] = len(sessions)

    finance_ctx: dict = {}
    if spending["count"]:
        finance_ctx["total_spent"] = spending_line(spending)
        finance_ctx["top_categories"] = list(spending["by_category"])[:3]
        finance_ctx["transaction_count"] = spending["count"]

    nutrition_ctx: dict = {}
    if food_entries:
        total_kcal = sum(f["calories"] for f in food_entries if f["calories"])
        nutrition_ctx["entries_today"] = len(food_entries)
        nutrition_ctx["total_calories"] = round(total_kcal, 1)

    workout_ctx = get_workout_context(user_id)
    productivity_ctx = get_productivity_context(user_id)
    patterns = _detect_patterns(health_ctx, learning_ctx, finance_ctx)

    return {
        "user": user,
        "goals": goals,
        "health": health_ctx,
        "nutrition": nutrition_ctx,
        "learning": learning_ctx,
        "finance": finance_ctx,
        "workout": workout_ctx,
        "productivity": productivity_ctx,
        "patterns": patterns,
    }


def _detect_patterns(health: dict, learning: dict, finance: dict) -> list[str]:
    """Simple rule-based cross-domain pattern flags."""
    patterns = []

    if health:
        # A value that nobody named is absent, and the average is there whenever the last value is
        if "last_sleep" in health:
            last_sleep = health["last_sleep"]
            if last_sleep < 6:
                patterns.append(f"low_sleep_last_night:{last_sleep}h")
            if last_sleep < health["avg_sleep"] - 1:
                patterns.append("sleep_below_average")
        if "last_mood" in health:
            last_mood = health["last_mood"]
            if last_mood < 5:
                patterns.append(f"low_mood_today:{last_mood}/10")
            if last_mood < health["avg_mood"] - 1.5:
                patterns.append("mood_declining")

    minutes = learning.get("total_minutes", 0)  # a week without sessions has no learning data at all
    if not learning and (health or finance):
        patterns.append("no_learning_this_week")
    elif learning and minutes < 60:
        patterns.append("low_learning_this_week")

    if health.get("last_sleep", 8) < 6 and minutes < 60:
        patterns.append("sleep_learning_risk:poor_sleep_may_reduce_focus")

    if finance and health:
        last_mood = health.get("last_mood", 5)
        if last_mood <= 4 and finance.get("transaction_count", 0) > 3:
            patterns.append("mood_spending_risk:low_mood_with_active_spending")

    return patterns


def _query_all(conn, query: str, params: dict = None) -> list:
    result = conn.execute(query, params or {})
    rows = []
    while result.has_next():
        rows.append(result.get_next())
    return rows


def commit_updates(updates: list[dict]) -> None:
    conn = get_connection()
    for upd in updates:
        if "query" not in upd:
            continue
        conn.execute(upd["query"], upd.get("params", {}))


# --- Learning ---

def get_learning_goals(user_id: str) -> list[dict]:
    conn = get_connection()
    rows = _query_all(
        conn,
        "MATCH (u:User {id: $uid})-[:HAS_GOAL]->(g:Goal {domain: 'learning'}) RETURN g.id, g.description, g.status",
        {"uid": user_id},
    )
    return [{"id": r[0], "description": r[1], "status": r[2]} for r in rows]


def get_learning_sessions(user_id: str, limit: int = 10, since: str = "") -> list[dict]:
    conn = get_connection()
    rows = _query_all(
        conn,
        f"MATCH (u:User {{id: $uid}})-[:COMPLETED]->(s:LearningSession) WHERE s.date >= $since "
        f"RETURN s.duration, s.date, s.topic_id ORDER BY s.date DESC LIMIT {limit}",
        {"uid": user_id, "since": since},
    )
    return [{"duration": r[0], "date": r[1], "topic": r[2] or ""} for r in rows]


def add_learning_session(user_id: str, duration_min: int, topic: str = "", date: str = "") -> str:
    conn = get_connection()
    sid = str(uuid.uuid4())
    conn.execute(
        "CREATE (:LearningSession {id: $id, date: $date, topic_id: $topic, duration: $dur, result: 0.0})",
        {"id": sid, "date": date or _now(), "topic": topic, "dur": duration_min},
    )
    conn.execute(
        "MATCH (u:User {id: $uid}), (s:LearningSession {id: $sid}) CREATE (u)-[:COMPLETED]->(s)",
        {"uid": user_id, "sid": sid},
    )
    return sid


# --- Finance ---

def get_recent_transactions(user_id: str, limit: int = 20, since: str = "") -> list[dict]:
    conn = get_connection()
    rows = _query_all(
        conn,
        f"MATCH (u:User {{id: $uid}})-[:MADE]->(t:Transaction) WHERE t.date >= $since "
        f"RETURN t.amount, t.currency, t.category, t.description, t.date "
        f"ORDER BY t.date DESC LIMIT {limit}",
        {"uid": user_id, "since": since},
    )
    return [{"amount": r[0], "currency": r[1], "category": r[2], "description": r[3], "date": r[4]} for r in rows]


def in_main_currency(transactions: list[dict]) -> list[dict]:
    """Only the most used currency, UAH on a tie: 20 USD and 20 UAH must not become 40."""
    used = Counter(t["currency"] for t in transactions)
    main = max(used, key=lambda currency: (used[currency], currency == "UAH"), default="")
    return [t for t in transactions if t["currency"] == main]


def get_spending(user_id: str, since: str, currency: str = "") -> dict:
    """Totals since a date in one currency, the most used by default, largest category first. The rest is named apart."""
    # ponytail: adds up at most 1000 records, use sum() in Cypher if somebody spends more often
    transactions = get_recent_transactions(user_id, limit=1000, since=since)
    main = in_main_currency(transactions)
    currency = currency or (main[0]["currency"] if main else "UAH")
    by_category, others, count = Counter(), Counter(), 0
    for t in transactions:
        if t["currency"] == currency:
            by_category[t["category"]] += t["amount"]
            count += 1
        else:
            others[t["currency"]] += t["amount"]
    return {
        "currency": currency,
        "by_category": dict(by_category.most_common()),
        "total": round(sum(by_category.values()), 2),
        "count": count,
        "other_currencies": {code: round(amount, 2) for code, amount in others.most_common()},
    }


def spending_line(spending: dict) -> str:
    """The total in words, every currency on its own: "440 UAH + 35 USD"."""
    totals = {spending["currency"]: spending["total"], **spending["other_currencies"]}
    return " + ".join(f"{grouped(amount)} {currency}" for currency, amount in totals.items())


def add_transaction(
    user_id: str, amount: float, currency: str, category: str, description: str, date: str = "", tid: str = ""
) -> str:
    conn = get_connection()
    tid = tid or str(uuid.uuid4())
    conn.execute(
        "CREATE (:Transaction {id: $id, date: $date, amount: $amount, currency: $cur, category: $cat, description: $tx_desc})",
        {"id": tid, "date": date or _now(), "amount": amount, "cur": currency, "cat": category, "tx_desc": description},
    )
    conn.execute(
        "MATCH (u:User {id: $uid}), (t:Transaction {id: $tid}) CREATE (u)-[:MADE]->(t)",
        {"uid": user_id, "tid": tid},
    )
    return tid


# --- Health ---

def get_recent_checkins(user_id: str, limit: int = 1000, since: str = "") -> list[dict]:
    conn = get_connection()
    rows = _query_all(
        conn,
        "MATCH (u:User {id: $uid})-[:LOGGED_CHECKIN]->(c:CheckIn) WHERE c.date >= $since "
        "RETURN c.mood, c.sleep_hours, c.energy, c.date",
        {"uid": user_id, "since": since},
    )
    # "yesterday slept 7 hours" has a date without a time and comes after everything that was written on that day
    newest = sorted(reversed(rows), key=lambda r: (r[3][:10], len(r[3]) == 10, r[3]), reverse=True)[:limit]
    return [{"mood": r[0], "sleep_hours": r[1], "energy": r[2], "date": r[3]} for r in newest]


def by_day(checkins: list[dict], field: str) -> list[float]:
    """One value for each day that has it, the newest first, as the pages count it.

    A night has one length, the last one that was written. The mood of a day is the mean of its records.
    """
    days: dict[str, list] = {}
    for c in checkins:  # the newest first
        if c.get(field) is not None:
            days.setdefault(c.get("date", "")[:10], []).append(c[field])
    return [day[0] if field == "sleep_hours" else sum(day) / len(day) for day in days.values()]


def average(checkins: list[dict], field: str) -> float | None:
    """Mean over the days that have the value. None if there are none."""
    values = by_day(checkins, field)
    return round(sum(values) / len(values), 4 if field == "sleep_hours" else 1) if values else None  # hours are shown to a minute


def add_checkin(
    user_id: str, sleep_hours: float | None, mood: int | None, energy: int | None, notes: str = "", date: str = ""
) -> str:
    """None stands for a value that the user did not name. It is stored as NULL and does not count anywhere."""
    conn = get_connection()
    cid = str(uuid.uuid4())
    conn.execute(
        "CREATE (:CheckIn {id: $id, date: $date, sleep_hours: $sleep, mood: $mood, energy: $energy, notes: $notes})",
        {"id": cid, "date": date or _now(), "sleep": sleep_hours, "mood": mood, "energy": energy, "notes": notes},
    )
    conn.execute(
        "MATCH (u:User {id: $uid}), (c:CheckIn {id: $cid}) CREATE (u)-[:LOGGED_CHECKIN]->(c)",
        {"uid": user_id, "cid": cid},
    )
    return cid


def add_food_entry(
    user_id: str,
    name: str,
    calories: float | None = None,
    protein: float | None = None,
    fat: float | None = None,
    carbs: float | None = None,
    method: str = "manual",
    date: str = "",
) -> str:
    """None stands for a number that nobody knows. It is stored as NULL and does not count as zero."""
    conn = get_connection()
    fid = str(uuid.uuid4())
    conn.execute(
        "CREATE (:FoodEntry {id: $id, date: $date, name: $name, calories: $cal, "
        "protein: $prot, fat: $fat, carbs: $carbs, method: $method})",
        {
            "id": fid, "date": date or _now(), "name": name,
            "cal": calories, "prot": protein, "fat": fat, "carbs": carbs,
            "method": method,
        },
    )
    conn.execute(
        "MATCH (u:User {id: $uid}), (f:FoodEntry {id: $fid}) CREATE (u)-[:LOGGED_FOOD]->(f)",
        {"uid": user_id, "fid": fid},
    )
    return fid


# --- SM-2 Spaced Repetition ---

def get_topic_review(user_id: str, topic_name: str) -> dict | None:
    conn = get_connection()
    rows = _query_all(
        conn,
        "MATCH (u:User {id: $uid})-[:HAS_REVIEW]->(r:TopicReview) WHERE lower(r.topic_name) = $topic "
        "RETURN r.id, r.topic_name, r.ease_factor, r.interval_days, r.repetitions, "
        "r.next_review_date, r.last_review_date",
        {"uid": user_id, "topic": topic_name.lower()},
    )
    if not rows:
        return None
    r = rows[0]
    return {
        "id": r[0], "topic_name": r[1], "ease_factor": r[2],
        "interval_days": r[3], "repetitions": r[4],
        "next_review_date": r[5], "last_review_date": r[6],
    }


def upsert_topic_review(user_id: str, topic_name: str, quality: int) -> dict:
    """Create or update SM-2 schedule for a topic after a study session."""
    from ml.sm2 import sm2_next, next_review_date as _next_date
    from datetime import date

    topic_name = topic_name.strip()
    existing = get_topic_review(user_id, topic_name)  # "sql" and "SQL" are one topic
    today = date.today().isoformat()
    conn = get_connection()

    if existing:
        # More sessions on the same day are one repetition. A topic that was forgotten still starts again.
        if existing["last_review_date"] == today and quality >= 3:
            return existing
        ef, interval, reps = sm2_next(
            existing["ease_factor"], existing["interval_days"],
            existing["repetitions"], quality,
        )
        nrd = _next_date(interval)
        conn.execute(
            "MATCH (r:TopicReview {id: $id}) SET r.ease_factor = $ef, "
            "r.interval_days = $iv, r.repetitions = $reps, "
            "r.next_review_date = $nrd, r.last_review_date = $today",
            {"id": existing["id"], "ef": ef, "iv": interval, "reps": reps,
             "nrd": nrd, "today": today},
        )
        return {**existing, "ease_factor": ef, "interval_days": interval,
                "repetitions": reps, "next_review_date": nrd, "last_review_date": today}
    else:
        ef, interval, reps = sm2_next(2.5, 0, 0, quality)
        nrd = _next_date(interval)
        rid = str(uuid.uuid4())
        conn.execute(
            "CREATE (:TopicReview {id: $id, topic_name: $topic, ease_factor: $ef, "
            "interval_days: $iv, repetitions: $reps, next_review_date: $nrd, last_review_date: $today})",
            {"id": rid, "topic": topic_name, "ef": ef, "iv": interval, "reps": reps,
             "nrd": nrd, "today": today},
        )
        conn.execute(
            "MATCH (u:User {id: $uid}), (r:TopicReview {id: $rid}) CREATE (u)-[:HAS_REVIEW]->(r)",
            {"uid": user_id, "rid": rid},
        )
        return {"id": rid, "topic_name": topic_name, "ease_factor": ef,
                "interval_days": interval, "repetitions": reps,
                "next_review_date": nrd, "last_review_date": today}


def get_due_reviews(user_id: str) -> list[dict]:
    """Return topics due for review today or overdue."""
    from datetime import date
    from ml.sm2 import days_until_review

    conn = get_connection()
    today = date.today().isoformat()
    rows = _query_all(
        conn,
        "MATCH (u:User {id: $uid})-[:HAS_REVIEW]->(r:TopicReview) "
        "WHERE r.next_review_date <= $today "
        "RETURN r.topic_name, r.next_review_date, r.interval_days, r.repetitions "
        "ORDER BY r.next_review_date ASC",
        {"uid": user_id, "today": today},
    )
    return [
        {
            "topic_name": r[0],
            "next_review_date": r[1],
            "interval_days": r[2],
            "repetitions": r[3],
            "days_overdue": -days_until_review(r[1]),
        }
        for r in rows
    ]


def get_all_topic_reviews(user_id: str) -> list[dict]:
    """All topics with their SM-2 schedule."""
    conn = get_connection()
    rows = _query_all(
        conn,
        "MATCH (u:User {id: $uid})-[:HAS_REVIEW]->(r:TopicReview) "
        "RETURN r.topic_name, r.ease_factor, r.interval_days, r.repetitions, "
        "r.next_review_date, r.last_review_date "
        "ORDER BY r.next_review_date ASC",
        {"uid": user_id},
    )
    from ml.sm2 import days_until_review
    return [
        {
            "topic_name": r[0], "ease_factor": r[1], "interval_days": r[2],
            "repetitions": r[3], "next_review_date": r[4], "last_review_date": r[5],
            "days_until": days_until_review(r[4]),
        }
        for r in rows
    ]


def set_budget(user_id: str, category: str, limit_amount: float, period: str = "monthly") -> str:
    conn = get_connection()
    # Remove existing budget for this category
    existing = _query_all(conn,
        "MATCH (u:User {id: $uid})-[:HAS_BUDGET]->(b:Budget {category: $cat}) RETURN b.id",
        {"uid": user_id, "cat": category})
    for row in existing:
        conn.execute("MATCH (b:Budget {id: $id}) DETACH DELETE b", {"id": row[0]})

    bid = str(uuid.uuid4())
    conn.execute(
        "CREATE (:Budget {id: $id, category: $cat, limit_amount: $lim, period: $period})",
        {"id": bid, "cat": category, "lim": limit_amount, "period": period},
    )
    conn.execute(
        "MATCH (u:User {id: $uid}), (b:Budget {id: $bid}) CREATE (u)-[:HAS_BUDGET]->(b)",
        {"uid": user_id, "bid": bid},
    )
    return bid


def get_budgets(user_id: str) -> list[dict]:
    conn = get_connection()
    rows = _query_all(conn,
        "MATCH (u:User {id: $uid})-[:HAS_BUDGET]->(b:Budget) RETURN b.id, b.category, b.limit_amount, b.period",
        {"uid": user_id})
    return [{"id": r[0], "category": r[1], "limit_amount": r[2], "period": r[3]} for r in rows]


def delete_budget(user_id: str, category: str) -> None:
    conn = get_connection()
    rows = _query_all(conn,
        "MATCH (u:User {id: $uid})-[:HAS_BUDGET]->(b:Budget {category: $cat}) RETURN b.id",
        {"uid": user_id, "cat": category})
    for row in rows:
        conn.execute("MATCH (b:Budget {id: $id}) DETACH DELETE b", {"id": row[0]})


def get_workout_context(user_id: str) -> dict:
    sessions = get_recent_workout_sessions(user_id, limit=7)
    programs = get_workout_programs(user_id)
    active = next((p for p in programs if p.get("is_active")), None)
    ctx: dict = {}
    if sessions:
        ctx["session_count"] = len(sessions)
        ctx["last_session_date"] = sessions[0]["date"]
        ctx["total_duration"] = total_minutes(sessions)
    if active:
        ctx["active_program"] = active["name"]
        ctx["program_goal"] = active["goal"]
    return ctx


def get_productivity_context(user_id: str) -> dict:
    tasks = get_tasks(user_id, status="active")
    pomodoros = get_pomodoros_today(user_id)
    ctx: dict = {}
    if tasks:
        ctx["active_tasks"] = len(tasks)
        high = [t for t in tasks if t["priority"] >= 4]
        ctx["high_priority_tasks"] = len(high)
    if pomodoros:
        ctx["pomodoros_today"] = len(pomodoros)
        ctx["focus_minutes_today"] = sum(p["duration"] for p in pomodoros if p["completed"])
    return ctx


def get_recent_food_entries(user_id: str, limit: int = 10, since: str = "") -> list[dict]:
    conn = get_connection()
    rows = _query_all(
        conn,
        f"MATCH (u:User {{id: $uid}})-[:LOGGED_FOOD]->(f:FoodEntry) WHERE f.date >= $since "
        f"RETURN f.name, f.calories, f.protein, f.fat, f.carbs, f.date "
        f"ORDER BY f.date DESC LIMIT {limit}",
        {"uid": user_id, "since": since},
    )
    return [
        {"name": r[0], "calories": r[1], "protein": r[2], "fat": r[3], "carbs": r[4], "date": r[5]}
        for r in rows
    ]


# --- Workout ---

def create_workout_program(
    user_id: str,
    name: str,
    goal: str,
    days_per_week: int,
    equipment: str,
    level: str,
    duration_min: int = 60,
) -> str:
    conn = get_connection()
    # Deactivate existing programs
    existing = _query_all(conn,
        "MATCH (u:User {id: $uid})-[:HAS_PROGRAM]->(p:WorkoutProgram) RETURN p.id",
        {"uid": user_id})
    for row in existing:
        conn.execute("MATCH (p:WorkoutProgram {id: $id}) SET p.is_active = false", {"id": row[0]})

    pid = str(uuid.uuid4())
    conn.execute(
        "CREATE (:WorkoutProgram {id: $id, name: $name, goal: $goal, days_per_week: $days, "
        "equipment: $eq, level: $level, duration_min: $dur, created_at: $ts, is_active: true})",
        {"id": pid, "name": name, "goal": goal, "days": days_per_week,
         "eq": equipment, "level": level, "dur": duration_min, "ts": _now()},
    )
    conn.execute(
        "MATCH (u:User {id: $uid}), (p:WorkoutProgram {id: $pid}) CREATE (u)-[:HAS_PROGRAM]->(p)",
        {"uid": user_id, "pid": pid},
    )
    return pid


def get_workout_programs(user_id: str) -> list[dict]:
    conn = get_connection()
    rows = _query_all(conn,
        "MATCH (u:User {id: $uid})-[:HAS_PROGRAM]->(p:WorkoutProgram) "
        "RETURN p.id, p.name, p.goal, p.days_per_week, p.equipment, p.level, p.duration_min, p.is_active, p.created_at "
        "ORDER BY p.created_at DESC",
        {"uid": user_id})
    return [
        {"id": r[0], "name": r[1], "goal": r[2], "days_per_week": r[3],
         "equipment": r[4], "level": r[5], "duration_min": r[6], "is_active": r[7], "created_at": r[8]}
        for r in rows
    ]


def get_active_workout_program(user_id: str) -> Optional[dict]:
    programs = get_workout_programs(user_id)
    return next((p for p in programs if p.get("is_active")), None)


def add_workout_session(
    user_id: str,
    duration: int | None = None,
    notes: str = "",
    rating: int = 0,
    program_id: str = "",
    date: str = "",
) -> str:
    """Without a duration it is stored as NULL and does not count in the minutes of the week."""
    conn = get_connection()
    sid = str(uuid.uuid4())
    conn.execute(
        "CREATE (:WorkoutSession {id: $id, date: $date, program_id: $pid, duration: $dur, notes: $notes, rating: $rating})",
        {"id": sid, "date": date or _now(), "pid": program_id, "dur": duration, "notes": notes, "rating": rating},
    )
    conn.execute(
        "MATCH (u:User {id: $uid}), (s:WorkoutSession {id: $sid}) CREATE (u)-[:DID_SESSION]->(s)",
        {"uid": user_id, "sid": sid},
    )
    return sid


def set_workout_notes(session_id: str, notes: str) -> None:
    get_connection().execute("MATCH (s:WorkoutSession {id: $sid}) SET s.notes = $notes", {"sid": session_id, "notes": notes})


def add_exercise_log(
    session_id: str,
    exercise_name: str,
    sets: int = 0,
    reps: str = "",
    weight: str = "0",
    rpe: float = 0.0,
) -> str:
    conn = get_connection()
    eid = str(uuid.uuid4())
    conn.execute(
        "CREATE (:ExerciseLog {id: $id, session_id: $sid, exercise_name: $name, "
        "sets: $sets, reps: $reps, weight: $weight, rpe: $rpe})",
        {"id": eid, "sid": session_id, "name": exercise_name,
         "sets": sets, "reps": reps, "weight": weight, "rpe": rpe},
    )
    conn.execute(
        "MATCH (s:WorkoutSession {id: $sid}), (e:ExerciseLog {id: $eid}) CREATE (s)-[:LOGGED_EXERCISE]->(e)",
        {"sid": session_id, "eid": eid},
    )
    return eid


def get_recent_workout_sessions(user_id: str, limit: int = 10) -> list[dict]:
    conn = get_connection()
    rows = _query_all(conn,
        f"MATCH (u:User {{id: $uid}})-[:DID_SESSION]->(s:WorkoutSession) "
        f"RETURN s.id, s.date, s.duration, s.notes, s.rating "
        f"ORDER BY s.date DESC LIMIT {limit}",
        {"uid": user_id})
    return [{"id": r[0], "date": r[1], "duration": r[2], "notes": r[3], "rating": r[4]} for r in rows]


def total_minutes(sessions: list[dict]) -> int | None:
    """Minutes of the sessions with a known duration. None if there are sessions but nobody named how long."""
    known = [s["duration"] for s in sessions if s["duration"] is not None]
    return sum(known) if known or not sessions else None


def get_session_exercises(session_id: str) -> list[dict]:
    conn = get_connection()
    rows = _query_all(conn,
        "MATCH (s:WorkoutSession {id: $sid})-[:LOGGED_EXERCISE]->(e:ExerciseLog) "
        "RETURN e.exercise_name, e.sets, e.reps, e.weight, e.rpe",
        {"sid": session_id})
    return [{"name": r[0], "sets": r[1], "reps": r[2], "weight": r[3], "rpe": r[4]} for r in rows]


# --- Productivity ---

def add_task(
    user_id: str,
    title: str,
    priority: int = 3,
    due_date: str = "",
    project: str = "",
    domain: str = "general",
) -> str:
    conn = get_connection()
    tid = str(uuid.uuid4())
    conn.execute(
        "CREATE (:Task {id: $id, title: $title, priority: $priority, status: 'active', "
        "due_date: $due, project: $project, domain: $domain, created_at: $ts})",
        {"id": tid, "title": title, "priority": priority, "due": due_date,
         "project": project, "domain": domain, "ts": _now()},
    )
    conn.execute(
        "MATCH (u:User {id: $uid}), (t:Task {id: $tid}) CREATE (u)-[:HAS_TASK]->(t)",
        {"uid": user_id, "tid": tid},
    )
    return tid


def get_tasks(user_id: str, status: str = "active") -> list[dict]:
    conn = get_connection()
    rows = _query_all(conn,
        "MATCH (u:User {id: $uid})-[:HAS_TASK]->(t:Task {status: $status}) "
        "RETURN t.id, t.title, t.priority, t.status, t.due_date, t.project, t.domain, t.created_at "
        "ORDER BY t.priority DESC, t.created_at ASC",
        {"uid": user_id, "status": status})
    return [
        {"id": r[0], "title": r[1], "priority": r[2], "status": r[3],
         "due_date": r[4], "project": r[5], "domain": r[6], "created_at": r[7]}
        for r in rows
    ]


def update_task_status(task_id: str, status: str, done_at: str = "") -> None:
    conn = get_connection()
    conn.execute(
        "MATCH (t:Task {id: $id}) SET t.status = $status, t.done_at = $done",
        {"id": task_id, "status": status, "done": (done_at or _now()) if status == "done" else None},
    )


def add_project(user_id: str, name: str, description: str = "", deadline: str = "") -> str:
    conn = get_connection()
    pid = str(uuid.uuid4())
    conn.execute(
        "CREATE (:Project {id: $id, name: $name, description: $proj_desc, status: 'active', "
        "deadline: $dl, created_at: $ts})",
        {"id": pid, "name": name, "proj_desc": description, "dl": deadline, "ts": _now()},
    )
    conn.execute(
        "MATCH (u:User {id: $uid}), (p:Project {id: $pid}) CREATE (u)-[:HAS_PROJECT]->(p)",
        {"uid": user_id, "pid": pid},
    )
    return pid


def get_projects(user_id: str) -> list[dict]:
    conn = get_connection()
    rows = _query_all(conn,
        "MATCH (u:User {id: $uid})-[:HAS_PROJECT]->(p:Project) "
        "RETURN p.id, p.name, p.description, p.status, p.deadline, p.created_at "
        "ORDER BY p.created_at DESC",
        {"uid": user_id})
    return [{"id": r[0], "name": r[1], "description": r[2], "status": r[3], "deadline": r[4], "created_at": r[5]}
            for r in rows]


def add_pomodoro(user_id: str, task_id: str = "", duration: int = 25, completed: bool = True, date: str = "") -> str:
    conn = get_connection()
    pid = str(uuid.uuid4())
    conn.execute(
        "CREATE (:PomodoroSession {id: $id, date: $date, task_id: $tid, duration: $dur, completed: $done})",
        {"id": pid, "date": date or _now(), "tid": task_id, "dur": duration, "done": completed},
    )
    conn.execute(
        "MATCH (u:User {id: $uid}), (ps:PomodoroSession {id: $pid}) CREATE (u)-[:DID_POMODORO]->(ps)",
        {"uid": user_id, "pid": pid},
    )
    return pid


def get_pomodoros_today(user_id: str) -> list[dict]:
    from datetime import date
    today = date.today().isoformat()
    conn = get_connection()
    rows = _query_all(conn,
        "MATCH (u:User {id: $uid})-[:DID_POMODORO]->(ps:PomodoroSession) "
        "WHERE ps.date STARTS WITH $today "
        "RETURN ps.id, ps.task_id, ps.duration, ps.completed, ps.date",
        {"uid": user_id, "today": today})
    return [{"id": r[0], "task_id": r[1], "duration": r[2], "completed": r[3], "date": r[4]} for r in rows]


# --- Reflection ---

def add_journal_entry(
    user_id: str, text: str, mood: int | None = None, energy: int | None = None, tags: str = "", date: str = ""
) -> str:
    conn = get_connection()
    eid = str(uuid.uuid4())
    conn.execute(
        "CREATE (:JournalEntry {id: $id, date: $date, text: $text, mood: $mood, energy: $energy, tags: $tags})",
        {"id": eid, "date": date or _now(), "text": text, "mood": mood, "energy": energy, "tags": tags},
    )
    conn.execute(
        "MATCH (u:User {id: $uid}), (j:JournalEntry {id: $eid}) CREATE (u)-[:WROTE]->(j)",
        {"uid": user_id, "eid": eid},
    )
    return eid


def get_journal_entries(user_id: str, limit: int = 10) -> list[dict]:
    conn = get_connection()
    rows = _query_all(conn,
        f"MATCH (u:User {{id: $uid}})-[:WROTE]->(j:JournalEntry) "
        f"RETURN j.id, j.date, j.text, j.mood, j.energy, j.tags "
        f"ORDER BY j.date DESC LIMIT {limit}",
        {"uid": user_id})
    return [{"id": r[0], "date": r[1], "text": r[2], "mood": r[3], "energy": r[4], "tags": r[5]} for r in rows]


def add_gratitude_entry(user_id: str, item1: str, item2: str = "", item3: str = "", date: str = "") -> str:
    conn = get_connection()
    gid = str(uuid.uuid4())
    conn.execute(
        "CREATE (:GratitudeEntry {id: $id, date: $date, item1: $i1, item2: $i2, item3: $i3})",
        {"id": gid, "date": date or _now(), "i1": item1, "i2": item2, "i3": item3},
    )
    conn.execute(
        "MATCH (u:User {id: $uid}), (g:GratitudeEntry {id: $gid}) CREATE (u)-[:GRATEFUL]->(g)",
        {"uid": user_id, "gid": gid},
    )
    return gid


def get_gratitude_entries(user_id: str, limit: int = 7) -> list[dict]:
    conn = get_connection()
    rows = _query_all(conn,
        f"MATCH (u:User {{id: $uid}})-[:GRATEFUL]->(g:GratitudeEntry) "
        f"RETURN g.id, g.date, g.item1, g.item2, g.item3 "
        f"ORDER BY g.date DESC LIMIT {limit}",
        {"uid": user_id})
    return [{"id": r[0], "date": r[1], "item1": r[2], "item2": r[3], "item3": r[4]} for r in rows]


def add_weekly_review(
    user_id: str, week: str, wins: str, challenges: str, focus: str, ai_summary: str = ""
) -> str:
    conn = get_connection()
    rid = str(uuid.uuid4())
    conn.execute(
        "CREATE (:WeeklyReview {id: $id, week: $week, wins: $wins, challenges: $ch, focus: $focus, ai_summary: $ai, created_at: $ts})",
        {"id": rid, "week": week, "wins": wins, "ch": challenges, "focus": focus, "ai": ai_summary, "ts": _now()},
    )
    conn.execute(
        "MATCH (u:User {id: $uid}), (r:WeeklyReview {id: $rid}) CREATE (u)-[:REVIEWED]->(r)",
        {"uid": user_id, "rid": rid},
    )
    return rid


def get_weekly_reviews(user_id: str, limit: int = 5) -> list[dict]:
    conn = get_connection()
    rows = _query_all(conn,
        f"MATCH (u:User {{id: $uid}})-[:REVIEWED]->(r:WeeklyReview) "
        f"RETURN r.id, r.week, r.wins, r.challenges, r.focus, r.ai_summary, r.created_at "
        f"ORDER BY r.created_at DESC LIMIT {limit}",
        {"uid": user_id})
    return [{"id": r[0], "week": r[1], "wins": r[2], "challenges": r[3],
             "focus": r[4], "ai_summary": r[5], "created_at": r[6]} for r in rows]


# --- Relationships ---

def add_contact(
    user_id: str, name: str, relationship_type: str = "friend",
    birthday: str = "", notes: str = "", tags: str = "",
) -> str:
    conn = get_connection()
    cid = str(uuid.uuid4())
    conn.execute(
        "CREATE (:Contact {id: $id, name: $name, relationship_type: $rtype, "
        "birthday: $bday, notes: $notes, tags: $tags, created_at: $ts})",
        {"id": cid, "name": name, "rtype": relationship_type,
         "bday": birthday, "notes": notes, "tags": tags, "ts": _now()},
    )
    conn.execute(
        "MATCH (u:User {id: $uid}), (c:Contact {id: $cid}) CREATE (u)-[:KNOWS]->(c)",
        {"uid": user_id, "cid": cid},
    )
    return cid


def get_contacts(user_id: str) -> list[dict]:
    conn = get_connection()
    rows = _query_all(conn,
        "MATCH (u:User {id: $uid})-[:KNOWS]->(c:Contact) "
        "RETURN c.id, c.name, c.relationship_type, c.birthday, c.notes, c.tags, c.created_at "
        "ORDER BY c.name ASC",
        {"uid": user_id})
    talks = dict(_query_all(conn, "MATCH (u:User {id: $uid})-[:HAD_INTERACTION]->(i:Interaction) RETURN i.contact_id, max(i.date)", {"uid": user_id}))
    return [{"id": r[0], "name": r[1], "relationship_type": r[2],
             "birthday": r[3], "notes": r[4], "tags": r[5], "created_at": r[6], "last_talk": talks.get(r[0], "")} for r in rows]


def delete_contact(contact_id: str) -> None:
    conn = get_connection()
    conn.execute("MATCH (c:Contact {id: $id}) DETACH DELETE c", {"id": contact_id})


def add_interaction(user_id: str, contact_id: str, note: str, interaction_type: str = "general", date: str = "") -> str:
    conn = get_connection()
    iid = str(uuid.uuid4())
    conn.execute(
        "CREATE (:Interaction {id: $id, contact_id: $cid, date: $date, note: $note, interaction_type: $itype})",
        {"id": iid, "cid": contact_id, "date": date or _now()[:10], "note": note, "itype": interaction_type},
    )
    conn.execute(
        "MATCH (u:User {id: $uid}), (i:Interaction {id: $iid}) CREATE (u)-[:HAD_INTERACTION]->(i)",
        {"uid": user_id, "iid": iid},
    )
    return iid


def get_interactions(user_id: str, contact_id: str, limit: int = 5) -> list[dict]:
    conn = get_connection()
    rows = _query_all(conn,
        "MATCH (u:User {id: $uid})-[:HAD_INTERACTION]->(i:Interaction {contact_id: $cid}) "
        "RETURN i.id, i.date, i.note, i.interaction_type "
        "ORDER BY i.date DESC LIMIT " + str(limit),
        {"uid": user_id, "cid": contact_id})
    return [{"id": r[0], "date": r[1], "note": r[2], "interaction_type": r[3]} for r in rows]


# --- Career ---

def add_career_skill(user_id: str, name: str, level: int = 5, category: str = "general") -> str:
    conn = get_connection()
    from datetime import date
    sid = str(uuid.uuid4())
    conn.execute(
        "CREATE (:CareerSkill {id: $id, name: $name, level: $level, category: $cat, last_used: $lu})",
        {"id": sid, "name": name, "level": level, "cat": category, "lu": date.today().isoformat()},
    )
    conn.execute(
        "MATCH (u:User {id: $uid}), (s:CareerSkill {id: $sid}) CREATE (u)-[:HAS_CAREER_SKILL]->(s)",
        {"uid": user_id, "sid": sid},
    )
    return sid


def get_career_skills(user_id: str) -> list[dict]:
    conn = get_connection()
    rows = _query_all(conn,
        "MATCH (u:User {id: $uid})-[:HAS_CAREER_SKILL]->(s:CareerSkill) "
        "RETURN s.id, s.name, s.level, s.category, s.last_used "
        "ORDER BY s.level DESC, s.name ASC",
        {"uid": user_id})
    return [{"id": r[0], "name": r[1], "level": r[2], "category": r[3], "last_used": r[4]} for r in rows]


def update_career_skill_level(skill_id: str, level: int) -> None:
    conn = get_connection()
    from datetime import date
    conn.execute(
        "MATCH (s:CareerSkill {id: $id}) SET s.level = $level, s.last_used = $lu",
        {"id": skill_id, "level": level, "lu": date.today().isoformat()},
    )


def add_achievement(
    user_id: str, title: str, description: str = "", impact: str = "", skills_used: str = ""
) -> str:
    conn = get_connection()
    from datetime import date
    aid = str(uuid.uuid4())
    conn.execute(
        "CREATE (:Achievement {id: $id, title: $title, description: $ach_desc, "
        "date: $date, impact: $impact, skills_used: $skills})",
        {"id": aid, "title": title, "ach_desc": description,
         "date": date.today().isoformat(), "impact": impact, "skills": skills_used},
    )
    conn.execute(
        "MATCH (u:User {id: $uid}), (a:Achievement {id: $aid}) CREATE (u)-[:HAS_ACHIEVEMENT]->(a)",
        {"uid": user_id, "aid": aid},
    )
    return aid


def get_achievements(user_id: str, limit: int = 20) -> list[dict]:
    conn = get_connection()
    rows = _query_all(conn,
        f"MATCH (u:User {{id: $uid}})-[:HAS_ACHIEVEMENT]->(a:Achievement) "
        f"RETURN a.id, a.title, a.description, a.date, a.impact, a.skills_used "
        f"ORDER BY a.date DESC LIMIT {limit}",
        {"uid": user_id})
    return [{"id": r[0], "title": r[1], "description": r[2],
             "date": r[3], "impact": r[4], "skills_used": r[5]} for r in rows]


# --- Job Applications ---

def add_job_application(
    user_id: str, company: str, position: str,
    salary: str = "", notes: str = "",
) -> str:
    from datetime import date
    conn = get_connection()
    jid = str(uuid.uuid4())
    today = date.today().isoformat()
    conn.execute(
        "CREATE (:JobApplication {id: $id, company: $company, position: $pos, "
        "salary: $salary, status: $status, applied_date: $date, notes: $notes})",
        {"id": jid, "company": company, "pos": position,
         "salary": salary, "status": "applied", "date": today, "notes": notes},
    )
    conn.execute(
        "MATCH (u:User {id: $uid}), (j:JobApplication {id: $jid}) CREATE (u)-[:APPLIED_TO]->(j)",
        {"uid": user_id, "jid": jid},
    )
    return jid


def get_job_applications(user_id: str, limit: int = 20) -> list[dict]:
    conn = get_connection()
    rows = _query_all(conn,
        f"MATCH (u:User {{id: $uid}})-[:APPLIED_TO]->(j:JobApplication) "
        f"RETURN j.id, j.company, j.position, j.salary, j.status, j.applied_date, j.notes "
        f"ORDER BY j.applied_date DESC LIMIT {limit}",
        {"uid": user_id})
    return [{"id": r[0], "company": r[1], "position": r[2],
             "salary": r[3], "status": r[4], "applied_date": r[5], "notes": r[6]} for r in rows]


def update_job_application_status(job_id: str, status: str) -> None:
    conn = get_connection()
    conn.execute(
        "MATCH (j:JobApplication {id: $id}) SET j.status = $status",
        {"id": job_id, "status": status},
    )


# --- Subscriptions ---

def add_subscription(
    user_id: str, name: str, amount: float, currency: str = "UAH",
    billing_cycle: str = "monthly", category: str = "entertainment",
    next_billing: str = "",
) -> str:
    conn = get_connection()
    sid = str(uuid.uuid4())
    conn.execute(
        "CREATE (:Subscription {id: $id, name: $name, amount: $amount, currency: $cur, "
        "billing_cycle: $cycle, category: $cat, next_billing: $nb, is_active: true})",
        {"id": sid, "name": name, "amount": amount, "cur": currency,
         "cycle": billing_cycle, "cat": category, "nb": next_billing},
    )
    conn.execute(
        "MATCH (u:User {id: $uid}), (s:Subscription {id: $sid}) CREATE (u)-[:HAS_SUBSCRIPTION]->(s)",
        {"uid": user_id, "sid": sid},
    )
    return sid


def get_subscriptions(user_id: str, active_only: bool = True) -> list[dict]:
    conn = get_connection()
    where = "WHERE s.is_active = true" if active_only else ""
    rows = _query_all(conn,
        f"MATCH (u:User {{id: $uid}})-[:HAS_SUBSCRIPTION]->(s:Subscription) {where} "
        f"RETURN s.id, s.name, s.amount, s.currency, s.billing_cycle, s.category, s.next_billing, s.is_active "
        f"ORDER BY s.amount DESC",
        {"uid": user_id})
    return [{"id": r[0], "name": r[1], "amount": r[2], "currency": r[3],
             "billing_cycle": r[4], "category": r[5], "next_billing": r[6], "is_active": r[7]}
            for r in rows]


def deactivate_subscription(sub_id: str) -> None:
    conn = get_connection()
    conn.execute("MATCH (s:Subscription {id: $id}) SET s.is_active = false", {"id": sub_id})


# --- Goals ---

def add_life_goal(
    user_id: str, title: str, description: str = "",
    category: str = "personal", target_date: str = ""
) -> str:
    conn = get_connection()
    gid = str(uuid.uuid4())
    conn.execute(
        "CREATE (:LifeGoal {id: $id, title: $title, description: $goal_desc, "
        "category: $cat, status: $status, target_date: $td, created_at: $ts})",
        {"id": gid, "title": title, "goal_desc": description, "cat": category,
         "status": "active", "td": target_date, "ts": _now()},
    )
    conn.execute(
        "MATCH (u:User {id: $uid}), (g:LifeGoal {id: $gid}) CREATE (u)-[:HAS_LIFE_GOAL]->(g)",
        {"uid": user_id, "gid": gid},
    )
    return gid


def get_life_goals(user_id: str) -> list[dict]:
    conn = get_connection()
    rows = _query_all(conn,
        "MATCH (u:User {id: $uid})-[:HAS_LIFE_GOAL]->(g:LifeGoal) "
        "RETURN g.id, g.title, g.description, g.category, g.status, g.target_date, g.created_at "
        "ORDER BY g.created_at DESC",
        {"uid": user_id})
    return [{"id": r[0], "title": r[1], "description": r[2],
             "category": r[3], "status": r[4], "target_date": r[5], "created_at": r[6]} for r in rows]


def update_life_goal_status(goal_id: str, status: str) -> None:
    conn = get_connection()
    conn.execute("MATCH (g:LifeGoal {id: $id}) SET g.status = $status", {"id": goal_id, "status": status})


def add_bucket_item(
    user_id: str, title: str, category: str = "adventure", notes: str = ""
) -> str:
    conn = get_connection()
    bid = str(uuid.uuid4())
    conn.execute(
        "CREATE (:BucketItem {id: $id, title: $title, category: $cat, "
        "status: $status, completed_date: $cd, notes: $notes, created_at: $ts})",
        {"id": bid, "title": title, "cat": category,
         "status": "pending", "cd": "", "notes": notes, "ts": _now()},
    )
    conn.execute(
        "MATCH (u:User {id: $uid}), (b:BucketItem {id: $bid}) CREATE (u)-[:HAS_BUCKET_ITEM]->(b)",
        {"uid": user_id, "bid": bid},
    )
    return bid


def get_bucket_items(user_id: str) -> list[dict]:
    conn = get_connection()
    rows = _query_all(conn,
        "MATCH (u:User {id: $uid})-[:HAS_BUCKET_ITEM]->(b:BucketItem) "
        "RETURN b.id, b.title, b.category, b.status, b.completed_date, b.notes, b.created_at "
        "ORDER BY b.created_at DESC",
        {"uid": user_id})
    return [{"id": r[0], "title": r[1], "category": r[2],
             "status": r[3], "completed_date": r[4], "notes": r[5], "created_at": r[6]} for r in rows]


def complete_bucket_item(item_id: str) -> None:
    conn = get_connection()
    from datetime import date
    conn.execute(
        "MATCH (b:BucketItem {id: $id}) SET b.status = $status, b.completed_date = $cd",
        {"id": item_id, "status": "done", "cd": date.today().isoformat()},
    )


# --- Net Worth ---

def add_asset(
    user_id: str, name: str, category: str = "other", value: float = 0.0,
    currency: str = "UAH", notes: str = "",
) -> str:
    conn = get_connection()
    aid = str(uuid.uuid4())
    conn.execute(
        "CREATE (:Asset {id: $id, name: $name, category: $cat, value: $val, "
        "currency: $cur, notes: $notes, updated_at: $ts})",
        {"id": aid, "name": name, "cat": category, "val": value,
         "cur": currency, "notes": notes, "ts": _now()},
    )
    conn.execute(
        "MATCH (u:User {id: $uid}), (a:Asset {id: $aid}) CREATE (u)-[:HAS_ASSET]->(a)",
        {"uid": user_id, "aid": aid},
    )
    return aid


def get_assets(user_id: str) -> list[dict]:
    conn = get_connection()
    rows = _query_all(conn,
        "MATCH (u:User {id: $uid})-[:HAS_ASSET]->(a:Asset) "
        "RETURN a.id, a.name, a.category, a.value, a.currency, a.notes, a.updated_at "
        "ORDER BY a.value DESC",
        {"uid": user_id})
    return [{"id": r[0], "name": r[1], "category": r[2], "value": r[3],
             "currency": r[4], "notes": r[5], "updated_at": r[6]} for r in rows]


def update_asset_value(asset_id: str, value: float) -> None:
    conn = get_connection()
    conn.execute(
        "MATCH (a:Asset {id: $id}) SET a.value = $val, a.updated_at = $ts",
        {"id": asset_id, "val": value, "ts": _now()},
    )


def delete_asset(asset_id: str) -> None:
    conn = get_connection()
    conn.execute("MATCH (a:Asset {id: $id}) DETACH DELETE a", {"id": asset_id})


def add_debt(
    user_id: str, name: str, category: str = "loan", amount: float = 0.0,
    currency: str = "UAH", interest_rate: float = 0.0, due_date: str = "",
) -> str:
    conn = get_connection()
    did = str(uuid.uuid4())
    conn.execute(
        "CREATE (:Debt {id: $id, name: $name, category: $cat, amount: $amt, "
        "currency: $cur, interest_rate: $ir, due_date: $dd, is_paid: false, created_at: $ts})",
        {"id": did, "name": name, "cat": category, "amt": amount,
         "cur": currency, "ir": interest_rate, "dd": due_date, "ts": _now()},
    )
    conn.execute(
        "MATCH (u:User {id: $uid}), (d:Debt {id: $did}) CREATE (u)-[:HAS_DEBT]->(d)",
        {"uid": user_id, "did": did},
    )
    return did


def get_debts(user_id: str, active_only: bool = True) -> list[dict]:
    conn = get_connection()
    where = "WHERE d.is_paid = false" if active_only else ""
    rows = _query_all(conn,
        f"MATCH (u:User {{id: $uid}})-[:HAS_DEBT]->(d:Debt) {where} "
        f"RETURN d.id, d.name, d.category, d.amount, d.currency, d.interest_rate, d.due_date, d.is_paid, d.created_at "
        f"ORDER BY d.amount DESC",
        {"uid": user_id})
    return [{"id": r[0], "name": r[1], "category": r[2], "amount": r[3],
             "currency": r[4], "interest_rate": r[5], "due_date": r[6],
             "is_paid": r[7], "created_at": r[8]} for r in rows]


def mark_debt_paid(debt_id: str) -> None:
    conn = get_connection()
    conn.execute("MATCH (d:Debt {id: $id}) SET d.is_paid = true", {"id": debt_id})


def delete_debt(debt_id: str) -> None:
    conn = get_connection()
    conn.execute("MATCH (d:Debt {id: $id}) DETACH DELETE d", {"id": debt_id})


# --- Home ---

_FREQ_DAYS = {
    "daily": 1, "weekly": 7, "biweekly": 14,
    "monthly": 30, "quarterly": 90, "yearly": 365,
}


def _next_due(frequency: str) -> str:
    from datetime import date, timedelta
    days = _FREQ_DAYS.get(frequency, 30)
    return (date.today() + timedelta(days=days)).isoformat()


def add_home_task(
    user_id: str, name: str, category: str = "other", frequency: str = "monthly"
) -> str:
    conn = get_connection()
    from datetime import date
    tid = str(uuid.uuid4())
    conn.execute(
        "CREATE (:HomeTask {id: $id, name: $name, category: $cat, frequency: $freq, "
        "last_done: $ld, next_due: $nd, created_at: $ts})",
        {"id": tid, "name": name, "cat": category, "freq": frequency,
         "ld": "", "nd": _next_due(frequency), "ts": _now()},
    )
    conn.execute(
        "MATCH (u:User {id: $uid}), (t:HomeTask {id: $tid}) CREATE (u)-[:HAS_HOME_TASK]->(t)",
        {"uid": user_id, "tid": tid},
    )
    return tid


def get_home_tasks(user_id: str) -> list[dict]:
    conn = get_connection()
    rows = _query_all(conn,
        "MATCH (u:User {id: $uid})-[:HAS_HOME_TASK]->(t:HomeTask) "
        "RETURN t.id, t.name, t.category, t.frequency, t.last_done, t.next_due, t.created_at "
        "ORDER BY t.next_due ASC",
        {"uid": user_id})
    return [{"id": r[0], "name": r[1], "category": r[2], "frequency": r[3],
             "last_done": r[4], "next_due": r[5], "created_at": r[6]} for r in rows]


def mark_home_task_done(task_id: str, frequency: str) -> None:
    conn = get_connection()
    from datetime import date
    conn.execute(
        "MATCH (t:HomeTask {id: $id}) SET t.last_done = $ld, t.next_due = $nd",
        {"id": task_id, "ld": date.today().isoformat(), "nd": _next_due(frequency)},
    )


def delete_home_task(task_id: str) -> None:
    conn = get_connection()
    conn.execute("MATCH (t:HomeTask {id: $id}) DETACH DELETE t", {"id": task_id})


def add_shopping_item(
    user_id: str, name: str, category: str = "other", quantity: str = "1", regular: bool = False
) -> str:
    conn = get_connection()
    iid = str(uuid.uuid4())
    conn.execute(
        "CREATE (:ShoppingItem {id: $id, name: $name, category: $cat, quantity: $qty, "
        "regular: $reg, is_bought: false, created_at: $ts})",
        {"id": iid, "name": name, "cat": category, "qty": quantity, "reg": regular, "ts": _now()},
    )
    conn.execute(
        "MATCH (u:User {id: $uid}), (i:ShoppingItem {id: $iid}) CREATE (u)-[:HAS_SHOPPING_ITEM]->(i)",
        {"uid": user_id, "iid": iid},
    )
    return iid


def get_shopping_items(user_id: str) -> list[dict]:
    conn = get_connection()
    rows = _query_all(conn,
        "MATCH (u:User {id: $uid})-[:HAS_SHOPPING_ITEM]->(i:ShoppingItem) "
        "RETURN i.id, i.name, i.category, i.quantity, i.regular, i.is_bought, i.created_at "
        "ORDER BY i.is_bought ASC, i.name ASC",
        {"uid": user_id})
    return [{"id": r[0], "name": r[1], "category": r[2], "quantity": r[3],
             "regular": r[4], "is_bought": r[5], "created_at": r[6]} for r in rows]


def mark_shopping_item_bought(item_id: str) -> None:
    conn = get_connection()
    conn.execute("MATCH (i:ShoppingItem {id: $id}) SET i.is_bought = true", {"id": item_id})


def unmark_shopping_item(item_id: str) -> None:
    conn = get_connection()
    conn.execute("MATCH (i:ShoppingItem {id: $id}) SET i.is_bought = false", {"id": item_id})


def delete_shopping_item(item_id: str) -> None:
    conn = get_connection()
    conn.execute("MATCH (i:ShoppingItem {id: $id}) DETACH DELETE i", {"id": item_id})


def clear_bought_items(user_id: str) -> None:
    conn = get_connection()
    conn.execute(
        "MATCH (u:User {id: $uid})-[:HAS_SHOPPING_ITEM]->(i:ShoppingItem {is_bought: true, regular: false}) "
        "DETACH DELETE i",
        {"uid": user_id},
    )
    conn.execute(
        "MATCH (u:User {id: $uid})-[:HAS_SHOPPING_ITEM]->(i:ShoppingItem {is_bought: true, regular: true}) "
        "SET i.is_bought = false",
        {"uid": user_id},
    )


def save_meal_plan(
    user_id: str, week_start: str,
    monday: str = "", tuesday: str = "", wednesday: str = "",
    thursday: str = "", friday: str = "", saturday: str = "", sunday: str = "",
    prep_notes: str = "",
) -> str:
    conn = get_connection()
    rows = _query_all(conn,
        "MATCH (u:User {id: $uid})-[:HAS_MEAL_PLAN]->(m:MealPlan {week_start: $ws}) RETURN m.id",
        {"uid": user_id, "ws": week_start})
    if rows:
        mid = rows[0][0]
        conn.execute(
            "MATCH (m:MealPlan {id: $id}) SET m.monday=$mon, m.tuesday=$tue, m.wednesday=$wed, "
            "m.thursday=$thu, m.friday=$fri, m.saturday=$sat, m.sunday=$sun, m.prep_notes=$pn",
            {"id": mid, "mon": monday, "tue": tuesday, "wed": wednesday,
             "thu": thursday, "fri": friday, "sat": saturday, "sun": sunday, "pn": prep_notes},
        )
        return mid
    mid = str(uuid.uuid4())
    conn.execute(
        "CREATE (:MealPlan {id: $id, week_start: $ws, monday: $mon, tuesday: $tue, "
        "wednesday: $wed, thursday: $thu, friday: $fri, saturday: $sat, sunday: $sun, "
        "prep_notes: $pn, created_at: $ts})",
        {"id": mid, "ws": week_start, "mon": monday, "tue": tuesday, "wed": wednesday,
         "thu": thursday, "fri": friday, "sat": saturday, "sun": sunday,
         "pn": prep_notes, "ts": _now()},
    )
    conn.execute(
        "MATCH (u:User {id: $uid}), (m:MealPlan {id: $mid}) CREATE (u)-[:HAS_MEAL_PLAN]->(m)",
        {"uid": user_id, "mid": mid},
    )
    return mid


def get_meal_plan(user_id: str, week_start: str) -> dict | None:
    conn = get_connection()
    rows = _query_all(conn,
        "MATCH (u:User {id: $uid})-[:HAS_MEAL_PLAN]->(m:MealPlan {week_start: $ws}) "
        "RETURN m.id, m.monday, m.tuesday, m.wednesday, m.thursday, m.friday, m.saturday, m.sunday, m.prep_notes",
        {"uid": user_id, "ws": week_start})
    if not rows:
        return None
    r = rows[0]
    return {"id": r[0], "week_start": week_start,
            "monday": r[1], "tuesday": r[2], "wednesday": r[3], "thursday": r[4],
            "friday": r[5], "saturday": r[6], "sunday": r[7], "prep_notes": r[8]}


# --- Trips ---

def add_trip(
    user_id: str, destination: str, date_start: str = "", date_end: str = "",
    budget: float = 0.0, currency: str = "UAH", notes: str = "",
) -> str:
    conn = get_connection()
    tid = str(uuid.uuid4())
    conn.execute(
        "CREATE (:Trip {id: $id, destination: $dest, date_start: $ds, date_end: $de, "
        "status: 'planned', budget: $budget, currency: $cur, notes: $notes, created_at: $ts})",
        {"id": tid, "dest": destination, "ds": date_start, "de": date_end,
         "budget": budget, "cur": currency, "notes": notes, "ts": _now()},
    )
    conn.execute(
        "MATCH (u:User {id: $uid}), (t:Trip {id: $tid}) CREATE (u)-[:HAS_TRIP]->(t)",
        {"uid": user_id, "tid": tid},
    )
    return tid


def get_trips(user_id: str) -> list[dict]:
    conn = get_connection()
    rows = _query_all(conn,
        "MATCH (u:User {id: $uid})-[:HAS_TRIP]->(t:Trip) "
        "RETURN t.id, t.destination, t.date_start, t.date_end, t.status, "
        "t.budget, t.currency, t.notes, t.created_at "
        "ORDER BY t.date_start DESC",
        {"uid": user_id})
    return [
        {"id": r[0], "destination": r[1], "date_start": r[2], "date_end": r[3],
         "status": r[4], "budget": r[5], "currency": r[6], "notes": r[7], "created_at": r[8]}
        for r in rows
    ]


def update_trip_status(trip_id: str, status: str) -> None:
    conn = get_connection()
    conn.execute("MATCH (t:Trip {id: $id}) SET t.status = $status", {"id": trip_id, "status": status})


def delete_trip(trip_id: str) -> None:
    conn = get_connection()
    conn.execute("MATCH (t:Trip {id: $id}) DETACH DELETE t", {"id": trip_id})
