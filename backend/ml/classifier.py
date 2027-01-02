"""
Transaction category classifier.

Rule-based scoring always runs first (works offline, zero latency).
The model is asked only when no keyword matches and Ollama is reachable.

Supported categories mirror the frontend CATEGORIES list:
  їжа | транспорт | розваги | навчання | здоров'я | комунальні | одяг | інше
"""
from __future__ import annotations

import logging
import re
from typing import Optional

from integrations.food import is_food
from lang import say

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Category definitions
# ---------------------------------------------------------------------------

# Each entry is the start of a word, so one stem covers every case: "кав'ярн" is кав'ярня and кав'ярні.
# A short stem lists its endings, otherwise "газ" would find "газета" and "bar" would find "barber".
_RULES: dict[str, list[str]] = {
    "їжа": [
        r"їж(?:а|у|і|ею)\b", "ресторан", "кафе", r"кав(?:а|у|и|і|ою)\b", "кав['’ʼ]ярн", "coffee", "(?:sea|fast)?food",
        "grocer", "cafe", "pizza", "піц", "lunch", "dinner", "breakfast", "обід", "вечер", "снідан",
        "макдональдс", "mcdonald", "kfc", "(?:cheese|ham)?burger", "(?:чіз|гам)?бургер", "суші", "sushi",
        "продукт(?!ив)", "супермаркет", "supermarket", "атб", "atb", "сільпо", "silpo", r"фор[ауиі]\b", r"fora\b",
        "novus", "новус", "варус", "varus", "ашан", "auchan",
        r"(?:spent|bought|витратив|витратила|купив|купила)\b.*\b(?:water|вод[уи])\b",  # "paid for water" is a bill
        "delivery", "доставк", "glovo", "uklon food", "bolt food", "meest",
        "пекарн", "bakery", "снек", "snack", "морозив", "ice cream",
        "шаурм", "shawarma", r"суп(?:и|у|ом|ів)?\b", "борщ", "хліб", "молок", "м['’ʼ]яс", "овоч", "фрукт",
    ],
    "транспорт": [
        "метро", "metro", "таксі", "taxi", "uber", "bolt", "uklon",
        r"(?:mini)?bus(?:es)?\b", "автобус", "маршрут[кц]", "тролейбус", "трамва",
        "транспорт", "transport", "бензин", "petrol", "fuel", r"пальн(?:е|ого|им)\b",
        "паркінг", "parking", "парков[кц]", "поїзд", r"trains?\b", "електрич[кц]",
        "укрзалізниц", "ukrzaliznytsia", "квитк", "квиток", "ticket",
        "авіа", "airline", "ryanair", "wizz", "мотоцикл", "велосипед",
    ],
    "розваги": [
        r"кіно(?!а\b)", "cinema", "concert", "концерт", "(?:video)?game", r"(?:відео)?гр(?:а|у|и|і|ою)\b", "(?:відео)?ігр",
        "steam", "playstation", "розваг", "entertainment", "netflix", "spotify", "youtube premium",
        "apple tv", "hbo", "disney", "patreon", "twitch", "стрімінг",
        "театр", "theatre", "музе[йюїя]", "museum", r"парк(?:у|и|ом|ів)?\b", "escape room",
        "боулінг", "bowling", "більярд", "karaoke", "караоке",
        r"бар(?:у|и|і|ом|ів)?\b", r"bars?\b", r"клуб(?:у|и|і|ом|ів)?\b", r"(?:night)?clubs?\b",
        r"пив(?:о|а|ом)\b", "beer", r"вин(?:о|а|ом)\b", "wine",
    ],
    "навчання": [
        "курс", "course", "книг", "книж", r"(?:e-?|audio|text)?books?\b", "udemy", "coursera", "prometheus",
        "навчан", "learning", "education", "tutorial", "підписк[ауи] на курс",
        "skillshare", "duolingo", "lingoda", "preply", "репетитор", "tutor",
        "університет", "university", "(?:авто)?школ", "school", "олімпіад",
        "конференц", "conference", "вебінар", "webinar",
        "leetcode", "pluralsight", "linkedin learning",
    ],
    "здоров'я": [
        "апте[кц]", "pharmac", r"лік(?:и|ів|ами)\b", "таблет", "medicine",
        "лікар", "doctor", "hospital", "кліні[кц]", "clinic",
        "gym", "спортзал", "фітнес", "fitness", "yoga", r"йог(?:а|у|и|ою)\b",
        "здоров", "health", "стоматолог", "dentist", "окуліст",
        "аналіз", "analysis", "лабораторі", r"labs?\b", "мрт", r"узд\b",
        "зубн", "toothpaste", "вітамін", "vitamin", "протеїн", "protein", "supplement",
    ],
    "комунальні": [
        "комунал", "utilit", "інтернет", "internet", "wi-?fi",
        "телефон", "phone", "мобільн", "mobile", "київстар", "kyivstar",
        "vodafone", "lifecell", "електрик", "electric", r"газ(?:у|ом)?\b", r"gas\b",
        r"вод(?:а|у|и|ою)\b", r"water\b", "опален", "heating",
        "оренд", r"rent\b", "квартир", "apartment", "страх(?:ов|ув)", "insurance",
        "icloud", "google one", "subscri",
    ],
    "одяг": [
        "одяг", "clothes", "clothing", "взутт", "shoe", "шопінг", "shopping",
        "zara", "h&m", r"hm\b", "uniqlo", "reserved", "lcwaikiki",
        "футбол(?:к|ок)", "джинс", "jeans", "курт(?:к|ок|ц)", "jacket", "пальто", "coat",
        "кросівк", "кросівок", "светр", "сороч", "штан", "сукн", "шкарпет", "черевик", "чоб[іо]т",
        "sneaker", "sweater", r"(?:t-?)?shirts?\b", r"dress(?:es)?\b", "trousers", r"pants\b", "socks", r"boots?\b",
        "сум(?:к|ок|ц)", r"bags?\b", "аксесуар", "accessor",
    ],
}
_PATTERNS = {
    # not after a letter: "ATB" is found in "LIQPAY*ATB" and in "shop_atb"
    category: [re.compile(rf"(?<![^\W\d_])(?:{stem})") for stem in stems] for category, stems in _RULES.items()
}

ALL_CATEGORIES = list(_RULES.keys()) + ["інше"]
DEFAULT_CATEGORY = "інше"

# The database keeps the Ukrainian names, an English answer translates them
_ENGLISH = {
    "їжа": "food", "транспорт": "transport", "розваги": "fun", "навчання": "learning",
    "здоров'я": "health", "комунальні": "bills", "одяг": "clothes", "інше": "other",
}


def category_name(category: str) -> str:
    return say(category, _ENGLISH.get(category, category))

# Minimum number of matched keywords to consider it a confident rule match
_HIGH_CONFIDENCE_THRESHOLD = 2
_LOW_CONFIDENCE_THRESHOLD  = 1


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower().strip())


def classify_rule(description: str) -> tuple[str, float]:
    """
    Pure rule-based classification.
    Returns (category, confidence) — confidence in [0, 1].
    """
    text = _normalize(description)
    scores: dict[str, int] = {}

    for cat, patterns in _PATTERNS.items():
        hits = sum(1 for pattern in patterns if pattern.search(text))
        if hits:
            scores[cat] = hits

    if not scores:
        return ("їжа", 0.5) if is_food(text) else (DEFAULT_CATEGORY, 0.0)

    best_cat = max(scores, key=lambda c: scores[c])
    best_hits = scores[best_cat]

    if best_hits >= _HIGH_CONFIDENCE_THRESHOLD:
        confidence = min(0.95, 0.7 + best_hits * 0.1)
    else:
        confidence = 0.5

    return best_cat, round(confidence, 2)


async def classify(
    description: str,
    amount: float = 0.0,
    use_llm: bool = True,
) -> tuple[str, float, str]:
    """
    Keywords first, the model only for a text without any.
    Returns (category, confidence, source) where source = "rule" | "llm" | "default".
    """
    if not description.strip():
        return DEFAULT_CATEGORY, 0.0, "default"

    cat, conf = classify_rule(description)

    if conf > 0 or not use_llm:
        return cat, conf, "rule"

    try:
        from llm.client import llm_respond
        cats_str = " | ".join(ALL_CATEGORIES)
        system = (
            f"Classify a financial transaction into exactly one of these categories: {cats_str}. "
            "Reply with ONLY the category name, nothing else. "
            "Use Ukrainian category names as written."
        )
        prompt = f"Transaction description: «{description}», amount: {amount}"
        result = await llm_respond(system, prompt, in_language=False)
        if result:
            result = result.strip().lower()
            for c in ALL_CATEGORIES:
                if result == c or result in c or c in result:
                    return c, 0.85, "llm"
    except Exception as exc:
        logger.debug("LLM classifier failed: %s", exc)

    return cat, conf, "rule"


def classify_sync(description: str) -> str:
    """Synchronous rule-based only — for use in agents (already in async context)."""
    cat, _ = classify_rule(description)
    return cat
