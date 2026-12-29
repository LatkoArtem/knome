import re

from lang import count, counted, say
from agents.duration import DURATION, parse_minutes
from agents.facts import DAY_WORDS, day, day_note, not_saved, own_first, told, without
from agents.health import SLEEP_RE
from graph.queries import (
    add_goal,
    add_learning_session,
    days_ago,
    get_due_reviews,
    get_learning_goals,
    get_learning_sessions,
    upsert_topic_review,
)
from ml.sm2 import infer_quality
from llm.client import llm_respond
from llm.prompts import LEARNING_SYSTEM
from llm.context import format_context

_STUDIED = re.compile(  # only the past; "read" and "practice" look the same in a plan, see facts.told
    r"\b(?:(?:по)?займа(?:в|ла)с[яь]|(?:ви|на)?вч(?:ив|ила)(?:с[яь])?|вивча(?:в|ла)|вивчення|пройш(?:ов|ла)|(?:про)?чита(?:в|ла)|"
    r"studied|learned|learnt|practi[cs](?:ed|ing|e)|read(?:ing)?)\b",
    re.I,
)
# With the end of the word and the colon: "ціль навчання: SQL" is "SQL"
_ADD_GOAL = re.compile(r"(?:(?:хочу вивчити|додай ціль|ціль навч|want to learn|new goal)\w*[\s:—–-]*)+", re.I)
_PROGRESS_KW = ["прогрес", "скільки", "статус", "яка ціль", "моє навчання", "progress", "how am i", "summary"]
_RECALL_KW = ["що я вчив", "що вчив", "що я читав", "що читав", "що вивчав", "що я вивчав",
              "what did i learn", "what did i study", "recall", "що було сьогодні"]
_WANT_LEARN_KW = [
    "хочу вчитися", "хочу повчитися", "є час повчитися", "що вчити",
    "що повторити", "з чого почати вчитися", "want to study",
    "що мені вчити", "порадь що вчити", "хочу навчатися", "хочу позайматися",
    "давно не вчився", "давно не вчилась", "давно не читав", "давно не читала",
    "давно не займався", "давно не займалась", "треба б вчитися",
    "треба взятись за навчання", "треба взятись за книг", "пора вчитися",
    "взятись за себе", "взятися за себе",
]


_PAGES = re.compile(r"(?<!\d)(\d+)\s*(?:стор|pages?\b)", re.I)
_AMOUNT = rf"(?:(?:for|за)\s+)?(?:{DURATION}|(?<!\d)\d+\s*(?:стор\w*|pages?\b))"


def _minutes(text: str) -> int | None:
    """"Спав 7 годин, читав книгу" does not say how long the reading was."""
    return parse_minutes(own_first(without(text, SLEEP_RE), _STUDIED))


def is_session(text: str) -> bool:
    """The message says that a person studied and how much."""
    text = told(text, _STUDIED)
    return bool(_STUDIED.search(text) and (_minutes(text) or _PAGES.search(text)))


def _extract_topic(text: str) -> str:
    """«позаймався 30 хв по React» gives «React», «позаймався Python 45 хвилин» gives «Python»."""
    text = re.sub(DAY_WORDS, " ", re.sub(_AMOUNT, "|", text, flags=re.I), flags=re.I)
    for lead in (r"\b(?:по|on)", _STUDIED.pattern):
        match = re.search(rf"{lead}\s+([^|.,;!?]+)", text, re.I)
        if match and match.group(1).strip():
            return " ".join(match.group(1).split()).strip(" «»\"")
    return ""


def _llm_prompt(action: str, user_message: str, context: dict | None) -> str:
    ctx_str = format_context(context) if context else ""
    parts = [f"Action: {action}", f"User message: {user_message}"]
    if ctx_str:
        parts.insert(0, f"Context:\n{ctx_str}")
    return "\n\n".join(parts)


async def process(user_message: str, user_id: str, context: dict | None = None) -> tuple[str, list]:
    text = user_message.lower()

    # Want to study → show SM-2 due topics or active goals
    if any(kw in text for kw in _WANT_LEARN_KW):
        due = get_due_reviews(user_id)
        if due:
            topics = []
            for d in due[:3]:
                overdue_str = say(
                    f" (прострочено {d['days_overdue']} дн.)" if d["days_overdue"] > 0 else " (сьогодні)",
                    f" ({counted(d['days_overdue'], 'day')} late)" if d["days_overdue"] > 0 else " (today)",
                )
                topics.append(f"«{d['topic_name']}»{overdue_str}")
            return (
                say(f"Маєш {count(len(due), 'тему', 'теми', 'тем')} для повторення:\n", f"You have {counted(len(due), 'topic')} to review:\n")
                + "\n".join(f"• {t}" for t in topics)
                + say(
                    "\n\nПочни з першої — після заняття напиши: «позаймався 30 хв по [тема]»",
                    "\n\nStart with the first one. After the session write: «studied 30 min on [topic]»",
                )
            ), []

        goals = get_learning_goals(user_id)
        active_goal = next((g for g in goals if g.get("status") == "active"), None)
        if active_goal:
            sessions = get_learning_sessions(user_id, limit=100, since=days_ago(6))
            total = sum(s["duration"] for s in sessions)
            return say(
                f"Твоя ціль: «{active_goal['description']}».\n"
                f"За тиждень вже {total} хв. Продовжуй — після заняття напиши скільки хвилин.",
                f"Your goal: «{active_goal['description']}».\n"
                f"{total} min this week so far. After a session write how many minutes it took.",
            ), []

        return say(
            "Жодних тем для повторення ще немає — час починати навчання!\n"
            "Почни перше заняття щоб вчитись ефективно:\n"
            "«позаймався Python 30 хвилин» — і я буду відстежувати прогрес!",
            "There is nothing to review yet.\n"
            "Write about the first session, and the dates of the reviews will follow:\n"
            "«studied Python for 30 minutes»",
        ), []

    # Recall: "Що я вчив сьогодні?"
    if any(kw in text for kw in _RECALL_KW):
        sessions = get_learning_sessions(user_id, limit=100, since=days_ago(0))
        if sessions:
            topics = [s["topic"] for s in sessions if s.get("topic")]
            total_min = sum(s["duration"] for s in sessions)
            if topics:
                return say(f"Сьогодні вивчав: {', '.join(topics[:3])} ({total_min} хв загалом).", f"Today you studied: {', '.join(topics[:3])} ({total_min} min in total)."), []
            return say(f"Сьогодні: {count(len(sessions), 'сесія', 'сесії', 'сесій')}, {total_min} хв.", f"Today: {counted(len(sessions), 'session')}, {total_min} min."), []
        return say("Сьогодні навчальних сесій ще не записано.", "No study sessions today yet."), []

    # Log session
    fact = told(user_message, _STUDIED)
    minutes, estimated = _minutes(fact), ""
    # Book reading: accept page count as duration proxy, and say so
    if not minutes:
        pages_m = _PAGES.search(own_first(fact, _STUDIED))
        if pages_m and re.search(r"чита(?:в|ла)\b|\bread", fact, re.I):
            minutes, estimated = max(30, int(pages_m.group(1)) // 3), say(" (приблизно, за кількістю сторінок)", " (about, by the number of pages)")

    if minutes and _STUDIED.search(fact):
        topic, when = _extract_topic(fact), day(fact)
        add_learning_session(user_id, minutes, topic, date=when)

        # SM-2: update review schedule if topic is known
        review_info = ""
        if topic:
            quality = infer_quality(user_message, minutes)
            review = upsert_topic_review(user_id, topic, quality)
            days = review["interval_days"]
            review_info = f" Next review of «{topic}» in {days} day(s)."

        saved = say(
            f"Записав: {minutes} хв навчання{estimated}. Тема: {topic or 'не вказано'}.{day_note(when)} Так тримати!",
            f"Saved: {minutes} min of study{estimated}. Topic: {topic or 'not given'}.{day_note(when)}",
        )
        topic_str = f" on «{topic}»" if topic else ""
        action = f"Logged learning session: {minutes} minutes{topic_str}. Saved.{review_info}"
        response = await llm_respond(LEARNING_SYSTEM, _llm_prompt(action, user_message, context))
        # The parsed numbers always come first: they show what was saved
        return f"{saved}\n\n{response}" if response else saved, []

    # Add goal
    if goal := _ADD_GOAL.search(user_message):
        desc = user_message[goal.end():].strip()
        desc = desc[:1].upper() + desc[1:] or say("Нова ціль", "New goal")
        add_goal(user_id, "learning", desc)
        fallback = say(f"Ціль додано: «{desc}». Вперед!", f"Goal added: «{desc}».")
        action = f"Added new learning goal: «{desc}»."
        response = await llm_respond(LEARNING_SYSTEM, _llm_prompt(action, user_message, context))
        return f"{fallback}\n\n{response}" if response else fallback, []

    if (_minutes(text) or _PAGES.search(text)) and "?" not in text:
        fallback = say(
            f"{not_saved()} Після заняття напиши: «позаймався SQL 30 хвилин». Щоб не забути: «задача: вивчити SQL».",
            f"{not_saved()} After the session write: «studied SQL for 30 minutes». To remember it: «task: learn SQL».",
        )
        action = "User plans to study or says that they did not. Nothing was saved."
        response = await llm_respond(LEARNING_SYSTEM, _llm_prompt(action, user_message, context))
        return f"{fallback}\n\n{response}" if response else fallback, []

    # Show progress
    if any(w in text for w in _PROGRESS_KW):
        goals = get_learning_goals(user_id)
        sessions = get_learning_sessions(user_id, limit=100, since=days_ago(6))
        total_min = sum(s["duration"] for s in sessions)
        hours, mins = divmod(total_min, 60)
        goals_str = (
            "\n".join(f"• {g['description']} ({g['status']})" for g in goals)
            if goals else say("ще немає", "none yet")
        )
        time_str = say(f"{hours} год {mins} хв" if hours else f"{mins} хв", f"{hours} h {mins} min" if hours else f"{mins} min")
        fallback = say(
            f"Навчання:\n\nЦілі:\n{goals_str}\n\n"
            f"За останній тиждень: {time_str} ({count(len(sessions), 'сесія', 'сесії', 'сесій')})",
            f"Learning:\n\nGoals:\n{goals_str}\n\n"
            f"The last 7 days: {time_str} ({counted(len(sessions), 'session')})",
        )
        action = (
            f"User requested learning summary. "
            f"Goals: {goals_str}. "
            f"Last 7 days: {time_str} across {len(sessions)} sessions."
        )
        response = await llm_respond(LEARNING_SYSTEM, _llm_prompt(action, user_message, context))
        return response or fallback, []

    fallback = say(
        "Розкажи про навчання! Наприклад:\n"
        "• «Позаймався Python 45 хвилин»\n"
        "• «Хочу вивчити React»\n"
        "• «Яке моє навчання?»",
        "Tell me about your studies. For example:\n"
        "• «Studied Python for 45 minutes»\n"
        "• «Want to learn React»\n"
        "• «Show my learning progress»",
    )
    response = await llm_respond(LEARNING_SYSTEM, _llm_prompt("", user_message, context))
    return response or fallback, []
