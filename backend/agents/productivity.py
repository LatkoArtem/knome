import re
from os.path import commonprefix

from lang import count, counted, say
from agents.facts import told
from llm.client import llm_respond
from llm.prompts import PRODUCTIVITY_SYSTEM
from graph.queries import (
    add_task,
    get_tasks,
    update_task_status,
    add_project,
    get_projects,
)

_ADD_TASK_KW = [
    "додай задач", "нова задач", "задача:", "завдання:", "треба зробити",
    "add task", "new task", "todo:", "нагадай", "запиши задач", "task:",
]
_DONE = re.compile(
    r"\b(?:(?:викона|зроби|закри|заверши|закінчи)(?:в|ла)\s+(?:\w+\s+)?(?:задач[уі]|завдання)|готово\s*:|"
    r"(?:completed|finished|closed)\s+(?:(?:the|my|a)\s+)?task|task\s+(?:is\s+)?(?:done|completed|finished)|done\s*:)",
    re.I,
)
_POMODORO = re.compile(r"\b(?:pomodoro|помодоро|таймер|починаю|фокус|почав|почала|start timer|focus session)", re.I)
_LIST_KW = [
    "список задач", "мої задачі", "що маю зробити", "tasks", "list tasks", "покажи задачі",
]
_FREE_TIME_KW = [
    "є вільний час", "вільний час", "що робити", "чим зайнятися",
    "скучно", "що мені зробити", "порадь що робити", "нічого не роблю",
    "немає чим зайнятися", "що можна зробити", "з чого почати",
    "free time", "what should i do", "bored",
]


def is_task(text: str) -> bool:
    """A new task whatever it is about: "задача: купити квиток"."""
    return text.lower().startswith(tuple(_ADD_TASK_KW))


def is_task_report(text: str) -> bool:
    return bool(_DONE.search(text))


# Words that say nothing about which task it is
_LINKS = {"the", "a", "an", "to", "of", "for", "and", "in", "on", "at", "my", "і", "й", "та", "в", "у", "на", "до", "з", "із", "для", "про", "мій", "моя"}


def _words(text: str) -> list[str]:
    words = re.findall(r"\w+", text.lower())
    return [w for w in words if w not in _LINKS] or words


def _same(a: str, b: str) -> bool:
    """One word in two forms: "здав" and "здати", "звіт" and "звіту"."""
    alike = len(commonprefix([a, b]))
    return a == b or alike >= max(3, min(len(a), len(b)) - 1) and abs(len(a) - len(b)) <= 3


def _find_task(name: str, tasks: list[dict]) -> dict | None:
    """The task with this name: the same words first, then every word of one inside the other. None if unsure."""
    said = _words(name)
    if exact := [t for t in tasks if _words(t["title"]) == said]:
        return exact[0]
    scores = []
    for task in tasks:
        title = _words(task["title"])
        known, covered = (sum(any(_same(w, other) for other in b) for w in a) for a, b in ((said, title), (title, said)))
        complete = known == len(said) or covered == len(title)
        scores.append(known / len(said) + covered / len(title) if complete else 0)
    best = max(scores)
    return tasks[scores.index(best)] if best and scores.count(best) == 1 else None


def _with_marks(task: dict) -> str:
    """The name of the task with what makes it urgent."""
    marks = [say("важлива", "important")] if task["priority"] >= 4 else []
    if task.get("due_date"):
        marks.append(say(f"до {task['due_date']}", f"due {task['due_date']}"))
    return task["title"] + (f" ({', '.join(marks)})" if marks else "")


def _task_list(tasks: list[dict]) -> str:
    lines = []
    for i, t in enumerate(tasks[:10], 1):
        lines.append(f"{i}. {_with_marks(t)}")
    return say("Твої задачі:\n", "Your tasks:\n") + "\n".join(lines)


# From the start of a word, the short ones whole: "flowers" is not "low", "неважлива" is not "важлива"
_PRIORITIES = {
    5: re.compile(r"\b(?:терміново|критич|дуже важлив|urgent|critical)", re.I),
    4: re.compile(r"\b(?:(?:най)?важлив|висок|important|high(?:est)?\b)", re.I),
    2: re.compile(r"\b(?:низьк|(?:потім|колись|low(?:est)?)\b)", re.I),
}


def _parse_priority(text: str) -> int:
    return next((priority for priority, words in _PRIORITIES.items() if words.search(text)), 3)


def _extract_task_title(message: str) -> str:
    """Extract task title after trigger keywords."""
    triggers = [
        "додай задачу", "нова задача", "задача:", "завдання:", "треба зробити",
        "add task", "new task", "todo:", "запиши задачу", "task:",
    ]
    text = message.strip()
    for trigger in triggers:
        if trigger in text.lower():
            idx = text.lower().find(trigger) + len(trigger)
            title = text[idx:].strip(" :—-")
            if title:
                return title
    # Fallback: entire message as title
    return text[:120]


async def process(message: str, user_id: str, context: dict = None) -> tuple[str, list]:
    ctx = context or {}
    productivity_ctx = ctx.get("productivity", {})
    text = message.lower()

    # --- Mark task done ---
    if is_task_report(message) and not is_task(message):
        tasks = get_tasks(user_id, status="active")
        if not tasks:
            return say("Активних задач немає.", "There are no active tasks."), []
        fact = told(message, _DONE)
        task = None
        if _DONE.search(fact):
            before, after = _DONE.split(fact, maxsplit=1)
            name = after if re.search(r"\w", after) else before
            task = _find_task(name, tasks) if re.search(r"\w", name) else tasks[0] if len(tasks) == 1 else None
        if not task:
            return say(
                f"Жодної задачі не закрито: не знаю, яку саме. Напиши «виконав задачу» і її назву.\n\n{_task_list(tasks)}",
                f"No task was closed: it is not clear which one. Write «completed task» and its name.\n\n{_task_list(tasks)}",
            ), []

        update_task_status(task["id"], "done")
        response = say(f"Задача «{task['title']}» виконана!", f"The task «{task['title']}» is done.")
        remaining = len(tasks) - 1
        if remaining > 0:
            response += say(f" Залишилось активних: {remaining}.", f" Still active: {remaining}.")
        return response, []

    # --- Add a task ---
    if any(kw in text for kw in _ADD_TASK_KW):
        title = _extract_task_title(message)
        priority = _parse_priority(message)

        due_match = re.search(r"до\s+([\d\.\-]+)|deadline\s+([\d\.\-]+)", text)
        due_date = (due_match.group(1) or due_match.group(2) or "").strip() if due_match else ""

        task_id = add_task(user_id, title=title, priority=priority, due_date=due_date)
        priority_label = say({5: "критичний", 4: "високий", 3: "середній", 2: "низький"}[priority], {5: "critical", 4: "high", 3: "medium", 2: "low"}[priority])
        response = say(f"Задачу додано: «{title}» (пріоритет: {priority_label}).", f"Task added: «{title}» (priority: {priority_label}).")
        if due_date:
            response += say(f" Дедлайн: {due_date}.", f" Due: {due_date}.")
        return response, []

    # --- List tasks ---
    if any(kw in text for kw in _LIST_KW):
        tasks = get_tasks(user_id, status="active")
        if not tasks:
            return say("Активних задач немає. Додай першу: «задача: назва»", "There are no active tasks. Add the first one: «task: name»"), []
        return _task_list(tasks), []

    # --- Pomodoro ---
    if _POMODORO.search(message):
        return say(
            "Із чату таймер не запускається. Він на сторінці «Задачі»: 25 хв фокусу або 5 хв перерви.\n"
            "Не закривай ту сторінку, доки час не вийде: тоді хвилини фокусу додадуться самі.",
            "The chat cannot start the timer. It is on the Tasks page: 25 min of focus or a 5 min break.\n"
            "Keep that page open until the time is up, and the minutes of focus will be added.",
        ), []

    # --- Free time → show priority tasks + suggest pomodoro ---
    if any(kw in text for kw in _FREE_TIME_KW):
        tasks = get_tasks(user_id, status="active")
        if tasks:
            sorted_tasks = sorted(tasks, key=lambda t: t.get("priority", 3), reverse=True)
            top = sorted_tasks[:3]
            lines = []
            for t in top:
                lines.append(f"• {_with_marks(t)}")
            return (
                say(f"Є {count(len(tasks), 'задача', 'задачі', 'задач')}. Ось найважливіші:\n", f"You have {counted(len(tasks), 'task')}. The most important:\n")
                + "\n".join(lines)
                + say("\n\nПочни з першої. Таймер на 25 хв є на сторінці «Задачі».", "\n\nStart with the first one. A 25 min timer is on the Tasks page.")
            ), []
        return say(
            "Активних задач немає — ідеальний момент щось запланувати!\n"
            "• Додай задачу: «задача: назва»\n"
            "• Або запусти таймер на 25 хв на сторінці «Задачі»",
            "There are no active tasks, a good moment to plan something.\n"
            "• Add a task: «task: name»\n"
            "• Or start the 25 min timer on the Tasks page",
        ), []

    # --- General productivity question ---
    active_tasks = productivity_ctx.get("active_tasks", 0)
    pomodoros = productivity_ctx.get("pomodoros_today", 0)
    focus_min = productivity_ctx.get("focus_minutes_today", 0)

    ctx_line = f"Активних задач: {active_tasks}. Сьогодні помодоро: {pomodoros} ({focus_min} хв фокусу)."
    prompt = f"Productivity context: {ctx_line}\nUser: {message}"

    response = await llm_respond(PRODUCTIVITY_SYSTEM, prompt)
    if not response:
        response = say(
            "Можу допомогти з:\n"
            "• Додати задачу: «задача: назва задачі»\n"
            "• Переглянути задачі: «список задач»\n"
            "• Таймер фокусу: сторінка «Задачі»\n"
            "• Позначити виконаною: «виконав задачу назва»",
            "I can help with:\n"
            "• a new task: «task: name of the task»\n"
            "• the list: «list tasks»\n"
            "• the focus timer: the Tasks page\n"
            "• closing a task: «completed task name»",
        )
    return response, []
