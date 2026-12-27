import logging
import re
from typing import Optional

from agents.duration import DURATION, parse_minutes
from agents.facts import DAY_WORDS, NOT_SAVED, day, day_note, is_plain, own_first, told, without
from agents.health import SLEEP_RE
from llm.client import llm_respond
from llm.prompts import WORKOUT_SYSTEM
from graph.queries import (
    add_workout_session,
    add_exercise_log,
    get_recent_workout_sessions,
    get_active_workout_program,
    get_workout_programs,
    create_workout_program,
    days_ago,
    set_workout_notes,
    total_minutes,
)

logger = logging.getLogger(__name__)

# The number of an answer, 1–6: on a line of its own or in one line, "1. маса 2. ні". Not "2.5"
_NUMBERED_RE = re.compile(r"(?:^|\n)[ \t]*[1-6][.)]|\s[1-6][.)](?!\d)")
# What a goal, equipment and a level are called
_PROGRAM_WORDS = re.compile(
    r"\b(?:сил[аиу]\b|мас[аиу]\b|тонус|витривал|схуд|набрат|strength|mass|endurance|"
    r"обладнан|штанг|гантел|тренажер|зал\b|equipment|barbell|dumbbell|gym|"
    r"початк|новач|середн|просунут|досвідчен|beginner|intermediate|advanced)", re.I,
)

_QUESTIONNAIRE = (
    "Давай складемо твою персональну програму! Відповідай по пунктах, з номерами:\n"
    "1. Яка ціль? (сила / маса / тонус / витривалість / схуднення)\n"
    "2. Є вид спорту чи активності? (футбол, бокс тощо — або «ні»)\n"
    "3. Скільки днів на тиждень і які саме? (напр: 3 — пн/ср/пт)\n"
    "4. Яке обладнання? (штанга+диски / гантелі / тренажери / без обладнання)\n"
    "5. Рівень підготовки? (початківець / середній / просунутий)\n"
    "6. Скільки часу на тренування? (30 / 45 / 60 / 90 хв)"
)


def is_program_answer(text: str) -> bool:
    """Answers to the questionnaire: at least three numbered points about a program, not a list of done exercises."""
    return len(_NUMBERED_RE.findall(text)) >= 3 and len(_PROGRAM_WORDS.findall(text)) >= 2 and not _SETS.search(text)


def _about_days(text: str) -> str:
    """The answer to the third question, or the whole text if the points have no numbers."""
    third = re.search(r"(?:^|\s)3[.)]\s?(.*?)(?=\s[4-6][.)](?!\d)|$)", text, re.S)
    return third[1] if third else text


def _parse_days(text: str) -> int:
    text = _about_days(text).strip()
    if number := re.match(r"[1-7]\b", text):  # "3. 4 — пн/вт/чт/пт"
        return int(number[0])
    for word, n in [("щодня", 7), ("сім", 7), ("шість", 6), ("п'ять", 5),
                    ("чотири", 4), ("тричі", 3), ("тріч", 3), ("двічі", 2), ("раз", 1)]:
        if word in text.lower():
            return n
    m = re.search(r'(\d)\s*дн', text.lower())
    return int(m.group(1)) if m else 3


def _parse_duration(text: str) -> int:
    """The answer to the last question of the questionnaire."""
    if minutes := parse_minutes(re.sub(r"(?m)^\s*6[.)]", " ", text)):  # "6.60 хв" is an answer number and 60
        return minutes
    for val, minutes in [("90", 90), ("45", 45), ("30", 30)]:
        if val in text:
            return minutes
    return 60


def _parse_program_params(text: str) -> dict:
    """Extract structured params from questionnaire answers."""
    t = text.lower()

    # Goal
    if any(w in t for w in ["маса", "набрат", "масу", "об'єм"]):
        goal = "маса"
    elif any(w in t for w in ["схуд", "похудіт", "скинут", "схуднення"]):
        goal = "схуднення"
    elif any(w in t for w in ["сила", "силу", "strength"]):
        goal = "сила"
    elif any(w in t for w in ["витривал", "кардіо", "endurance"]):
        goal = "витривалість"
    else:
        goal = "тонус"

    # Sport
    if any(w in t for w in ["футбол", "матч", "матчі"]):
        sport = "футбол"
    elif any(w in t for w in ["баскетбол"]):
        sport = "баскетбол"
    elif any(w in t for w in ["бокс", "єдиноборств", "mma", "бойов"]):
        sport = "бокс/єдиноборства"
    elif any(w in t for w in ["біг", "бігати", "марафон"]):
        sport = "біг"
    elif any(w in t for w in ["волейбол"]):
        sport = "волейбол"
    elif any(w in t for w in ["теніс"]):
        sport = "теніс"
    else:
        sport = ""

    # Equipment
    if any(w in t for w in ["штанг", "диски", "лавк", "barbell"]):
        equipment = "штанга + гантелі"
    elif any(w in t for w in ["гантел", "dumbbell"]):
        equipment = "гантелі"
    elif any(w in t for w in ["зал", "тренажер", "gym"]):
        equipment = "тренажерний зал"
    else:
        equipment = "власна вага"

    # Level
    if any(w in t for w in ["початківець", "початк", "новачок", "beginner"]):
        level = "початківець"
    elif any(w in t for w in ["просунутий", "просунут", "досвідчен", "advanced"]):
        level = "просунутий"
    else:
        level = "середній"

    days = _parse_days(text)
    duration = _parse_duration(text)

    # Program name
    sport_suffix = f" ({sport})" if sport else ""
    name = f"Програма {goal}{sport_suffix}"

    return {
        "goal": goal, "sport": sport, "days": days,
        "equipment": equipment, "level": level,
        "duration": duration, "name": name,
    }


def _build_program(message: str, days_label: str = "") -> str:
    """Adaptive rule-based program generator."""
    text = message.lower()
    days = _parse_days(text)

    # ── Sport detection ──────────────────────────────────────────────
    sport_note = ""
    sport_label = ""
    if any(w in text for w in ["футбол", "матч", "матчі"]):
        sport_note = "\n\n🏅 **Футбол:** вибухові стрибки 4×8, бічні переміщення 4×30с, ікри 4×15."
        sport_label = "для футболістів "
    elif any(w in text for w in ["баскетбол"]):
        sport_note = "\n\n🏀 **Баскетбол:** вертикальний стрибок 4×8, швидкі зупинки 4×20с."
        sport_label = "для баскетболістів "
    elif any(w in text for w in ["бокс", "єдиноборств", "бойов", "mma"]):
        sport_note = "\n\n🥊 **Єдиноборства:** тіньовий бокс 3×3хв, вибухові відтискання 4×8."
        sport_label = "для єдиноборств "
    elif any(w in text for w in ["біг", "бігати", "марафон", "пробіжк"]):
        sport_note = "\n\n🏃 **Біг:** акцент на ікри, стегна, кор для економії кроку."
        sport_label = "для бігунів "
    elif any(w in text for w in ["велосипед", "велоспорт"]):
        sport_note = "\n\n🚴 **Велоспорт:** квадрицепси, стегна, кор."
        sport_label = "для велосипедистів "
    elif any(w in text for w in ["плаван", "басейн"]):
        sport_note = "\n\n🏊 **Плавання:** широчайні, плечі, кор."
        sport_label = "для плавців "

    # ── Goals ────────────────────────────────────────────────────────
    wants_strength  = any(w in text for w in ["сила", "силу", "strength", "максимал"])
    wants_mass      = any(w in text for w in ["маса", "масу", "набрат", "об'єм", "mass"])
    wants_endurance = any(w in text for w in ["витривалість", "кардіо", "витривал", "endurance"])
    wants_tone      = any(w in text for w in ["тонус", "форм", "рельєф", "tone"])
    wants_loss      = any(w in text for w in ["схуд", "похудіт", "скинут", "схуднення"])

    # ── Equipment ────────────────────────────────────────────────────
    has_barbell   = any(w in text for w in ["штанг", "диски", "лавк", "barbell"])
    has_dumbbells = any(w in text for w in ["гантел", "dumbbell"])
    has_gym       = any(w in text for w in ["зал", "тренажер", "gym"])

    if has_barbell:
        squat = "Присідання зі штангою"; press = "Жим штанги лежачи"
        row   = "Тяга штанги в нахилі";  rdl   = "Румунська тяга зі штангою"
        ohp   = "Жим штанги стоячи";     curl  = "Згинання біцепс зі штангою"
    elif has_dumbbells or has_gym:
        squat = "Присідання з гантелями"; press = "Жим гантелей лежачи"
        row   = "Тяга гантелі в нахилі";  rdl   = "Румунська тяга з гантелями"
        ohp   = "Жим гантелей сидячи";    curl  = "Згинання біцепс з гантелями"
    else:
        squat = "Присідання";                curl  = "Відтискання на трицепс"
        press = "Відтискання";               rdl   = "«Добрий ранок» без ваги"
        row   = "Австралійські підтяг.";     ohp   = "Відтискання вузьким хватом"

    # ── Sets / reps by goal ──────────────────────────────────────────
    if wants_mass:
        s, r = "4", "8-12"
    elif wants_strength:
        s, r = "5", "4-6"
    else:
        s, r = "3", "12-15"

    # ── Level adjustments ────────────────────────────────────────────
    is_beginner = any(w in text for w in ["початківець", "початк", "beginner", "новачок"])
    is_advanced = any(w in text for w in ["просунутий", "просунут", "advanced", "досвідчен"])
    if is_beginner:
        s, r = "3", "10-12"
        level_note = "\n\n⚡ **Початківець:** фокус на техніці, починай з легкої ваги. Відпочинок 2-3 хв між підходами."
    elif is_advanced:
        level_note = "\n\n⚡ **Просунутий:** прогресивне навантаження +2.5-5 кг/тиж, суперсети для економії часу."
    else:
        level_note = "\n\n⚡ **Відновлення:** 10 хв розминка + 10 хв стретчинг після кожного тренування."

    # ── Cardio block ─────────────────────────────────────────────────
    if wants_endurance or wants_loss or sport_note:
        cardio = "• Інтервали: 8×(30с швидко / 90с спокійно)\n• Берпі — 3×10\n• Планка — 3×60с"
    else:
        cardio = "• Кардіо 15 хв (біг / скакалка)\n• Планка — 3×60с\n• Прес — 3×20"

    # ── Schedule line ─────────────────────────────────────────────────
    schedule_line = f"\n📅 **Розклад:** {days_label}" if days_label else ""

    # ── Program by days ──────────────────────────────────────────────
    day_word = "день" if days == 1 else "дні" if days < 5 else "днів"
    title = f"**Програма тренувань {sport_label}— {days} {day_word}/тиждень**{schedule_line}"

    if days >= 4:
        prog = (
            f"{title}\n\n"
            f"**День 1 — Нижня частина тіла**\n"
            f"• {squat} — {s}×{r}\n• {rdl} — {s}×{r}\n• Випади — 3×12/ногу\n• Ікри — 4×15\n\n"
            f"**День 2 — Верхня частина тіла**\n"
            f"• {press} — {s}×{r}\n• {row} — {s}×{r}\n• {ohp} — 3×{r}\n• {curl} — 3×{r}\n\n"
            f"**День 3 — Кардіо + кор**\n{cardio}\n\n"
            f"**День 4 — Повне тіло (об'єм)**\n"
            f"• {squat} — 3×15 (легше)\n• {press} — 3×15\n• {row} — 3×15\n• Берпі — 3×10"
        )
    elif days >= 3:
        prog = (
            f"{title}\n\n"
            f"**День 1 — Нижня частина тіла**\n"
            f"• {squat} — {s}×{r}\n• {rdl} — {s}×{r}\n• Випади — 3×10/ногу\n• Ікри — 4×15\n\n"
            f"**День 2 — Верхня частина тіла**\n"
            f"• {press} — {s}×{r}\n• {row} — {s}×{r}\n• {ohp} — 3×{r}\n• {curl} — 3×{r}\n\n"
            f"**День 3 — Кардіо + повне тіло**\n{cardio}\n"
            f"• {squat} — 3×15 (легше)\n• {press} — 3×15"
        )
    else:
        prog = (
            f"{title}\n\n"
            f"**День 1 — Верхня частина тіла**\n"
            f"• {press} — {s}×{r}\n• {row} — {s}×{r}\n• {ohp} — 3×{r}\n\n"
            f"**День 2 — Нижня частина + кардіо**\n"
            f"• {squat} — {s}×{r}\n• {rdl} — 3×{r}\n{cardio}"
        )

    return prog + sport_note + level_note


# A finished workout: the past tense, or "gym 40 min" and nothing else
_WORKOUT = r"workout(?!\s+(?:plan|program))"
_KIND = r"(?:morning|evening|short|quick|long|home|leg|full)"
_LOG = re.compile(
    r"\b(?:(?:по)?тренува(?:в|ла)с[яь]|(?:по)?займа(?:в|ла)с[яь]\s+(?:спортом|фітнесом|[ву]\s+(?:спорт)?залі)|"
    r"(?:зроби(?:в|ла)|закінчи(?:в|ла)|прове(?:в|ла))\s+(?:(?:своє|сьогодні|вчора|нарешті|\w+[єе])\s+){0,2}тренування|"
    r"тренування\s+(?:готово|зроблено|закінчено)|"
    rf"(?:did|done|completed|finished|had)\s+(?:(?:an?|the|my|our|another)\s+(?:[\w-]+\s+){{0,2}}|{_KIND}\s+)?{_WORKOUT}|"
    rf"{_WORKOUT}\s+(?:done|completed|finished)|(?:went to|been to|hit) the gym|с?ходи(?:в|ла)\s+[ву]\s+(?:спорт)?зал|exercised|trained(?!\s+(?:an?|the|my|our)\b)|"
    r"(?<!it )(?<!that )(?<!all )(?<!everything )(?<!things )worked\s+out(?!\s+(?:the|an?|how|why|what|that|well|fine|great|ok)\b))\b|"
    rf"(?:^|(?<=[,.;!\n]))\s*(?:тренування|(?:спорт)?зал|gym|workout|training)(?:\s+for)?\s*:?\s*{DURATION}\s*(?=$|[,.;!\n])",
    re.I,
)
_PROGRAM_KW = [
    "програм", "план трен", "скласти програм", "нова програм",
    "хочу трен", "розпис", "program", "create plan", "workout plan",
]
_PROGRESS_KW = [
    "прогрес", "статистик", "скільки трен", "results", "stats", "progress",
]
_GOING_KW = [
    "йду на тренування", "іду на тренування", "йду в зал", "іду в зал",
    "збираюся тренуватись", "збираюся тренуватися", "час тренуватися",
    "пора тренуватися", "зараз потренуюсь", "зараз потренуюся",
    "перед тренуванням", "going to gym", "going to workout", "off to the gym",
    "йду качатися", "іду качатися",
    "порухатись", "порухатися", "рухатись", "рухатися", "трохи порухатись",
    "займатися спортом", "пробіжк", "пробігтись", "пробігтися", "зарядк",
]

_RECOMMEND_KW = [
    "яку вагу", "рекоменд", "наступн трен", "next workout", "наступн підхід",
    "скільки важити", "яка вага", "порад вагу",
]

_EXERCISES = ["жим", "присід", "станова", "підтяг", "тяга"]
_SETS = re.compile(r"(?<!\d)(\d+)\s*[xхX×]\s*(\d+)")
_WEIGHT = re.compile(r"(?<!\d)(\d+(?:[.,]\d+)?)\s*(?:кг|kg)\b", re.I)
_EXERCISE = re.compile(rf"\b(?:{'|'.join(_EXERCISES)}|віджим|відтиск|планк|bench|squat|deadlift|pull-?up|push-?up|plank)", re.I)

_WORKOUT_KW = _PROGRAM_KW + _PROGRESS_KW + [
    "тренув", "вправ", "підхід", "жим", "присід", "підтяг", "станова",
    "gym", "workout", "exercise", "bench", "squat", "deadlift",
    "гантел", "штанг", "тренажер", "спорт", "фітнес", "м'яз",
]


def is_finished(text: str) -> bool:
    """The message says that a workout took place."""
    return bool(_LOG.search(told(text, _LOG)))


def is_missed(text: str) -> bool:
    """The message has the words of a finished workout, but denies it or asks about it."""
    return bool(_LOG.search(text)) and not is_finished(text)


def lists_exercises(text: str) -> bool:
    """The message names sets of an exercise: "жим 80кг 4×5", "планка 3×60". "30x40 см, 5 кг" is a size."""
    sets = _SETS.search(text)
    return bool(sets and int(sets[1][:3]) < 20 and (_WEIGHT.search(text) or _EXERCISE.search(text)))


def _get_day_plan(program: dict, day_num: int) -> str:
    """Generate today's workout based on stored program params."""
    goal = program.get("goal", "тонус")
    equipment = program.get("equipment", "власна вага")
    days = program.get("days_per_week", 3)

    if "штанг" in equipment:
        press = "Жим штанги лежачи"; squat = "Присідання зі штангою"
        row = "Тяга штанги в нахилі"; rdl = "Румунська тяга"; ohp = "Жим штанги стоячи"
    elif "гантел" in equipment or "тренажер" in equipment:
        press = "Жим гантелей лежачи"; squat = "Присідання з гантелями"
        row = "Тяга гантелі в нахилі"; rdl = "Румунська тяга з гантелями"; ohp = "Жим гантелей сидячи"
    else:
        press = "Відтискання"; squat = "Присідання"
        row = "Австралійські підтяг."; rdl = "«Добрий ранок»"; ohp = "Відтискання вузьким хватом"

    if goal in ("маса", "mass"): s, r = "4", "8-12"
    elif goal in ("сила", "strength"): s, r = "5", "4-6"
    else: s, r = "3", "12-15"

    cardio = "• Кардіо 15 хв\n• Планка — 3×60с\n• Прес — 3×20"

    if days >= 4:
        plans = [
            f"🦵 Нижня частина тіла\n• {squat} — {s}×{r}\n• {rdl} — {s}×{r}\n• Випади — 3×12/ногу\n• Ікри — 4×15",
            f"💪 Верхня частина тіла\n• {press} — {s}×{r}\n• {row} — {s}×{r}\n• {ohp} — 3×{r}\n• Біцепс — 3×{r}",
            f"🏃 Кардіо + кор\n{cardio}",
            f"🔄 Повне тіло\n• {squat} — 3×15\n• {press} — 3×15\n• {row} — 3×15\n• Берпі — 3×10",
        ]
    elif days >= 3:
        plans = [
            f"🦵 Нижня частина тіла\n• {squat} — {s}×{r}\n• {rdl} — {s}×{r}\n• Випади — 3×10/ногу\n• Ікри — 4×15",
            f"💪 Верхня частина тіла\n• {press} — {s}×{r}\n• {row} — {s}×{r}\n• {ohp} — 3×{r}\n• Біцепс — 3×{r}",
            f"🏃 Кардіо + повне тіло\n{cardio}\n• {squat} — 3×15",
        ]
    else:
        plans = [
            f"💪 Верхня частина тіла\n• {press} — {s}×{r}\n• {row} — {s}×{r}\n• {ohp} — 3×{r}",
            f"🦵 Нижня + кардіо\n• {squat} — {s}×{r}\n• {rdl} — 3×{r}\n{cardio}",
        ]

    return plans[(day_num - 1) % len(plans)]


def parse_exercise(text: str) -> dict | None:
    """One exercise: "жим 80кг 4×5". None if it has no sets or no name."""
    sr = _SETS.search(text)
    if not sr:
        return None
    before   = _WEIGHT.search(text[:sr.start()])
    w_match  = before or _WEIGHT.search(text, sr.end())  # "жим 80кг 4×5" or "жим 4×5 80кг"
    weight   = float(w_match.group(1).replace(",", ".")) if w_match else 0.0
    name = re.sub(
        rf"\b(з?роби(?:в|ла)|викона(?:в|ла)|did|вправи|тренування|потренувався|потренувалась|потренувалася|ще|також|потім)\b|{DAY_WORDS}",
        "", text[:before.start() if before else sr.start()], flags=re.IGNORECASE,
    ).strip(" .,;:-")
    if not name:
        return None
    return {"name": name, "sets": int(sr.group(1)), "reps": str(int(sr.group(2))), "weight": str(weight)}


def _parse_exercises(text: str) -> list[dict]:
    """Parse 'жим 80кг 4x5, присід 100 3x8' from natural text."""
    # "потренувався 60 хв: жим 80кг" and "completed workout: bench 80kg" are about "жим" and "bench"
    text = re.sub(rf"(?:{_LOG.pattern})(?:[^:,;]{{0,80}}:)?|{DURATION}", " ", text, flags=re.IGNORECASE)
    parts = re.split(r",(?!\d)|;|\n|\b(?:і|та|and|then|потім)\b", text, flags=re.IGNORECASE)
    return [exercise for part in parts if (exercise := parse_exercise(part))]


def _extract_days_label(text: str) -> str:
    """Extract preferred days string from answer (e.g. 'пн/ср/пт')."""
    t = _about_days(text).lower()
    day_map = [
        ("понеділ", "Пн"), ("пн", "Пн"),
        ("вівтор", "Вт"), ("вт", "Вт"),
        ("серед", "Ср"), ("ср", "Ср"),
        ("четвер", "Чт"), ("чт", "Чт"),
        ("п'ятниц", "Пт"), ("п'ятн", "Пт"), ("пт", "Пт"),
        ("субот", "Сб"), ("сб", "Сб"),
        ("неділ", "Нд"), ("нд", "Нд"),
    ]
    seen = []
    for key, label in day_map:
        if key in t and label not in seen:
            seen.append(label)
    return " / ".join(seen) if seen else ""


def _save(user_id: str, message: str, fact: str) -> str:
    """Save what `fact`, the part of the message that happened, says about a workout. Returns the answer."""
    exercises = _parse_exercises(fact)
    duration, when = parse_minutes(own_first(without(fact, SLEEP_RE), _LOG)), day(fact)

    same_day = None
    if duration is None and not _LOG.search(fact):  # exercises alone belong to the workout of that day, if it is saved
        sessions = get_recent_workout_sessions(user_id, limit=30)
        same_day = next((s for s in sessions if s["date"][:10] == (when or days_ago(0))), None)
    if same_day:
        session_id = same_day["id"]
        set_workout_notes(session_id, f"{same_day['notes']}; {message}".lstrip("; "))
        saved = "Вправи додано до записаного тренування."
    else:
        active = get_active_workout_program(user_id)
        session_id = add_workout_session(
            user_id, duration=duration, notes=message, program_id=active["id"] if active else "", date=when
        )
        saved = "Тренування записано! " + ("Тривалість: не вказано." if duration is None else f"{duration} хв.")
    saved += day_note(when)

    for ex in exercises:
        add_exercise_log(session_id, exercise_name=ex["name"],
                         sets=ex["sets"], reps=ex["reps"], weight=ex["weight"])
    if not exercises:
        return f"{saved}\nХочеш записати вправи? Наприклад: «жим 80кг 4×5, присід 100кг 3×8»"
    lines = [
        f"• {e['name']}: {e['sets']}×{e['reps']}"
        + (f" @ {e['weight']}кг" if e["weight"] != "0.0" else "")
        for e in exercises
    ]
    return f"{saved}\n\n" + "\n".join(lines) + "\n\nВідмінна робота! 💪"


async def process(message: str, user_id: str, context: dict = None) -> tuple[str, list]:
    ctx = context or {}
    text = message.lower()

    # --- Log a completed session ---
    fact = told(message, _LOG)
    if _LOG.search(fact):
        return _save(user_id, message, fact), []

    if is_missed(message) and "?" not in message:
        return f"{NOT_SAVED} Після тренування напиши: «потренувався 40 хв».", []

    # --- User answered the program questionnaire ---
    if is_program_answer(message):
        params = _parse_program_params(message)
        days_label = _extract_days_label(message)

        # Save WorkoutProgram to Knowledge Graph
        try:
            create_workout_program(
                user_id=user_id,
                name=params["name"],
                goal=params["goal"],
                days_per_week=int(params["days"]),
                equipment=params["equipment"],
                level=params["level"],
                duration_min=int(params["duration"]),
            )
            saved_note = "\n\n✅ *Програму збережено в твоєму профілі.*"
        except Exception:
            logger.exception("Workout program was not saved")
            saved_note = "\n\n⚠️ *Програму не вдалось зберегти.*"

        program_text = _build_program(message, days_label=days_label)
        return program_text + saved_note, []

    # --- Going to gym → show today's plan from active program ---
    if any(kw in text for kw in _GOING_KW):
        active = get_active_workout_program(user_id)
        if not active:
            return (
                "У тебе ще немає програми тренувань! Давай складемо — займе 1 хвилину.\n\n"
                + _QUESTIONNAIRE
            ), []
        sessions = get_recent_workout_sessions(user_id, limit=30)
        day_num = (len(sessions) % active["days_per_week"]) + 1
        day_plan = _get_day_plan(active, day_num)
        return (
            f"Програма «{active['name']}» — День {day_num} з {active['days_per_week']}:\n\n"
            f"{day_plan}\n\n"
            f"💪 Успіхів! Після тренування напиши результати:\n"
            f"«потренувався 60 хв: жим 80кг 4×5, присід 100кг 3×8»"
        ), []

    # --- Program / plan request → show fixed questionnaire ---
    if any(kw in text for kw in _PROGRAM_KW):
        active = get_active_workout_program(user_id)
        if active:
            response = (
                f"У тебе вже є активна програма «{active['name']}» "
                f"(ціль: {active['goal']}, {active['days_per_week']} днів/тиж). "
                f"Якщо хочеш іншу, нова її замінить.\n\n{_QUESTIONNAIRE}"
            )
        else:
            response = _QUESTIONNAIRE
        return response, []

    # --- Progress / stats ---
    if any(kw in text for kw in _PROGRESS_KW):
        sessions = [s for s in get_recent_workout_sessions(user_id, limit=1000) if s["date"] >= days_ago(6)]
        if sessions:
            total_min = total_minutes(sessions)
            minutes = "" if total_min is None else f", {total_min} хвилин загалом"
            response = f"За останні 7 днів: {len(sessions)} тренувань{minutes}. Продовжуй так! 💪"
        else:
            response = "За останні 7 днів тренувань не записано. Після кожного тренування напиши «потренувався» — і я запишу."
        return response, []

    # --- Exercises without a word about a workout, as the answer to a saved one asks for them ---
    if lists_exercises(message) and "?" not in message and not any(kw in text for kw in _RECOMMEND_KW):
        if is_plain(message) and _parse_exercises(message):
            return _save(user_id, message, message), []
        return f"{NOT_SAVED} Коли зробиш, напиши лише вправи: «жим 80кг 4×5, присід 100кг 3×8»", []

    # --- General workout question ---
    sessions = get_recent_workout_sessions(user_id, limit=3)
    ctx_line = f"{len(sessions)} тренувань нещодавно." if sessions else "Тренувань ще немає."
    last_session_notes = ""
    if sessions and sessions[0].get("notes"):
        last_session_notes = f"\nОстаннє тренування (нотатки): {sessions[0]['notes'][:500]}"

    # Weight recommendation: extract actual logged weight → structured prefix
    weight_prefix = ""
    if any(kw in text for kw in _RECOMMEND_KW) and sessions:
        all_notes = " ".join(s.get("notes", "") for s in sessions)
        for ex_kw in _EXERCISES:
            if ex_kw in text:
                m = re.search(rf"{ex_kw}.*?(\d+(?:[.,]\d+)?)\s*(?:кг|kg)", all_notes, re.IGNORECASE)
                if m:
                    last_kg = float(m.group(1).replace(",", "."))
                    weight_prefix = f"Останній {ex_kw}: {last_kg:g} кг → рекомендую {last_kg + 2.5:g} кг (+2.5 кг прогрес)."
                break

    prompt = (
        f"Workout context: {ctx.get('workout', {})}. {ctx_line}{last_session_notes}\n"
        f"User: {message}"
    )

    response = await llm_respond(WORKOUT_SYSTEM, prompt)
    if not response:
        response = _QUESTIONNAIRE
    if weight_prefix:
        return f"{weight_prefix}\n\n{response}", []
    return response, []
