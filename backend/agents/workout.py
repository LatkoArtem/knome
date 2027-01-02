import logging
import re
from typing import Optional

from agents.duration import DURATION, parse_minutes
from agents.facts import DAY_WORDS, day, day_note, is_plain, not_saved, own_first, told, without
from agents.health import SLEEP_RE
from lang import count, counted, say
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
    r"початк|новач|середн|просунут|досвідчен|beginner|intermediate|advanced|tone\b|weight loss)", re.I,
)

# What the questionnaire understands. The database keeps the Ukrainian names, `term` translates them
_GOALS = {
    "маса": ("маса", "масу", "набрат", "об'єм", "mass", "muscle"),
    "схуднення": ("схуд", "похудіт", "скинут", "weight loss", "lose weight"),
    "сила": ("сила", "силу", "strength"),
    "витривалість": ("витривал", "кардіо", "endurance", "cardio"),
    "тонус": (),
}
_EQUIPMENT = {
    "штанга + гантелі": ("штанг", "диски", "лавк", "barbell"),
    "гантелі": ("гантел", "dumbbell"),
    "тренажерний зал": ("зал", "тренажер", "gym", "machines"),
    "власна вага": (),
}
_LEVELS = {
    "початківець": ("початк", "новачок", "beginner"),
    "просунутий": ("просунут", "досвідчен", "advanced"),
    "середній": (),
}
_SPORTS = {
    "футбол": ("футбол", "матч", "football", "soccer"),
    "баскетбол": ("баскетбол", "basketball"),
    "бокс/єдиноборства": ("бокс", "єдиноборств", "бойов", "mma", "boxing", "martial"),
    "біг": ("біг", "бігати", "марафон", "пробіжк", "running", "marathon"),
    "велоспорт": ("велосипед", "велоспорт", "cycling"),
    "плавання": ("плаван", "басейн", "swimming"),
    "волейбол": ("волейбол", "volleyball"),
    "теніс": ("теніс", "tennis"),
    "": (),
}
_ENGLISH = {
    "маса": "muscle mass", "схуднення": "weight loss", "сила": "strength", "витривалість": "endurance", "тонус": "tone",
    "штанга + гантелі": "barbell and dumbbells", "гантелі": "dumbbells", "тренажерний зал": "gym", "власна вага": "body weight",
    "початківець": "beginner", "просунутий": "advanced", "середній": "intermediate",
    "футбол": "football", "баскетбол": "basketball", "бокс/єдиноборства": "boxing and martial arts", "біг": "running",
    "велоспорт": "cycling", "плавання": "swimming", "волейбол": "volleyball", "теніс": "tennis",
}
_SPORT_NOTES = {
    "футбол": ("вибухові стрибки 4×8, бічні переміщення 4×30 с, ікри 4×15", "jumps 4×8, side steps 4×30 s, calves 4×15"),
    "баскетбол": ("вертикальний стрибок 4×8, швидкі зупинки 4×20 с", "vertical jumps 4×8, quick stops 4×20 s"),
    "бокс/єдиноборства": ("тіньовий бокс 3×3 хв, вибухові відтискання 4×8", "shadow boxing 3×3 min, explosive push-ups 4×8"),
    "біг": ("більше вправ на ікри, стегна й кор", "more work for the calves, thighs and core"),
    "велоспорт": ("більше вправ на квадрицепси, стегна й кор", "more work for the quads, thighs and core"),
    "плавання": ("більше вправ на широчайні, плечі й кор", "more work for the lats, shoulders and core"),
}
# squat, press, row, Romanian deadlift, overhead press, curl
_MOVES = {
    "штанга + гантелі": (
        ("Присідання зі штангою", "Barbell squat"), ("Жим штанги лежачи", "Bench press"),
        ("Тяга штанги в нахилі", "Bent-over row"), ("Румунська тяга зі штангою", "Romanian deadlift"),
        ("Жим штанги стоячи", "Overhead press"), ("Згинання на біцепс зі штангою", "Barbell curl"),
    ),
    "гантелі": (
        ("Присідання з гантелями", "Dumbbell squat"), ("Жим гантелей лежачи", "Dumbbell bench press"),
        ("Тяга гантелі в нахилі", "Dumbbell row"), ("Румунська тяга з гантелями", "Dumbbell Romanian deadlift"),
        ("Жим гантелей сидячи", "Seated dumbbell press"), ("Згинання на біцепс з гантелями", "Dumbbell curl"),
    ),
    "власна вага": (
        ("Присідання", "Squat"), ("Відтискання", "Push-ups"), ("Австралійські підтягування", "Inverted rows"),
        ("«Добрий ранок» без ваги", "Good mornings"), ("Відтискання вузьким хватом", "Close-grip push-ups"),
        ("Відтискання на трицепс від лави", "Bench dips"),
    ),
}
_WEEK = [
    ("понеділ", "Пн", "Mon"), ("пн", "Пн", "Mon"), ("mon", "Пн", "Mon"), ("вівтор", "Вт", "Tue"), ("вт", "Вт", "Tue"),
    ("tue", "Вт", "Tue"), ("серед", "Ср", "Wed"), ("ср", "Ср", "Wed"), ("wed", "Ср", "Wed"), ("четвер", "Чт", "Thu"),
    ("чт", "Чт", "Thu"), ("thu", "Чт", "Thu"), ("п'ятн", "Пт", "Fri"), ("пт", "Пт", "Fri"), ("fri", "Пт", "Fri"),
    ("субот", "Сб", "Sat"), ("сб", "Сб", "Sat"), ("sat", "Сб", "Sat"), ("неділ", "Нд", "Sun"), ("нд", "Нд", "Sun"),
    ("sun", "Нд", "Sun"),
]


def term(name: str) -> str:
    return say(name, _ENGLISH.get(name, name))


def _questionnaire() -> str:
    return say(
        "Дай відповіді по пунктах, з номерами:\n"
        "1. Яка ціль? (сила / маса / тонус / витривалість / схуднення)\n"
        "2. Є вид спорту чи активності? (футбол, бокс тощо, або «ні»)\n"
        "3. Скільки днів на тиждень і які саме? (напр: 3, пн/ср/пт)\n"
        "4. Яке обладнання? (штанга+диски / гантелі / тренажери / без обладнання)\n"
        "5. Рівень підготовки? (початківець / середній / просунутий)\n"
        "6. Скільки часу на тренування? (30 / 45 / 60 / 90 хв)",
        "Answer point by point, with the numbers:\n"
        "1. What is the goal? (strength / mass / tone / endurance / weight loss)\n"
        "2. Do you do a sport? (football, boxing and so on, or «no»)\n"
        "3. How many days a week and which ones? (for example: 3, Mon/Wed/Fri)\n"
        "4. What equipment? (barbell / dumbbells / gym / no equipment)\n"
        "5. What level? (beginner / intermediate / advanced)\n"
        "6. How long is a workout? (30 / 45 / 60 / 90 min)",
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
                    ("чотири", 4), ("тричі", 3), ("тріч", 3), ("двічі", 2), ("раз", 1),
                    ("every day", 7), ("five", 5), ("four", 4), ("three", 3), ("twice", 2), ("two", 2), ("once", 1)]:
        if word in text.lower():
            return n
    m = re.search(r'(\d)\s*(?:дн|day)', text.lower())
    return int(m.group(1)) if m else 3


def _parse_duration(text: str) -> int:
    """The answer to the last question of the questionnaire."""
    if minutes := parse_minutes(re.sub(r"(?m)^\s*6[.)]", " ", text)):  # "6.60 хв" is an answer number and 60
        return minutes
    for val, minutes in [("90", 90), ("45", 45), ("30", 30)]:
        if val in text:
            return minutes
    return 60


def _find(text: str, names: dict) -> str:
    """The first name with one of its words in the text. The last name has no words, it is for everything else."""
    return next((name for name, words in names.items() if any(word in text for word in words)), list(names)[-1])


def _parse_program_params(text: str) -> dict:
    """What the answers to the questionnaire say, in the words of the database."""
    t = text.lower()
    goal, sport = _find(t, _GOALS), _find(t, _SPORTS)
    suffix = f" ({term(sport)})" if sport else ""
    return {
        "goal": goal, "sport": sport, "days": _parse_days(text),
        "equipment": _find(t, _EQUIPMENT), "level": _find(t, _LEVELS),
        "duration": _parse_duration(text), "name": say(f"Програма {goal}", f"Plan: {term(goal)}") + suffix,
    }


def _days(goal: str, equipment: str, level: str, days: int, sport: str = "") -> list[tuple[str, str]]:
    """The name and the exercises of each day. More than four days a week start the plan again."""
    squat, press, row, rdl, ohp, curl = (say(*move) for move in _MOVES.get(equipment, _MOVES["гантелі"]))
    s, r = {"маса": ("4", "8-12"), "сила": ("5", "4-6")}.get(goal, ("3", "12-15"))
    if level == "початківець":
        s, r = "3", "10-12"
    lunges = say(f"Випади: 3×{12 if days >= 4 else 10} на ногу", f"Lunges: 3×{12 if days >= 4 else 10} per leg")
    burpees, plank = say("Берпі: 3×10", "Burpees: 3×10"), say("Планка: 3×60 с", "Plank: 3×60 s")
    if goal in ("витривалість", "схуднення") or sport:
        cardio = [say("Інтервали: 8×(30 с швидко, 90 с спокійно)", "Intervals: 8×(30 s fast, 90 s easy)"), burpees, plank]
    else:
        cardio = [say("Кардіо 15 хв (біг або скакалка)", "Cardio 15 min (run or rope)"), plank, say("Прес: 3×20", "Crunches: 3×20")]
    calves = say("Ікри: 4×15", "Calves: 4×15")

    legs = [f"{squat}: {s}×{r}", f"{rdl}: {s}×{r}", lunges, calves]
    top = [f"{press}: {s}×{r}", f"{row}: {s}×{r}", f"{ohp}: 3×{r}", f"{curl}: 3×{r}"]
    legs_name, top_name = say("Нижня частина тіла", "Lower body"), say("Верхня частина тіла", "Upper body")
    if days >= 4:
        plan = [(legs_name, legs), (top_name, top), (say("Кардіо й кор", "Cardio and core"), cardio),
                (say("Усе тіло", "Full body"), [f"{squat}: 3×15", f"{press}: 3×15", f"{row}: 3×15", burpees])]
    elif days == 3:
        plan = [(legs_name, legs), (top_name, top),
                (say("Кардіо й усе тіло", "Cardio and full body"), [*cardio, f"{squat}: 3×15", f"{press}: 3×15"])]
    else:
        plan = [(top_name, top[:3]),
                (say("Нижня частина й кардіо", "Lower body and cardio"), [f"{squat}: {s}×{r}", f"{rdl}: 3×{r}", *cardio])]
    return [(name, "\n".join(f"• {move}" for move in moves)) for name, moves in plan]


def _build_program(message: str) -> str:
    """The whole plan, from the answers to the questionnaire."""
    p = _parse_program_params(message)
    text = _about_days(message).lower()
    days = p["days"]
    when = " / ".join(dict.fromkeys(say(uk, en) for key, uk, en in _WEEK if re.search(rf"\b{key}", text)))
    title = say(f"**Програма: {count(days, 'день', 'дні', 'днів')} на тиждень**", f"**The plan: {counted(days, 'day')} a week**")
    parts = [title + (f"\n{when}" if when else "")]
    for number, (name, moves) in enumerate(_days(p["goal"], p["equipment"], p["level"], days, p["sport"])[:max(days, 1)], 1):
        parts.append(say(f"**День {number}. {name}**", f"**Day {number}. {name}**") + f"\n{moves}")
    if days > 4:
        parts.append(say("Далі знову з першого дня.", "Then start again from day 1."))
    if p["sport"] in _SPORT_NOTES:
        parts.append(f"**{term(p['sport']).capitalize()}:** " + say(*_SPORT_NOTES[p["sport"]]) + ".")
    parts.append({
        "початківець": say("Почни з легкої ваги й стеж за технікою. Відпочинок між підходами 2-3 хв.",
                           "Start with a light weight and watch the technique. Rest for 2-3 min between sets."),
        "просунутий": say("Додавай 2,5-5 кг на тиждень, поки техніка не страждає.",
                          "Add 2.5-5 kg a week while the technique holds."),
    }.get(p["level"], say("Розминка 10 хв до тренування і 10 хв розтяжки після.", "Warm up for 10 min and stretch for 10 min after.")))
    return "\n\n".join(parts)


# A finished workout: the past tense, or "gym 40 min" and nothing else
_WORKOUT = r"workout(?!\s+(?:plan|program))"
_KIND = r"(?:morning|evening|short|quick|long|home|leg|full)"
# A run, a walk, a swim or a ride. With kilometres, minutes or steps next to it: "ran out of milk" is not a run
_MUCH = (
    r"(?=(?:[^.,;!?\n]|,(?=\s*\d))*?(?<![\d.,])(?:\d{1,3}(?:[.,]\d+)?\s*(?:км|km|k|mi|miles?|год\w*|хв\w*|h|hours?|hrs?|min\w*)|"
    r"\d[\d ]*(?:крок\w*|steps))(?![^\W\d_]))"
)
_CARDIO = (
    rf"(?:(?:про|по)?біга(?:в|ла)|пробіг(?:ла)?)\b(?!\s+(?:від|до|за|по\s+(?:магаз|справ|крамн))){_MUCH}|"
    rf"(?:(?:про|по)?плава(?:в|ла)|пропли(?:в|вла)|(?:по)?гуля(?:в|ла)|ходи(?:в|ла)\s+пішки|пройш(?:ов|ла)(?=\s+(?:пішки\s+)?\d)|"
    rf"(?:по)?ката(?:в|ла)с[яь]\s+на\s+(?:вел|лиж|ковз|ролик|сноуб|самок)\w+|проїха(?:в|ла)(?=\s.*\bвел))\b{_MUCH}|"
    rf"(?:ran|jogged|walked|swam|cycled|biked|hiked)\b(?!\s+(?:out|into|over|away|late|through|errands|an?\s+(?!marathon|half|\d)|the\s)){_MUCH}|"
    r"ran\s+(?:an?\s+)?(?:half[\s-])?marathon|"
    r"went\s+(?:(?:for|on)\s+(?:an?|my|another)\s+(?:[\w-]+\s+)?(?:run|jog|swim|walk|hike|(?:bike|bicycle)\s+ride)|running|jogging|swimming|hiking|cycling)"
)
_DRILLS = (  # "зробив вправи з англійської" is about studying
    r"(?:з?роби(?:в|ла)|викона(?:в|ла))\s+(?:вправи|зарядку|розминку|розтяжку)\b(?!\s+(?:по\b|(?:з|із|зі)\s+(?!гантел|штанг|ваг|гум)))|"
    r"did\s+(?:(?:some|my)\s+)?(?:exercises|stretching|yoga|pilates|cardio)\b(?!\s+(?:in|on|from)\b)"
)
_LOG = re.compile(
    rf"\b(?:{_CARDIO}|{_DRILLS}|"
    r"(?:по)?тренува(?:в|ла)с[яь]|(?:по)?займа(?:в|ла)с[яь]\s+(?:спортом|фітнесом|йогою|пілатесом|бігом|плаванням|танцями|[ву]\s+(?:спорт)?залі)|"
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
    "going to the gym", "going to work out", "time to work out",
    "займатися спортом", "пробіжк", "пробігтись", "пробігтися", "зарядк",
]

_RECOMMEND_KW = [
    "яку вагу", "рекоменд", "наступн трен", "next workout", "наступн підхід",
    "скільки важити", "яка вага", "порад вагу", "what weight", "how much should i lift",
]

_EXERCISES = ["жим", "присід", "станова", "підтяг", "тяга"]  # and the English ones, see _EXERCISE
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


def is_record(text: str) -> bool:
    return is_finished(text) or lists_exercises(text) and is_plain(text)


def is_missed(text: str) -> bool:
    """The message has the words of a finished workout, but denies it or asks about it."""
    return bool(_LOG.search(text)) and not is_finished(text)


def lists_exercises(text: str) -> bool:
    """The message names sets of an exercise: "жим 80кг 4×5", "планка 3×60". "30x40 см, 5 кг" is a size."""
    sets = _SETS.search(text)
    return bool(sets and int(sets[1][:3]) < 20 and (_WEIGHT.search(text) or _EXERCISE.search(text)))


def _get_day_plan(program: dict, day_num: int) -> str:
    """The workout of one day of the saved program."""
    plan = _days(program["goal"], program["equipment"], program["level"], program["days_per_week"])
    name, moves = plan[(day_num - 1) % len(plan)]
    return f"**{name}**\n{moves}"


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
        saved = say("Вправи додано до записаного тренування.", "The exercises are added to the saved workout.")
    else:
        active = get_active_workout_program(user_id)
        session_id = add_workout_session(
            user_id, duration=duration, notes=message, program_id=active["id"] if active else "", date=when
        )
        saved = say(
            "Тренування записано! " + ("Тривалість: не вказано." if duration is None else f"{duration} хв."),
            "The workout is saved. " + ("Duration: not given." if duration is None else f"{duration} min."),
        )
    saved += day_note(when)

    for ex in exercises:
        add_exercise_log(session_id, exercise_name=ex["name"],
                         sets=ex["sets"], reps=ex["reps"], weight=ex["weight"])
    if not exercises and re.search(rf"\b(?:{_CARDIO})", fact, re.I):
        return saved
    if not exercises:
        return f"{saved}\n" + say(
            "Хочеш записати вправи? Наприклад: «жим 80кг 4×5, присід 100кг 3×8»",
            "To add the exercises, write for example: «bench 80kg 4×5, squat 100kg 3×8»",
        )
    lines = [
        f"• {e['name']}: {e['sets']}×{e['reps']}"
        + (say(f", {e['weight']} кг", f", {e['weight']} kg") if e["weight"] != "0.0" else "")
        for e in exercises
    ]
    return f"{saved}\n\n" + "\n".join(lines) 


async def process(message: str, user_id: str, context: dict = None) -> tuple[str, list]:
    ctx = context or {}
    text = message.lower()

    # --- Log a completed session ---
    fact = told(message, _LOG)
    if _LOG.search(fact):
        return _save(user_id, message, fact), []

    if is_missed(message) and "?" not in message:
        return f"{not_saved()} " + say(
            "Після тренування напиши: «потренувався 40 хв».", "After the workout write: «did a workout, 40 min»."
        ), []

    # --- User answered the program questionnaire ---
    if is_program_answer(message):
        params = _parse_program_params(message)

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
            saved_note = say("Програму збережено. Її видно на сторінці «Тренування».", "The plan is saved. It is on the Workouts page.")
        except Exception:
            logger.exception("Workout program was not saved")
            saved_note = say("Програму не вдалося зберегти, спробуй ще раз.", "The plan was not saved, try again.")

        return f"{_build_program(message)}\n\n{saved_note}", []

    # --- Going to gym → show today's plan from active program ---
    if any(kw in text for kw in _GOING_KW):
        active = get_active_workout_program(user_id)
        if not active:
            return (
                say("Програми тренувань ще немає. Її можна скласти за хвилину.\n\n", "There is no workout plan yet. It takes a minute to make one.\n\n")
                + _questionnaire()
            ), []
        sessions = get_recent_workout_sessions(user_id, limit=30)
        day_num = (len(sessions) % active["days_per_week"]) + 1
        day_plan = _get_day_plan(active, day_num)
        return (
            say(f"{active['name']}, день {day_num} з {active['days_per_week']}:", f"{active['name']}, day {day_num} of {active['days_per_week']}:")
            + f"\n\n{day_plan}\n\n"
            + say(
                "Після тренування напиши результати:\n«потренувався 60 хв: жим 80кг 4×5, присід 100кг 3×8»",
                "After the workout write the results:\n«completed workout 60 min: bench 80kg 4×5, squat 100kg 3×8»",
            )
        ), []

    # --- Program / plan request → show fixed questionnaire ---
    if any(kw in text for kw in _PROGRAM_KW):
        active = get_active_workout_program(user_id)
        if active:
            days = active["days_per_week"]
            response = say(
                f"У тебе вже є активна програма «{active['name']}» "
                f"(ціль: {active['goal']}, {count(days, 'день', 'дні', 'днів')} на тиждень). Нова її замінить.",
                f"You already have an active plan «{active['name']}» "
                f"(goal: {term(active['goal'])}, {counted(days, 'day')} a week). A new one will replace it.",
            ) + f"\n\n{_questionnaire()}"
        else:
            response = _questionnaire()
        return response, []

    # --- Progress / stats ---
    if any(kw in text for kw in _PROGRESS_KW):
        sessions = [s for s in get_recent_workout_sessions(user_id, limit=1000) if s["date"] >= days_ago(6)]
        if sessions:
            total_min = total_minutes(sessions)
            response = say(
                f"За останні 7 днів: {count(len(sessions), 'тренування', 'тренування', 'тренувань')}"
                + ("." if total_min is None else f", {total_min} хв загалом."),
                f"The last 7 days: {counted(len(sessions), 'workout')}" + ("." if total_min is None else f", {total_min} min in total."),
            )
        else:
            response = say(
                "За останні 7 днів тренувань не записано. Після тренування напиши «потренувався 40 хв».",
                "No workouts in the last 7 days. After a workout write «did a workout, 40 min».",
            )
        return response, []

    # --- Exercises without a word about a workout, as the answer to a saved one asks for them ---
    if lists_exercises(message) and "?" not in message and not any(kw in text for kw in _RECOMMEND_KW):
        if is_plain(message) and _parse_exercises(message):
            return _save(user_id, message, message), []
        return f"{not_saved()} " + say(
            "Коли зробиш, напиши лише вправи: «жим 80кг 4×5, присід 100кг 3×8»",
            "When it is done, write only the exercises: «bench 80kg 4×5, squat 100kg 3×8»",
        ), []

    # --- General workout question ---
    sessions = get_recent_workout_sessions(user_id, limit=3)
    ctx_line = f"Recent workouts: {len(sessions)}."
    last_session_notes = ""
    if sessions and sessions[0].get("notes"):
        last_session_notes = f"\nNotes of the last workout: {sessions[0]['notes'][:500]}"

    # Weight recommendation: extract actual logged weight → structured prefix
    weight_prefix = ""
    if any(kw in text for kw in _RECOMMEND_KW) and sessions:
        all_notes = " ".join(s.get("notes", "") for s in sessions)
        for ex_kw in [*_EXERCISES, "bench", "squat", "deadlift"]:
            if ex_kw in text:
                m = re.search(rf"{ex_kw}.*?(\d+(?:[.,]\d+)?)\s*(?:кг|kg)", all_notes, re.IGNORECASE)
                if m:
                    last_kg = float(m.group(1).replace(",", "."))
                    weight_prefix = say(
                        f"Останній {ex_kw}: {last_kg:g} кг. Наступного разу спробуй {last_kg + 2.5:g} кг.",
                        f"The last {ex_kw}: {last_kg:g} kg. Try {last_kg + 2.5:g} kg next time.",
                    )
                break

    prompt = (
        f"Workout context: {ctx.get('workout', {})}. {ctx_line}{last_session_notes}\n"
        f"User: {message}"
    )

    response = await llm_respond(WORKOUT_SYSTEM, prompt)
    if not response:
        response = _questionnaire()
    if weight_prefix:
        return f"{weight_prefix}\n\n{response}", []
    return response, []
