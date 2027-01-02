"""
Cross-domain insight generation.
LLM-based with rule-based fallback — always returns something meaningful.
"""
from llm.client import llm_respond
from llm.context import format_context
from graph.queries import get_due_reviews
from lang import say

_SYSTEM = """You are Knome's insight engine. Analyze cross-domain user data and generate exactly 2-3 insights.

Rules:
- Each insight MUST mention at least 2 life domains (health+learning, health+finance, etc.)
- Use specific numbers from the context when available
- Be concise — max 25 words per insight, one sentence
- Be action-oriented when possible
- Output ONLY the insights, one per line, no bullets, no numbering, no extra text
- If data is clearly insufficient for cross-domain insights, output a single line explaining what to log"""

_DOMAIN_KEYWORDS = {
    "learning": ["навч", "сесі", "хвилин", "ціл", "тем", "skill", "study", "learn"],
    "health":   ["сон", "настрій", "енергі", "sleep", "mood", "energy", "здоров"],
    "finance":  ["витрат", "грн", "uah", "spend", "budget", "фінанс"],
}


def _hours(hours) -> str:
    """5.4 as 5 h 24 min, the way the pages write it."""
    whole, minutes = divmod(round(float(hours) * 60), 60)
    return say(f"{whole} год", f"{whole} h") + (say(f" {minutes} хв", f" {minutes} min") if minutes else "")


def _detect_domains(text: str) -> list[str]:
    text_lower = text.lower()
    return [d for d, kws in _DOMAIN_KEYWORDS.items() if any(k in text_lower for k in kws)]


def _rule_based_insights(ctx: dict) -> list[dict]:
    """Generate insights purely from patterns + stats when LLM is unavailable."""
    insights: list[dict] = []
    patterns = ctx.get("patterns", [])
    health = ctx.get("health", {})
    learning = ctx.get("learning", {})
    finance = ctx.get("finance", {})
    nutrition = ctx.get("nutrition", {})

    # The same short night: the link with learning says more than the hours alone
    sleep_and_learning = "sleep_learning_risk:poor_sleep_may_reduce_focus" in patterns

    # Pattern-based cross-domain insights
    for p in patterns:
        if p == "sleep_learning_risk:poor_sleep_may_reduce_focus":
            sleep = health.get("last_sleep", 0)
            insights.append({
                "text": say(
                    f"Сон минулої ночі: {_hours(sleep)}. Зосередитися може бути важче, тож зроби коротку сесію замість довгої.",
                    f"You slept {_hours(sleep)}. It may be harder to focus, so a short study session is better than a long one.",
                ),
                "domains": ["health", "learning"], "type": "pattern", "priority": 1,
            })
        elif p == "mood_spending_risk:low_mood_with_active_spending":
            mood = health.get("last_mood", 0)
            insights.append({
                "text": say(
                    f"Настрій {mood}/10 і кілька витрат за тиждень. Стережись імпульсних покупок.",
                    f"Mood is {mood}/10 and there were several expenses this week. Watch out for impulse buys.",
                ),
                "domains": ["health", "finance"], "type": "pattern", "priority": 1,
            })
        elif p == "no_learning_this_week":
            insights.append({
                "text": say(
                    "Цього тижня ще немає навчання. Навіть 10 хвилин на день помітні.",
                    "No study sessions this week yet. Even 10 minutes a day add up.",
                ),
                "domains": ["learning"], "type": "tip", "priority": 2,
            })
        elif p.startswith("low_sleep_last_night:") and not sleep_and_learning:
            h = p.split(":")[1]
            insights.append({
                "text": say(
                    f"Сон минулої ночі: {_hours(h[:-1])}. Подивись, чи вплине це сьогодні на навчання й настрій.",
                    f"You slept {_hours(h[:-1])}. See whether it changes your studies and mood today.",
                ),
                "domains": ["health", "learning"], "type": "pattern", "priority": 2,
            })
        elif p == "mood_declining":
            insights.append({
                "text": say(
                    "Настрій нижчий за твій середній. Зверни увагу на сон і навантаження.",
                    "Your mood is below your own average. Look at your sleep and workload.",
                ),
                "domains": ["health"], "type": "pattern", "priority": 2,
            })

    # Cross-domain stats insights (need enough data)
    if health and learning and health.get("avg_sleep") and learning.get("total_minutes"):
        avg_sleep = health["avg_sleep"]
        total_min = learning["total_minutes"]
        sessions = learning.get("session_count", 0)
        if sessions >= 3 and avg_sleep:
            sleep_quality = say("добре" if avg_sleep >= 7 else "недостатньо", "good" if avg_sleep >= 7 else "too little")
            insights.append({
                "text": say(
                    f"За тиждень: сон у середньому {_hours(avg_sleep)} ({sleep_quality}), навчання {total_min} хв.",
                    f"This week: {_hours(avg_sleep)} of sleep on average ({sleep_quality}), {total_min} min of study.",
                ),
                "domains": ["health", "learning"], "type": "correlation", "priority": 3,
            })

    if nutrition and nutrition.get("total_calories") and health.get("avg_mood"):
        kcal = nutrition["total_calories"]
        insights.append({
            "text": say(
                    f"Сьогодні {kcal:.0f} ккал. Харчування впливає на енергію та концентрацію.",
                    f"{kcal:.0f} kcal today. Food affects energy and focus.",
                ),
            "domains": ["health"], "type": "tip", "priority": 3,
        })

    # SM-2 due reviews insight
    user = ctx.get("user", {})
    user_id = user.get("id", "")
    if user_id:
        due = get_due_reviews(user_id)
        if due:
            overdue = [d for d in due if d["days_overdue"] > 0]
            topics = ", ".join(d["topic_name"] for d in due[:3])
            if overdue:
                insights.append({
                    "text": say(
                    f"Пропущено повторення: {', '.join(d['topic_name'] for d in overdue[:2])}. Пам'ять зменшується без практики.",
                    f"The review is late: {', '.join(d['topic_name'] for d in overdue[:2])}. Memory fades without practice.",
                ),
                    "domains": ["learning"], "type": "sm2", "priority": 1,
                })
            else:
                insights.append({
                    "text": say(
                    f"Сьогодні до повторення: {topics}. Займе 5-10 хвилин.",
                    f"To review today: {topics}. It takes 5 to 10 minutes.",
                ),
                    "domains": ["learning"], "type": "sm2", "priority": 2,
                })

    # Empty state
    if not insights:
        has_health = bool(health)
        has_learning = bool(learning)
        has_finance = bool(finance)
        logged = sum([has_health, has_learning, has_finance])
        if logged == 0:
            insights.append({
                "text": say(
                    "Після кількох днів записів тут з'являться поради, що пов'язують сон, витрати й навчання.",
                    "After a few days of notes, tips that connect sleep, money and learning will show up here.",
                ),
                "domains": [], "type": "empty", "priority": 10,
            })
        else:
            missing = [d for d, has in [
                (say("здоров'я", "health"), has_health),
                (say("навчання", "learning"), has_learning),
                (say("витрати", "money"), has_finance),
            ] if not has]
            if missing:
                insights.append({
                    "text": say(
                    f"Додай записи про {', '.join(missing)}, і поради покажуть, як це пов'язано.",
                    f"Add notes about {', '.join(missing)}, and the tips will show how they are linked.",
                ),
                    "domains": [], "type": "empty", "priority": 10,
                })

    return sorted(insights, key=lambda x: x["priority"])[:3]


async def generate_insights(ctx: dict) -> list[dict]:
    """Generate 2-3 cross-domain insights. LLM-based with rule-based fallback."""
    if not ctx:
        return [{
            "text": say(
                    "Напиши в чаті, що сьогодні сталося, і тут з'являться поради.",
                    "Write in the chat what happened today, and tips will show up here.",
                ),
            "domains": [], "type": "empty", "priority": 10,
        }]

    ctx_str = format_context(ctx)
    if not ctx_str:
        return _rule_based_insights(ctx)

    llm_text = await llm_respond(_SYSTEM, f"User data:\n{ctx_str}")

    if llm_text:
        lines = [l.strip(" •-–—123456789.)") for l in llm_text.strip().splitlines() if l.strip()]
        lines = [l for l in lines if len(l) > 10][:3]
        if lines:
            return [
                {
                    "text": line,
                    "domains": _detect_domains(line),
                    "type": "llm",
                    "priority": i + 1,
                }
                for i, line in enumerate(lines)
            ]

    return _rule_based_insights(ctx)
