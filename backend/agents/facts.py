"""Only what happened is saved. A denial, a plan or a question about it is not a record."""
import re
from datetime import date, timedelta

# Words that look the same in a record and in a plan: "sleep 8 hours", "read 30 pages", "gym 40 min"
_UNCLEAR = r"(?:сон|сну|тренування|(?:спорт)?зал|вивчення|починаю|sleep|read(?:ing)?|practi[cs]e|gym|workout|training)\b"
# A new thought: a punctuation mark outside a number, or a conjunction. A list goes on, though:
# "want to rest, read 30 pages and sleep 8 hours" is one thought, and "bought coffee, 60 UAH" too
_GOES_ON = rf"(?!\s*(?:(?:and|і|та)\s+)?(?:\d|{_UNCLEAR}))"
_BOUNDARY = re.compile(
    rf"([.;!?\n]+(?!\d)|,(?!\d){_GOES_ON}|\b(?:and|then|і|й|та|потім)\b{_GOES_ON}|"
    r"\b(?:but|because|although|however|але|а|бо|хоча|проте|зате|однак)\b)",
    re.I,
)
# Right before the word: "не купив", "haven't really slept", "to read", "без сну", "almost bought"
_DENIED = re.compile(
    r"(?:\b(?:не|без|немає|нема|не було|майже|мало не|ледь не|no|without|to|almost|nearly)\s+|"
    r"\b(?:not|never|cannot|(?:have|has|had|did|do|does|was|were|is|are|could|would|should|ca|wo)n['’ʼ]?t)\s+"
    r"(?:[\w'’ʼ]+\s+){0,2})$",
    re.I,
)
# Anywhere before the word in the same thought: a condition, a wish, a question
_UNREAL = re.compile(
    r"\b(?:якби|якщо|щоб|чи|скільки|if|whether|would|could(?!\s+only)|should|might|wish|hope|how (?:much|many|long))\b",
    re.I,
)
# The same for the unclear words: a plan. "Купив квиток на завтра" is a fact, "завтра зал 1 година" is not
_AHEAD = re.compile(
    r"\b(?:після)?завтра\b|\b(?:треба|потрібно|потрібен|потрібна|хочу|хочемо|хочеться|хотів|хотіла|планую|план|"
    r"збираюс[ья]|варто|слід|мушу|буду|будемо|мрію|ціль|мета|нагадай|"
    r"wants?|wanted|needs?|will|going to|gonna|must|have to|plan(?:s|ned|ning)?|goal|let['’]?s|tomorrow|tonight|later)\b|['’]ll\b",
    re.I,
)
_WOULD = re.compile(r"\s+би?\b", re.I)  # "купив би"
# For a list without a verb of its own, "жим 80кг 4×5": it did not happen if the message has one of these anywhere
_NOT_DONE = re.compile(r"\b(?:не|майже|з?робити|зроблю|виконати|виконаю|not|never|almost|to do)\b|n['’ʼ]t\b", re.I)

DAY_WORDS = r"\b(?:the day before yesterday|позавчора|вчора|учора|yesterday|сьогодні|today)\b"
NOT_SAVED = "Нічого не записано: я зберігаю лише те, що вже відбулося."


def _happened(clause: str, end: str, words: re.Pattern) -> bool:
    """False if the clause has the words and every one of them is denied, planned or asked about."""
    found = list(words.finditer(clause))
    unreal, ahead = _UNREAL.search(clause), _AHEAD.search(clause)

    def happened(m: re.Match) -> bool:
        plan = ahead if re.match(rf"\W*{_UNCLEAR}", m.group(), re.I) else None
        return not (
            any(sign and sign.start() < m.start() for sign in (unreal, plan))
            or _DENIED.search(clause, max(0, m.start() - 60), m.start())
            or _WOULD.match(clause, m.end())
        )

    return not found or "?" not in end and any(map(happened, found))


def _clauses(text: str) -> list[tuple[str, str]]:
    parts = _BOUNDARY.split(text) + [""]
    return list(zip(parts[::2], parts[1::2]))


def told(text: str, words: re.Pattern) -> str:
    """The message without the clauses where the words did not happen: "не купив каву, купив чай" gives "купив чай"."""
    return "".join(clause + end for clause, end in _clauses(text) if _happened(clause, end, words))


def is_plain(text: str) -> bool:
    """Nothing in the message is denied, planned or asked about."""
    return not any(sign.search(text) for sign in (_NOT_DONE, _UNREAL, _AHEAD))


def without(text: str, words: re.Pattern) -> str:
    """The message without the clauses about something else."""
    return "".join(clause + end for clause, end in _clauses(text) if not words.search(clause))


def day(text: str) -> str:
    """The date that the message names, or "" for today."""
    if re.search(r"\b(?:сьогодні|today)\b", text, re.I):
        return ""
    if re.search(r"\b(?:позавчора|the day before yesterday)\b", text, re.I):
        days = 2
    elif re.search(r"(?<!ніж )(?<!як )(?<!than )\b(?:вчора|учора|yesterday)\b(?!['’]s)", text, re.I):
        days = 1
    else:
        return ""
    return (date.today() - timedelta(days=days)).isoformat()


def day_note(when: str) -> str:
    """The end of an answer about a day other than today."""
    return f" Дата: {date.fromisoformat(when):%d.%m.%Y}." if when else ""
