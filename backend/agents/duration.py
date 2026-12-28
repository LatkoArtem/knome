"""How long something lasted, read from a message."""
import re

_N = r"(\d+(?:[.,]\d+)?)"
# "1.5 hours", "1 год 30 хв", "1h 30m", "45 min". Not after a digit or a separator: "1/2 hour" is not two hours
DURATION = (
    rf"(?<![\d.,:/])(?:{_N}\s*(?:годин\w*|год|hours?|hrs?|h)(?![^\W\d_])(?:\s*(?:(?:і|та|and)\s+)?{_N}\s*(?:хв\w*|min\w*|m\b))?|"
    rf"{_N}\s*(?:хв\w*|min\w*))"
    r"(\s+(?:ago|тому)\b(?!\s+що))?"
)


def parse_minutes(text: str) -> int | None:
    """None means that the message does not say how long, or says more than a day. "2 hours ago" does not count."""
    for match in re.finditer(DURATION, text, re.I):
        *numbers, ago = match.groups()
        if not ago:
            hours, extra, alone = (float((n or "0").replace(",", ".")) for n in numbers)
            minutes = hours * 60 + extra + alone
            return round(minutes) if minutes <= 24 * 60 else None
    return None
