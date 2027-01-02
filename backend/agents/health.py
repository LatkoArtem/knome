import re
from lang import decimal, lasting, say
from agents.duration import with_halves
from agents.facts import DAY_WORDS, day, day_note, not_saved, told
from agents.financial import MONEY
from graph.queries import add_checkin, add_food_entry, average, days_ago, get_recent_checkins
from llm.client import llm_respond
from llm.prompts import HEALTH_SYSTEM
from llm.context import format_context
from integrations.food import nutrition_of

_CHECKIN_KW = ["спав", "спала", "настрій", "самопочуття", "slept", "mood", "check-in", "чекін",
               "стомл", "втомл", "виснаж", "не по собі", "нікудишній", "погано себе"]
_NEGATIVE_MOOD_KW = ["нікудишній", "жахливий", "погано", "не по собі", "стомл", "виснаж", "немає сил",
                     "нема сил", "все погано", "важко", "втомився", "втомилась"]
_SUMMARY_KW = ["здоров", "самопочуття", "настрій", "health", "how am i", "check-in", "статус"]

_NUMBER = r"(\d+(?:[.,]\d+)?)"
_HOURS = rf"{_NUMBER}\s*(?:годин\w*|год\b|г\b|hours?\b|hrs?\b|h(?![^\W\d_]))(?:\s*(?:(?:і|та|and)\s+)?(\d+)\s*(?:хв\w*|min\w*|m\b)|(?<=h)(\d\d)(?!\d))?"
# What makes a number of hours unclear: "7-8 hours", "7 or 8", "6 and a quarter". Better to ask than to save half of it
_UNCLEAR = r"(?!\s*(?:[-–—/]|(?:or|to|and a|and|чи|або|до|з|із|і|й|та)\s)\s*(?:\d|quarter|third|half|чверт|третин|половин))"
_SLEEP = r"\b(?:(?:по|про|ви)?спа(?:в|ла)(?:с[яь])?|спалос[яь]|сон|сну|slept|sleep)\b"
SLEEP_RE = re.compile(_SLEEP, re.I)
_MOOD = r"(?:настрій|самопочуття|mood)"
_ENERGY = r"(?:енергі\w|energy)"

# Whole words only: "late" and "hated" are not meals
_EATEN = r"\b(?:(?:з['’ʼ]ї(?:в|ла|м)|(?:по)?ї(?:в|ла)|ate)\b|(?:їжа|food)\s*:)"
_FOOD = re.compile(rf"{_EATEN}(.*)", re.S)
_FACTS = re.compile(rf"{_SLEEP}|{_MOOD}|{_ENERGY}|{_EATEN}", re.I)
# "ate pizza for 300", "з'їв піцу за 300 грн": an expense needs its own verb, so the meal is saved and the answer says it about the sum
PRICE = re.compile(rf"\b(?:за|for)\s+({MONEY}|\d{{2,}}(?=\s*(?:$|[,.;!?\n])))", re.I)
_MEAL = re.compile(r"\b(?:на|for)\s+(?:сніданок|обід|вечерю|breakfast|lunch|dinner)\b")
_GRAMS = re.compile(r"\b\d+\s*(?:г|гр|грам\w*|g|grams?)\b(?:\s+of\b)?")
# The name of a food ends at a punctuation mark or where another thought begins
_FOOD_END = re.compile(
    r"[,.;:!?](?=\s|$)|[()\n]|\s[-–—]\s|\b(?:за|for)\s+[$€₴]?\d|\b(?:"
    r"at|in|on|by|to|from|because|but|while|when|after|before|since|so|then|that|which|today|yesterday|nothing|i|my|it|them|out|"
    r"у|в|до|бо|але|коли|після|перед|щоб|тому|потім|який|яка|яке|сьогодні|вчора|вдома|нічого|я|мій|моя|мої|його|її|їх"
    r")\b"
)


def _parse_sleep(text: str) -> float | None:
    text = with_halves(text)
    if m := re.search(rf"{_SLEEP}\s+(?:for\s+)?(\d{{1,2}}):([0-5]\d)(?!\d|\s*(?:[-–—:]|to\b|до\b|[ap]\.?m))", text):  # slept 6:30
        hours = int(m[1]) + int(m[2]) / 60
        return round(hours, 2) if hours < 16 else None  # "went to sleep 23:30" is a time of the day
    for pattern in (
        rf"{_SLEEP}[^,.;!?\d]*,?\s*{_HOURS}{_UNCLEAR}",                     # slept only 7 hours
        rf"{_SLEEP}[\s:]+{_NUMBER}(?!\d|[.,:]\d|\s*(?:хв|min|раз|times)){_UNCLEAR}",  # slept 7
        rf"{_HOURS}\s+(?:of\s+)?{_SLEEP}",                         # 7 hours of sleep
    ):
        if m := re.search(pattern, text):
            hours, *minutes = (float(n.replace(",", ".")) for n in m.groups() if n)
            hours = round(hours + sum(minutes) / 60, 2)
            return hours if hours <= 24 else None
    return None


def _parse_score(text: str, word: str) -> int | None:
    """The number that belongs to the word: "mood 8", "mood is 8", "mood was really good today 8/10"."""
    m = (
        re.search(rf"{word}[^,.;!?\d]*(\d+)\s*/\s*10\b", text)
        or re.search(rf"{word}(?:\s+[^\W\d]+){{0,2}}[\s:=–-]*(\d+)(?!\d|\s*(?:год|г\b|хв|h\b|hour|min))", text)
    )
    return min(10, max(1, int(m.group(1)))) if m else None


def _parse_checkin(text: str) -> tuple[float | None, int | None, int | None]:
    """Sleep, mood and energy. None means that the message does not name it."""
    return _parse_sleep(text), _parse_score(text, _MOOD), _parse_score(text, _ENERGY)


_SMALL_WORDS = r"\b(?:for|of|is|was|my|i|and|я|мій|моя|і|й|та|на)\b"


def _own_words(message: str, saved: tuple) -> str:
    """The note of a check-in: the message without the parts that say only the sleep, the mood and the energy that are saved."""
    left = []
    for part in re.split(r"(?<=[,.;!\n])\s+", message):
        said = _parse_checkin(part.lower())
        more = re.sub(rf"{_HOURS}|{_SLEEP}|{_MOOD}|{_ENERGY}|{DAY_WORDS}|{_SMALL_WORDS}|[\d\W_]", "", with_halves(part), flags=re.I)
        if more or not any(said) or any(value not in (None, known) for value, known in zip(said, saved)):
            left.append(part)
    return " ".join(left).strip(" ,;")


# "slept 7-8 hours", "спав з 23 до 7": a length is there, but not a clear one
_SOME_HOURS = re.compile(rf"{_SLEEP}\s+(?:(?:for|from|about|around|only|almost|з|із|десь|приблизно|майже|лише|тільки)\s+)?\d")


def is_record(text: str) -> bool:
    """The message says how long the night was, how the person feels or what they ate."""
    fact = told(text.lower(), _FACTS)
    return _is_checkin(fact) and _parse_checkin(fact) != (None, None, None) or bool(_parse_food_name(fact))


def _is_checkin(text: str) -> bool:
    return any(w in text for w in _CHECKIN_KW)


def mentions_food(text: str) -> bool:
    return bool(_FOOD.search(text.lower()))


def _parse_food_name(text: str) -> str:
    """What was eaten: the words after "ate" up to the end of the phrase, without the rest of the message."""
    m = _FOOD.search(text)
    if not m:
        return ""
    name = _GRAMS.sub(" ", _MEAL.sub(" ", m.group(1))).strip()
    name = " ".join(_FOOD_END.split(name, maxsplit=1)[0].split())
    return re.sub(r"^(?:an?|the|some)\s+|\s+(?:і|й|та|з|зі|and|with)$", "", name)


def _llm_prompt(action: str, user_message: str, context: dict | None) -> str:
    ctx_str = format_context(context) if context else ""
    parts = [f"Action: {action}", f"User message: {user_message}"]
    if ctx_str:
        parts.insert(0, f"Context:\n{ctx_str}")
    return "\n\n".join(parts)


async def _log_food(user_id: str, food_name: str, user_message: str, when: str) -> tuple[str, str]:
    """Save a meal. Returns the answer and the same facts for the model."""
    macros = await nutrition_of(food_name, user_message)
    if not macros:
        add_food_entry(user_id, food_name, date=when)
        return (
            say(f"Записав їжу: {food_name}. Калорії не знайдено в базі.{day_note(when)}", f"Saved the meal: {food_name}. Its calories were not found.{day_note(when)}"),
            f"Logged food: «{food_name}». Nutrition data not found in Open Food Facts.",
        )
    portion = macros.pop("grams")
    add_food_entry(user_id, food_name, **macros, date=when)
    kcal, protein, fat, carbs = round(macros["calories"]), *(decimal(macros[name]) for name in ("protein", "fat", "carbs"))
    return (
        say(
            f"Записав: {food_name} (~{portion} г), {kcal} ккал.{day_note(when)}\n"
            f"Білки {protein} г, жири {fat} г, вуглеводи {carbs} г.",
            f"Saved: {food_name} (~{portion} g), {kcal} kcal.{day_note(when)}\n"
            f"Protein {protein} g, fat {fat} g, carbs {carbs} g.",
        ),
        f"Logged food: «{food_name}» (~{portion}g portion). "
        f"Nutrition: {macros['calories']} kcal, "
        f"protein {macros['protein']}g, fat {macros['fat']}g, carbs {macros['carbs']}g. Saved.",
    )


def _log_checkin(
    user_id: str, sleep: float | None, mood: int | None, energy: int | None, message: str, when: str
) -> tuple[str, str]:
    """Save a check-in. Returns the answer and the same facts for the model."""
    night = when or days_ago(0)
    before = next((c["sleep_hours"] for c in get_recent_checkins(user_id, since=night)
                   if c["date"][:10] == night and c["sleep_hours"] is not None), None)
    add_checkin(user_id, sleep, mood, energy, _own_words(message, (sleep, mood, energy)), date=when)
    short = sleep is not None and sleep < 6
    instead = say(f" замість {lasting(before * 60)}", f" instead of {lasting(before * 60)}") if before not in (None, sleep) else ""
    parts, facts = [], []  # only what is saved: on a phone the answer about three events must fit under the cards
    if sleep is not None:
        parts.append(say("сон", "sleep") + f" {lasting(sleep * 60)}{instead}" + (say(" (замало)", " (too little)") if short else ""))
        facts.append(f"sleep {sleep}h" + (" (insufficient, <6h)" if short else " (good)" if sleep >= 7 else ""))
    if mood is not None:
        parts.append(say("настрій", "mood") + f" {mood}/10")
        facts.append(f"mood {mood}/10")
    if energy is not None:
        parts.append(say("енергія", "energy") + f" {energy}/10")
        facts.append(f"energy {energy}/10")
    return say("Записав", "Saved") + f": {', '.join(parts)}.{day_note(when)}", f"Logged health check-in: {', '.join(facts)}. Saved."


def _unclear_sleep() -> str:
    return say(
        "Не зрозумів, скільки тривав сон, тому його не записано. Напиши так: «спав 6 год 30 хв».",
        "It is not clear how long the sleep was, so it was not saved. Write it like this: «slept 6 h 30 min».",
    )


async def process(user_message: str, user_id: str, context: dict | None = None) -> tuple[str, list]:
    text = user_message.lower()
    is_checkin = _is_checkin(text)

    # One message may hold a check-in and a meal: both are saved
    saved = []
    fact = told(text, _FACTS)
    when = day(fact)
    if is_checkin and (values := _parse_checkin(fact)) != (None, None, None):
        saved.append(_log_checkin(user_id, *values, user_message, when))
        if values[0] is None and _SOME_HOURS.search(fact):
            saved.append((_unclear_sleep(), "The length of the sleep was not clear and was not saved."))
    if food_name := _parse_food_name(fact):
        saved.append(await _log_food(user_id, food_name, fact, when))
        if price := PRICE.search(fact):
            sum_ = price[1].upper() if price[1].isascii() else price[1]
            saved.append((
                say(f"Витрату не записано. Напиши окремо: «витратив {sum_} на {food_name}».", f"The expense is not saved. Write it separately: «spent {sum_} on {food_name}»."),
                "The price was not saved as an expense.",
            ))
    if saved:
        fallback = "\n".join(answer for answer, _ in saved)
        action = " ".join(facts for _, facts in saved)
        response = await llm_respond(HEALTH_SYSTEM, _llm_prompt(action, user_message, context))
        # The parsed numbers always come first: they show what was saved
        return (f"{fallback}\n\n{response}" if response else fallback), []

    if fact != text and (re.search(r"\d", text) or mentions_food(text)) and "?" not in text:
        fallback = say(f"{not_saved()} Наприклад: «Спав 3 години, настрій 4».", f"{not_saved()} For example: «Slept 3 hours, mood 4».")
        action = "User says what did not happen, or plans it. Nothing was saved."
        response = await llm_respond(HEALTH_SYSTEM, _llm_prompt(action, user_message, context))
        return f"{fallback}\n\n{response}" if response else fallback, []

    if mentions_food(fact):
        fallback = say("Що їв? Наприклад: «З'їв гречку з куркою»", "What did you eat? For example: «Ate buckwheat with chicken»")
        action = "User wants to log food but no food name detected."
        response = await llm_respond(HEALTH_SYSTEM, _llm_prompt(action, user_message, context))
        return response or fallback, []

    if is_checkin and "?" not in text:  # a question gets the summary below
        is_negative = any(w in text for w in _NEGATIVE_MOOD_KW)
        is_fatigue = any(w in text for w in ["стомл", "втомл", "виснаж", "немає сил", "нема сил"])
        if _SOME_HOURS.search(fact):
            fallback = _unclear_sleep()
        elif is_fatigue:
            fallback = say(
                "Часта втома — це сигнал: треба перевірити сон і відпочинок\n"
                "Зроби чекін щоб відстежити стан здоров'я:\n"
                "«Спав N годин, настрій X, енергія Y»",
                "Being tired often is a sign to look at your sleep and rest.\n"
                "Write it down, so that the trend is visible:\n"
                "«Slept N hours, mood X, energy Y»",
            )
        elif is_negative:
            fallback = say(
                "Схоже, сьогодні не найкращий день\n"
                "Зроби швидкий чекін — це допоможе мені відстежити твій настрій і сон:\n"
                "«Спав 7 годин, настрій 4, енергія 3»",
                "It sounds like a hard day.\n"
                "A short note helps to follow your mood and sleep:\n"
                "«Slept 7 hours, mood 4, energy 3»",
            )
        else:
            fallback = say(
                "Розкажи про сон і настрій! Зроби чекін:\n«Спав 7 годин, настрій 8, енергія 7»",
                "How did you sleep and how do you feel? For example:\n«Slept 7 hours, mood 8, energy 7»",
            )
        action = "User mentioned feeling unwell/tired. Ask for check-in: sleep hours, mood 1-10, energy 1-10."
        response = await llm_respond(HEALTH_SYSTEM, _llm_prompt(action, user_message, context))
        # Always use fallback as prefix so health keywords appear
        return f"{fallback}\n\n{response}" if response else fallback, []

    # Summary
    if any(w in text for w in _SUMMARY_KW):
        checkins = get_recent_checkins(user_id, since=days_ago(6))
        if not checkins:
            fallback = say("Цього тижня записів про сон і настрій ще немає. Спробуй: «Спав 7 годин, настрій 8»", "There are no notes about sleep and mood this week yet. Try: «Slept 7 hours, mood 8»")
            action = "User asked for health summary but no check-ins recorded yet."
            response = await llm_respond(HEALTH_SYSTEM, _llm_prompt(action, user_message, context))
            return response or fallback, []
        avg_mood, avg_sleep = average(checkins, "mood"), average(checkins, "sleep_hours")
        fallback = say(
            f"Здоров'я за тиждень:\n"
            f"• Середній настрій: {'не вказано' if avg_mood is None else f'{decimal(avg_mood)}/10'}\n"
            f"• Середній сон: {'не вказано' if avg_sleep is None else lasting(avg_sleep * 60)}\n"
            f"• Записів: {len(checkins)}",
            f"Your health this week:\n"
            f"• Average mood: {'not given' if avg_mood is None else f'{decimal(avg_mood)}/10'}\n"
            f"• Average sleep: {'not given' if avg_sleep is None else lasting(avg_sleep * 60)}\n"
            f"• Records: {len(checkins)}",
        )
        action = (
            f"User requested health summary. "
            f"Last 7 days: average mood out of 10: {avg_mood}, average sleep in hours: {avg_sleep}, {len(checkins)} check-ins."
        )
        response = await llm_respond(HEALTH_SYSTEM, _llm_prompt(action, user_message, context))
        return response or fallback, []

    is_tired = any(w in text for w in _NEGATIVE_MOOD_KW)
    if is_tired:
        fallback = say(
            "Втома — це сигнал, що треба відпочинок і здоровий сон\n"
            "Зроби чекін щоб відстежити стан:\n"
            "«Спав N годин, настрій X, енергія Y»",
            "Being tired is a sign that you need rest and sleep.\n"
            "Write it down, so that the trend is visible:\n"
            "«Slept N hours, mood X, energy Y»",
        )
    else:
        fallback = say(
            "Розкажи про здоров'я! Наприклад:\n"
            "• «Спав 7 годин, настрій 8, енергія 7»\n"
            "• «З'їв гречку»\n"
            "• «Яке моє самопочуття?»",
            "Tell me about your health. For example:\n"
            "• «Slept 7 hours, mood 8, energy 7»\n"
            "• «Ate buckwheat»\n"
            "• «How is my health?»",
        )
    response = await llm_respond(HEALTH_SYSTEM, _llm_prompt("", user_message, context))
    return (f"{fallback}\n\n{response}" if response else fallback), []
