import re
from typing import TypedDict
from langgraph.graph import StateGraph, START, END

import agents.learning as learning_agent
import agents.financial as financial_agent
import agents.health as health_agent
import agents.workout as workout_agent
import agents.productivity as productivity_agent
import agents.reflection as reflection_agent
import agents.relationships as relationships_agent
import agents.career as career_agent
import agents.goals as goals_agent
import agents.home as home_agent
from agents.facts import BOUNDARY, DAY_WORDS, clauses, is_plain, not_understood, told
from graph.queries import commit_updates, get_user_context
from lang import count, counted, decimal, lasting, say
from llm.client import llm_respond
from llm.prompts import GENERAL_SYSTEM
from llm.context import format_context
from ml.classifier import classify_sync


class KnomeState(TypedDict):
    user_id: str
    user_message: str
    domain: str
    graph_context: dict
    response: str
    graph_updates: list


_LEARNING_KW = [
    "навч", "вивч", "урок", "курс", "learn", "study", "studied", "topic", "skill",
    "книг", "позаймав", "позаймал", "читав", "читала", "прогрес навч", "вчив", "вчила", "що я вчив",
    "хочу вчитися", "хочу повчитися", "що вчити", "що повторити",
    "хочу навчатися", "хочу позайматися",
]
_FINANCE_KW = [
    "витрат", "куп", "заплат", "гроші", "бюджет", "транзакц",
    "потрат", "витрач", "придба", "bought", "spent", "spend", "paid", "money", "budget", "finance", "грн", "uah", "usd", "$",
]
_HEALTH_KW = [
    "спав", "спала", "сон", "настрій", "їжа", "здоров",
    "самопочуття", "check-in", "чекін", "sleep", "slept", "mood", "food", "health",
    "стомл", "втомл", "виснаж", "немає сил", "нема сил",
    "не по собі", "погано себе", "погано мені", "голова болить",
    "нікудишній", "поганий настрій", "жахливий настрій",
]
_WORKOUT_KW = [
    "тренув", "потренувавс", "потренувалас", "вправ", "підхід",
    "жим", "присід", "підтяг", "станова", "гантел", "штанг",
    "gym", "workout", "exercise", "bench", "squat", "deadlift", "фітнес",
    "програм трен", "план трен", "футбол", "витривалість", "тонус",
    "тричі на тиждень", "двічі на тиждень", "рівень середній",
    "рівень початківець", "рівень просунутий", "домашній зал",
    "йду в зал", "іду в зал", "йду на тренування", "іду на тренування",
    "збираюся тренуватись", "час тренуватися", "пора тренуватися",
    "йду качатися", "іду качатися",
    "порухатись", "порухатися", "рухатись", "рухатися",
    "займатися спортом", "пробіжк", "пробігтись", "пробігтися",
    "зарядк", "спортзал", "фізичні вправи", "трохи порухатись",
]
_PRODUCTIVITY_KW = [
    "задач", "завдан", "проект", "дедлайн", "pomodoro", "помодоро",
    "таймер", "timer", "task", "todo", "список задач", "план на день",
    "треба зробити", "починаю", "є вільний час", "вільний час",
    "що робити", "чим зайнятися", "скучно", "з чого почати",
]
_REFLECTION_KW = [
    "щоденник", "journal", "записати думки", "вдячний", "вдячна",
    "gratitude", "тижневий огляд", "weekly review", "рефлекс",
    "3 речі", "нотатка",
    "вдячний", "вдячна",  # double weight — gratitude beats learning tie
    "вдалий день", "все склалось", "чудовий день", "прекрасний день",
    "хороший день", "добрий день сьогодні",
]
_RELATIONSHIPS_KW = [
    "контакт", "contact", "знайомий", "друг", "подруга", "день народження",
    "birthday", "crm", "talked to", "met with", "люди", "relationships", "познайомився", "познайомилась",
]
_CAREER_KW = [
    "навичка", "skill", "skill:", "досягнення", "achievement", "кар'єра",
    "career", "резюме", "resume", "портфоліо", "portfolio", "cv",
    "вакансі", "заявку", "job application", "applied for", "подав заявку",
    "змінити роботу", "нова робота", "шукаю роботу", "знайти роботу",
    "пошук роботи", "нова посада", "змінити місце роботи",
]
_GOALS_KW = [
    "ціль", "мета", "bucket list", "бакет ліст", "мрія", "мрію",
    "life goal", "хочу досягти", "хочу зробити", "список мрій", "досягти",
    "trip to", "travel to", "my goals", "поїхати", "подорож", "подорожувати", "відпочити на", "відпочинок",
]
_HOME_KW = [
    "прибрати", "прибирання", "помити посуд", "пилосос", "прання",
    "квартира", "покупки", "список покупок", "купити хліб", "купити молоко",
    "що приготувати", "меню на тиждень", "господарство", "домашні справи",
    "ремонт", "вдома треба", "дома треба", "clean the", "cleaning", "laundry", "shopping list", "household tasks",
]


# "купити молоко", "завтра треба купити подарунок за 500 грн", "need to buy milk": the shopping list
_TO_BUY = re.compile(
    r"\s*(?:(?:сьогодні|завтра|ще|мені|нам|треба|потрібно|не забути|today|tomorrow|i|we|need to|have to|must|don['’]t forget to)\s+){0,4}"
    r"(?:купити|buy)\s[^?]*$"
)


def _classify_domain(text: str) -> str:
    text_lower = text.lower()
    if productivity_agent.is_task(text):
        return "productivity"  # "задача: купити квиток" is a task, whatever it is about
    if financial_agent.is_expense(text):
        return "finance"  # "spent 300 on a course" is about money, whatever it was spent on
    if productivity_agent.is_task_report(text):
        return "productivity"
    if workout_agent.is_finished(text) or workout_agent.is_program_answer(text):
        return "workout"
    if _TO_BUY.match(text_lower):
        return "home"
    text_lower = told(text_lower, workout_agent._LOG)  # "не потренувався, спав 7 годин" is about sleep
    if health_agent.mentions_food(text_lower):
        text_lower = health_agent.PRICE.sub(" ", text_lower)  # "з'їв піцу за 300 грн" is about a meal
    scores = {
        "learning": sum(1 for w in _LEARNING_KW if w in text_lower) + learning_agent.is_session(text),
        "finance": sum(1 for w in _FINANCE_KW if w in text_lower),
        "health": sum(1 for w in _HEALTH_KW if w in text_lower) + health_agent.mentions_food(text_lower),
        "workout": sum(1 for w in _WORKOUT_KW if w in text_lower) + workout_agent.lists_exercises(text_lower),
        "productivity": sum(1 for w in _PRODUCTIVITY_KW if w in text_lower),
        "reflection": sum(1 for w in _REFLECTION_KW if w in text_lower),
        "relationships": sum(1 for w in _RELATIONSHIPS_KW if w in text_lower),
        "career": sum(1 for w in _CAREER_KW if w in text_lower) + bool(re.search(r"\bскіл\b", text_lower)),  # not "скільки"
        "goals": sum(1 for w in _GOALS_KW if w in text_lower),
        "home": sum(1 for w in _HOME_KW if w in text_lower),
    }
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else "workout" if workout_agent.is_missed(text) else "general"


# What one message can hold side by side: the area, how to know its record and the words it is known by.
# A task and a purchase may stand next to them too, see _split_off
_AREAS = {
    "finance": (financial_agent.is_expense, financial_agent._SPENT_RE),
    "workout": (workout_agent.is_record, workout_agent._LOG),
    "health": (health_agent.is_record, health_agent._FACTS),
    "learning": (learning_agent.is_session, learning_agent._STUDIED),
}


# Part of a message about something that none of these areas saves: "подзвонив мамі", "cleaned the kitchen", "idea: new app".
# It is known by its own verb or by a name with a colon. "Milk, bread and eggs" goes on with the expense, and so do the nouns
# that look like a verb
_ELSE = re.compile(
    rf"\W*(?:(?:{DAY_WORDS}|я|ми|ще|також|нарешті|i|we|also|just|finally)\s+)*(?:[^\W\d]+(?:\s+[^\W\d]+)?\s*:(?!\d)|"
    r"(?!приправ|страв|вистав|рукав|чорнил|дзеркал|покривал|перил|слив|олив)(?:\w{2,}(?:[аияу]в|[аиіяу]ла|вс[яь]|лас[яь])|\w*[йі]ш(?:ов|ла)|зустрів|був|була|вдячн\w+)\b|"
    r"(?:called|talked|met|wrote|saw|went|came|made(?!\s+in\b)|took|got|had|felt|did|finished|grateful|thankful)\b|[a-z]{3,}ed\s+(?:the|my|our|an?|to|with|some)\b)",
    re.I,
)
_TAIL = re.compile(r"(?:[\s,.;]|\b(?:and|then|і|й|та|потім)\b)+$", re.I)  # what is left at the end of a part that was cut off


def _is_record(part: str) -> bool:
    return any(is_record(part) for is_record, _ in _AREAS.values())


def _is_other(part: str) -> bool:
    """The part is about something else. "Products: milk" is not: its name belongs to a category of expenses."""
    return bool(_ELSE.match(part)) and not _area(part) and (":" not in part or classify_sync(part.split(":")[0]) == "інше")


def _area(part: str) -> str:
    """The area that saves this part of a message, or else the one it talks about."""
    return next((area for area, (is_record, _) in _AREAS.items() if is_record(part)), "") or next(
        (area for area, (_, words) in _AREAS.items() if words.search(told(part, words))), ""
    )


def _split_off(text: str) -> tuple[str, list[str]]:
    """The message without its tasks and purchases, and each of them with all its words up to the next record."""
    rest, todo, inside = "", [], ""
    for part, end in clauses(text):
        if productivity_agent.is_task(part.strip()):
            inside = "task"
            todo.append("")
        elif inside != "task" and _TO_BUY.match(part.lower() + end):
            inside = "purchase"
            todo.append("")
        elif _is_record(part):
            inside = ""
        if inside:
            todo[-1] += part + end
        else:
            rest += part + end
    return rest, todo


def split_events(text: str) -> tuple[list[str], list[str]]:
    """"Spent 250 on groceries, slept 8 hours, task: call the bank" as a message for each agent, and the parts that nobody saves.

    A message about one thing stays whole.
    """
    rest, todo = _split_off(text)
    alone = not re.search(r"\w", rest)
    if not todo or not (alone or _is_record(rest) or any(productivity_agent.is_task(piece.strip()) for piece in todo)):
        return _split_areas(text)  # "should I save money, buy nothing" has no purchase
    if alone and len(todo) < 2:
        return [text], []
    events, unsaved = ([], []) if alone else _split_areas(rest)
    if not alone and _classify_domain(rest) == "general":  # "подзвонив мамі", but not "Привіт!"
        events, unsaved = [], [] if _GREETING.search(rest) or _NO_RECORD.search(rest) else [_TAIL.sub("", rest.strip())]
    return [_TAIL.sub("", piece.strip()) for piece in events + todo], unsaved


def _split_areas(text: str) -> tuple[list[str], list[str]]:
    if _classify_domain(text) not in _AREAS:
        return [text], []
    parts = BOUNDARY.split(text) + [""] if is_plain(text) else [piece for clause in clauses(text) for piece in clause]
    groups: dict[str, list[str]] = {}
    before: list[str] = []
    last = day = ""
    for part, end in zip(parts[::2], parts[1::2]):
        last = _area(part) or last
        if named := re.search(DAY_WORDS, part, re.I):
            day = named.group() + " "
        elif last and last not in groups:
            part = day + part.lstrip()  # "yesterday spent 250 on groceries and slept 8 hours": both were yesterday
        if last:
            groups.setdefault(last, before).append(part + end)
            before = []
        else:
            before.append(part + end)
    others = []
    for area in groups:
        if area not in ("finance", "learning"):  # the other records keep such words in their note
            continue
        others += [part for part in groups[area] if _is_other(part)]
        groups[area] = [part for part in groups[area] if part not in others]
    pieces = {area: _TAIL.sub("", "".join(said).strip()) for area, said in groups.items()}
    saved = [area for area in groups if _AREAS[area][0](pieces[area])]
    if not saved or len(groups) < 2 and not others:
        return [text], []
    return [pieces[area] for area in saved], [pieces[area] for area in groups if area not in saved] + [_TAIL.sub("", part.strip()) for part in others]


async def classify_intent(state: KnomeState) -> dict:
    domain = _classify_domain(state["user_message"])
    ctx = get_user_context(state["user_id"])
    return {"domain": domain, "graph_context": ctx}


async def run_learning(state: KnomeState) -> dict:
    response, updates = await learning_agent.process(
        state["user_message"], state["user_id"], context=state.get("graph_context")
    )
    return {"response": response, "graph_updates": updates}


async def run_finance(state: KnomeState) -> dict:
    response, updates = await financial_agent.process(
        state["user_message"], state["user_id"], context=state.get("graph_context")
    )
    return {"response": response, "graph_updates": updates}


async def run_health(state: KnomeState) -> dict:
    response, updates = await health_agent.process(
        state["user_message"], state["user_id"], context=state.get("graph_context")
    )
    return {"response": response, "graph_updates": updates}


async def run_workout(state: KnomeState) -> dict:
    response, updates = await workout_agent.process(
        state["user_message"], state["user_id"], context=state.get("graph_context")
    )
    return {"response": response, "graph_updates": updates}


async def run_productivity(state: KnomeState) -> dict:
    response, updates = await productivity_agent.process(
        state["user_message"], state["user_id"], context=state.get("graph_context")
    )
    return {"response": response, "graph_updates": updates}


async def run_reflection(state: KnomeState) -> dict:
    response, updates = await reflection_agent.process(
        state["user_message"], state["user_id"], context=state.get("graph_context")
    )
    return {"response": response, "graph_updates": updates}


async def run_relationships(state: KnomeState) -> dict:
    response, updates = await relationships_agent.process(
        state["user_message"], state["user_id"], context=state.get("graph_context")
    )
    return {"response": response, "graph_updates": updates}


async def run_career(state: KnomeState) -> dict:
    response, updates = await career_agent.process(
        state["user_message"], state["user_id"], context=state.get("graph_context")
    )
    return {"response": response, "graph_updates": updates}


async def run_goals(state: KnomeState) -> dict:
    response, updates = await goals_agent.process(
        state["user_message"], state["user_id"], context=state.get("graph_context")
    )
    return {"response": response, "graph_updates": updates}


async def run_home(state: KnomeState) -> dict:
    response, updates = await home_agent.process(
        state["user_message"], state["user_id"], context=state.get("graph_context")
    )
    return {"response": response, "graph_updates": updates}


_WEEKLY_KW = [
    "загалом", "аналіз мого тижн", "тижневий", "як мої справи", "підсумок тижн", "покажи аналіз",
    "my week", "this week", "weekly summary", "how am i doing",
]
_NO_RECORD = re.compile(r"\?|^\W*(?:дякую|спасибі|добре|ок|thanks|thank you|ok|okay|help|допоможи)\b", re.I)  # a question or a courtesy
_GREETING = re.compile(r"\b(?:привіт|хай|вітаю|доброго|добрий (?:ранок|вечір|день)|hello|hi|hey|good (?:morning|evening))\b", re.I)


async def _build_proactive_context(user_id: str, user_name: str) -> str | None:
    """Build a proactive suggestion block based on what's pending across all domains."""
    from graph.queries import get_tasks, get_due_reviews, get_recent_checkins
    from datetime import date
    suggestions: list[str] = []

    try:
        tasks = get_tasks(user_id, status="active")
        high = [t for t in tasks if t.get("priority", 3) >= 4]
        if high:
            suggestions.append(say(f"Важлива задача: «{high[0]['title']}»", f"An important task: «{high[0]['title']}»"))
        elif tasks:
            suggestions.append(say(
                f"Активні задачі: {len(tasks)}, наприклад «{tasks[0]['title']}»",
                f"Active tasks: {len(tasks)}, for example «{tasks[0]['title']}»",
            ))
    except Exception:
        pass

    try:
        due = get_due_reviews(user_id)
        if due:
            extra = say(f" та ще {len(due) - 1}", f" and {len(due) - 1} more") if len(due) > 1 else ""
            suggestions.append(say("Час повторити", "Time to review") + f": «{due[0]['topic_name']}»{extra}")
    except Exception:
        pass

    try:
        checkins = get_recent_checkins(user_id, limit=1)
        today = date.today().isoformat()
        if not checkins or checkins[0].get("date", "") < today:
            suggestions.append(say(
                "Сьогодні ще немає запису про сон і настрій. Напиши: «спав 7 годин, настрій 8»",
                "No sleep and mood for today yet. Write: «slept 7 hours, mood 8»",
            ))
    except Exception:
        pass

    if not suggestions:
        return None
    greeting = f"{user_name}, " if user_name else ""
    return greeting + say("ось що на сьогодні:\n", "here is what is on for today:\n") + "\n".join(f"• {s}" for s in suggestions)


async def run_general(state: KnomeState) -> dict:
    ctx = state.get("graph_context", {})
    user_name = ctx.get("user", {}).get("name", "")
    ctx_str = format_context(ctx)
    user_message = state["user_message"]
    text_lower = user_message.lower()

    # Multi-domain weekly summary
    if any(w in text_lower for w in _WEEKLY_KW):
        from graph.queries import (
            days_ago, get_spending, get_recent_checkins,
            get_learning_sessions, get_recent_workout_sessions, get_life_goals, average, spending_line,
        )
        uid, week = state["user_id"], days_ago(6)
        domain_parts: list[str] = []

        try:
            checkins = get_recent_checkins(uid, since=week)
            avg_sleep, avg_mood = average(checkins, "sleep_hours"), average(checkins, "mood")
            health = [say("сон", "sleep") + f" {lasting(avg_sleep * 60)}"] if avg_sleep is not None else []
            if avg_mood is not None:
                health.append(say("настрій", "mood") + f" {decimal(avg_mood)}/10")
            if health:
                domain_parts.append(say("Здоров'я", "Health") + f": {', '.join(health)}")
        except Exception:
            pass

        try:
            spending = get_spending(uid, since=week)
            if spending["count"]:
                domain_parts.append(say(f"Витрачено {spending_line(spending)}", f"Spent {spending_line(spending)}"))
        except Exception:
            pass

        try:
            sessions = get_learning_sessions(uid, limit=100, since=week)
            if sessions:
                total_min = sum(s["duration"] for s in sessions)
                domain_parts.append(say(
                    f"Навчання: {lasting(total_min)} ({count(len(sessions), 'заняття', 'заняття', 'занять')})",
                    f"Study: {lasting(total_min)} ({counted(len(sessions), 'session')})",
                ))
        except Exception:
            pass

        try:
            ws = [w for w in get_recent_workout_sessions(uid, limit=30) if w["date"] >= week]
            if ws:
                domain_parts.append(say(f"Тренування: {len(ws)}", f"Workouts: {len(ws)}"))
        except Exception:
            pass

        try:
            goals = get_life_goals(uid)
            if goals:
                active = [g for g in goals if g["status"] == "active"]
                domain_parts.append(say(f"Активні цілі: {len(active)}", f"Active goals: {len(active)}"))
        except Exception:
            pass

        if domain_parts:
            structured = "\n".join(f"• {p}" for p in domain_parts)
            greeting = f"{user_name}, " if user_name else ""
            prefix = greeting + say("ось твій тиждень:", "here is your week:") + f"\n{structured}"
            llm_prompt = f"{prefix}\n\nUser: {user_message}"
            llm_response = await llm_respond(GENERAL_SYSTEM, llm_prompt)
            return {"response": prefix + (f"\n\n{llm_response}" if llm_response else ""), "graph_updates": []}

    # Proactive context for greetings only
    if _GREETING.search(text_lower):
        proactive = await _build_proactive_context(state["user_id"], user_name)
        if proactive:
            llm_prompt = f"{proactive}\n\nUser: {user_message}"
            llm_resp = await llm_respond(GENERAL_SYSTEM, llm_prompt)
            return {"response": proactive + (f"\n\n{llm_resp}" if llm_resp else ""), "graph_updates": []}

    parts = []
    if ctx_str:
        parts.append(f"Context:\n{ctx_str}")
    parts.append(f"User message: {user_message}")
    prompt = "\n\n".join(parts)

    response = await llm_respond(GENERAL_SYSTEM, prompt)
    unclear = not (_GREETING.search(text_lower) or _NO_RECORD.search(text_lower))
    if response and unclear:
        response = f"{not_understood()}\n\n{response}"

    if not response:
        greeting = f"{user_name}, " if user_name else ""
        intro = greeting + say("напиши, що сталося, і я це збережу:", "write what happened, and it will be saved:")
        if unclear:
            intro = f"{not_understood()} " + say("Спробуй так:", "Try it like this:")
        response = (
            f"{intro}\n" + say(
                "• «витратив 200 грн на каву»\n"
                "• «спав 7 годин, настрій 8»\n"
                "• «позаймався Python 30 хвилин»\n"
                "• «потренувався, жим 80кг 4×5»\n"
                "• «задача: зробити X»",
                "• «spent 200 UAH on coffee»\n"
                "• «slept 7 hours, mood 8»\n"
                "• «studied Python for 30 minutes»\n"
                "• «did a workout, bench 80kg 4×5»\n"
                "• «task: do X»",
            )
        )
    return {"response": response, "graph_updates": []}


async def apply_updates(state: KnomeState) -> dict:
    if state["graph_updates"]:
        commit_updates(state["graph_updates"])
    return {"graph_updates": []}


def _route_domain(state: KnomeState) -> str:
    return state["domain"]


def create_orchestrator():
    graph = StateGraph(KnomeState)
    graph.add_node("classify_intent", classify_intent)
    graph.add_node("run_learning", run_learning)
    graph.add_node("run_finance", run_finance)
    graph.add_node("run_health", run_health)
    graph.add_node("run_workout", run_workout)
    graph.add_node("run_productivity", run_productivity)
    graph.add_node("run_reflection", run_reflection)
    graph.add_node("run_relationships", run_relationships)
    graph.add_node("run_career", run_career)
    graph.add_node("run_goals", run_goals)
    graph.add_node("run_home", run_home)
    graph.add_node("run_general", run_general)
    graph.add_node("apply_updates", apply_updates)

    graph.add_edge(START, "classify_intent")
    graph.add_conditional_edges(
        "classify_intent",
        _route_domain,
        {
            "learning": "run_learning",
            "finance": "run_finance",
            "health": "run_health",
            "workout": "run_workout",
            "productivity": "run_productivity",
            "reflection": "run_reflection",
            "relationships": "run_relationships",
            "career": "run_career",
            "goals": "run_goals",
            "home": "run_home",
            "general": "run_general",
        },
    )
    graph.add_edge("run_learning", "apply_updates")
    graph.add_edge("run_finance", "apply_updates")
    graph.add_edge("run_health", "apply_updates")
    graph.add_edge("run_workout", "apply_updates")
    graph.add_edge("run_productivity", "apply_updates")
    graph.add_edge("run_reflection", "apply_updates")
    graph.add_edge("run_relationships", "apply_updates")
    graph.add_edge("run_career", "apply_updates")
    graph.add_edge("run_goals", "apply_updates")
    graph.add_edge("run_home", "apply_updates")
    graph.add_edge("run_general", "apply_updates")
    graph.add_edge("apply_updates", END)

    return graph.compile()
