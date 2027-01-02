"""
Food nutrition lookup:
1. Built-in DB — fast, offline, covers common Ukrainian/international foods
2. Open Food Facts — fallback for anything not in the built-in DB
"""
import logging
import re
from typing import Any, Optional

import httpx

logger = logging.getLogger(__name__)

_TIMEOUT = 8.0
_HEADERS = {"User-Agent": "Knome/1.0 (personal health tracker)"}

# ── Built-in nutrition DB (kcal, protein, fat, carbs per 100g) ──────────────
# Sources: USDA FoodData Central, Ukrainian nutritional tables
# As it is on the plate: grains and pasta are cooked in water, a salad is vegetables with oil
_BUILT_IN: dict[str, tuple[float, float, float, float]] = {
    # Grains / крупи
    "гречка": (92, 3.4, 0.6, 19.9),
    "buckwheat": (92, 3.4, 0.6, 19.9),
    "рис": (130, 2.7, 0.3, 28.2),
    "rice": (130, 2.7, 0.3, 28.2),
    "вівсянка": (71, 2.5, 1.5, 12.0),
    "oatmeal": (71, 2.5, 1.5, 12.0),
    "oats": (71, 2.5, 1.5, 12.0),
    "макарони": (158, 5.8, 0.9, 30.9),
    "паста": (158, 5.8, 0.9, 30.9),
    "pasta": (158, 5.8, 0.9, 30.9),
    "хліб": (265, 9.0, 3.2, 49.0),
    "bread": (265, 9.0, 3.2, 49.0),
    "гречана каша": (92, 3.4, 0.6, 19.9),
    "рисова каша": (130, 2.7, 0.3, 28.2),
    "вівсяна каша": (71, 2.5, 1.5, 12.0),
    "кукурудзяна каша": (71, 1.7, 0.5, 14.8),
    "пшоно": (119, 3.5, 1.0, 23.7),
    "перловка": (123, 2.3, 0.4, 28.2),

    # Proteins / білки
    "курка": (165, 31.0, 3.6, 0.0),
    "chicken": (165, 31.0, 3.6, 0.0),
    "куряча грудка": (165, 31.0, 3.6, 0.0),
    "chicken breast": (165, 31.0, 3.6, 0.0),
    "яйце": (155, 13.0, 11.0, 1.1),
    "egg": (155, 13.0, 11.0, 1.1),
    "яйця": (155, 13.0, 11.0, 1.1),
    "eggs": (155, 13.0, 11.0, 1.1),
    "свинина": (242, 16.0, 21.7, 0.0),
    "pork": (242, 16.0, 21.7, 0.0),
    "яловичина": (250, 26.0, 15.5, 0.0),
    "beef": (250, 26.0, 15.5, 0.0),
    "риба": (206, 20.0, 13.5, 0.0),
    "fish": (206, 20.0, 13.5, 0.0),
    "лосось": (208, 20.4, 13.4, 0.0),
    "salmon": (208, 20.4, 13.4, 0.0),
    "тунець": (144, 23.7, 5.2, 0.0),
    "tuna": (144, 23.7, 5.2, 0.0),
    "котлета": (252, 14.6, 18.0, 9.4),
    "ковбаса": (300, 12.0, 25.0, 3.0),
    "sausage": (300, 12.0, 25.0, 3.0),

    # Dairy / молочні
    "молоко": (61, 3.2, 3.2, 4.8),
    "milk": (61, 3.2, 3.2, 4.8),
    "кефір": (56, 4.3, 3.2, 4.1),
    "кисломолочний сир": (121, 14.0, 5.0, 3.5),
    "творог": (121, 14.0, 5.0, 3.5),
    "cottage cheese": (98, 11.1, 4.3, 3.4),
    "сир": (402, 23.0, 29.0, 0.0),
    "cheese": (402, 23.0, 29.0, 0.0),
    "йогурт": (61, 5.0, 3.3, 3.2),
    "yogurt": (61, 5.0, 3.3, 3.2),
    "сметана": (206, 2.8, 20.0, 3.2),
    "масло": (748, 0.9, 82.5, 0.1),
    "butter": (748, 0.9, 82.5, 0.1),

    # Vegetables / овочі
    "картопля": (87, 2.0, 0.1, 20.1),
    "potato": (87, 2.0, 0.1, 20.1),
    "морква": (41, 0.9, 0.2, 9.6),
    "carrot": (41, 0.9, 0.2, 9.6),
    "помідор": (18, 0.9, 0.2, 3.9),
    "tomato": (18, 0.9, 0.2, 3.9),
    "огірок": (16, 0.7, 0.1, 3.6),
    "cucumber": (16, 0.7, 0.1, 3.6),
    "цибуля": (40, 1.1, 0.1, 9.3),
    "onion": (40, 1.1, 0.1, 9.3),
    "капуста": (25, 1.3, 0.1, 5.8),
    "cabbage": (25, 1.3, 0.1, 5.8),
    "буряк": (43, 1.6, 0.2, 9.6),
    "beet": (43, 1.6, 0.2, 9.6),
    "перець": (31, 1.0, 0.3, 6.0),
    "pepper": (31, 1.0, 0.3, 6.0),
    "часник": (149, 6.4, 0.5, 33.1),
    "garlic": (149, 6.4, 0.5, 33.1),

    # Fruits / фрукти
    "банан": (89, 1.1, 0.3, 22.8),
    "banana": (89, 1.1, 0.3, 22.8),
    "яблуко": (52, 0.3, 0.2, 14.0),
    "apple": (52, 0.3, 0.2, 14.0),
    "апельсин": (47, 0.9, 0.1, 11.8),
    "orange": (47, 0.9, 0.1, 11.8),
    "мандарин": (53, 0.8, 0.2, 13.3),
    "груша": (57, 0.4, 0.1, 15.2),
    "pear": (57, 0.4, 0.1, 15.2),
    "виноград": (67, 0.6, 0.4, 17.2),
    "grape": (67, 0.6, 0.4, 17.2),
    "суниця": (33, 0.7, 0.3, 7.7),
    "полуниця": (33, 0.7, 0.3, 7.7),
    "strawberry": (33, 0.7, 0.3, 7.7),
    "кавун": (30, 0.6, 0.2, 7.6),
    "watermelon": (30, 0.6, 0.2, 7.6),

    # Common dishes / страви
    "борщ": (40, 1.8, 1.4, 5.2),
    "суп": (35, 2.0, 1.2, 4.5),
    "soup": (35, 2.0, 1.2, 4.5),
    "омлет": (184, 10.9, 14.8, 1.9),
    "omelette": (184, 10.9, 14.8, 1.9),
    "omelet": (184, 10.9, 14.8, 1.9),
    "вареники": (197, 7.0, 2.8, 36.4),
    "піца": (266, 11.0, 10.4, 33.0),
    "pizza": (266, 11.0, 10.4, 33.0),
    "гамбургер": (295, 17.0, 14.0, 24.0),
    "burger": (295, 17.0, 14.0, 24.0),
    "салат": (80, 1.2, 6.5, 4.5),
    "salad": (80, 1.2, 6.5, 4.5),

    # Drinks / напої
    "кава": (2, 0.3, 0.0, 0.0),
    "coffee": (2, 0.3, 0.0, 0.0),
    "чай": (1, 0.0, 0.0, 0.2),
    "tea": (1, 0.0, 0.0, 0.2),
    "сік": (46, 0.5, 0.1, 11.3),
    "juice": (46, 0.5, 0.1, 11.3),

    # Sweets / солодке
    "шоколад": (546, 5.4, 31.3, 59.4),
    "chocolate": (546, 5.4, 31.3, 59.4),
    "торт": (350, 5.0, 15.0, 50.0),
    "cake": (350, 5.0, 15.0, 50.0),
    "печиво": (480, 6.7, 20.0, 70.0),
    "cookies": (480, 6.7, 20.0, 70.0),
    "морозиво": (207, 3.5, 11.0, 23.6),
    "ice cream": (207, 3.5, 11.0, 23.6),
    "мед": (304, 0.3, 0.0, 82.4),
    "honey": (304, 0.3, 0.0, 82.4),

    # Other common / інше
    "суші": (140, 5.2, 2.8, 23.9),
    "sushi": (140, 5.2, 2.8, 23.9),
    "роли": (140, 5.2, 2.8, 23.9),
    "rolls": (140, 5.2, 2.8, 23.9),
    "горіхи": (607, 20.0, 54.0, 14.0),
    "nuts": (607, 20.0, 54.0, 14.0),
    "чіпси": (536, 7.0, 35.0, 53.0),
    "chips": (536, 7.0, 35.0, 53.0),
    "арахіс": (567, 25.8, 49.2, 16.1),
    "peanut": (567, 25.8, 49.2, 16.1),
    "авокадо": (160, 2.0, 14.7, 8.5),
    "avocado": (160, 2.0, 14.7, 8.5),
}


_DISH_SPLIT = re.compile(r"\s(?:з|зі|із|і|й|та|and|with|&|,)\s", re.IGNORECASE)
_SALAD = re.compile(r"(?:\b(?:an?|the|some)\s+)?\b(\S.*?)\s+salad\b", re.IGNORECASE)
_WITHOUT = re.compile(r"\s(?:без|without)\s", re.IGNORECASE)

_ENDING = re.compile(r"(?:ами|ями|ого|ою|ею|єю|ом|ем|єм|ам|ям|ах|ях|ів|їв|ий|им|ої|[аяуюиіїеєойь])$")
_STEMS = {"огірк": "огірок", "перц": "перец", "тунц": "тунец", "сок": "сік", "яєц": "яйц"}


def _stem(word: str) -> str:
    """One form for every case or number: "гречку" and "гречка", "strawberries" and "strawberry"."""
    if word.isascii():
        return re.sub(r"oe$", "o", re.sub(r"(?:ie|y)$", "i", re.sub(r"s$", "", word)))
    stem = _ENDING.sub("", word)
    return _STEMS.get(stem, stem)


def _stems(name: str) -> tuple[str, ...]:
    return tuple(_stem(w) for w in re.findall(r"[^\W\d_]+", name.lower()))


_BY_STEM = {_stems(name): values for name, values in _BUILT_IN.items()}


def _find(table: dict[tuple, Any], name: str) -> Any | None:
    """The food that the name ends with, by whole words: "chicken soup" is a soup, "eggplant" and "steak" are not here.

    An English name must end with it: "apple pie" is not an apple. A Ukrainian one may go on: "суп гороховий".
    """
    words = _stems(_WITHOUT.split(name)[0])
    for end in range(len(words), max(0, len(words) - 1) if name.isascii() else 0, -1):
        for size in (2, 1):  # "chicken breast" before "breast"
            if size <= end and (found := table.get(words[end - size:end])) is not None:
                return found
    return None


def is_food(name: str) -> bool:
    return _find(_BY_STEM, name) is not None


def _lookup_builtin(query: str) -> Optional[dict]:
    """
    Nutrition of a food from the table above. A dish of several foods is their average:
    'гречка з куркою' → (гречка + курка) / 2. None if the first of them is not in the table.
    "tuna salad" is a salad with tuna, like "салат із тунцем".
    """
    foods = [_find(_BY_STEM, part) for part in _DISH_SPLIT.split(_SALAD.sub(r"salad with \1", query))]
    if foods[0] is None:
        return None
    known = [f for f in foods if f is not None]
    kcal, prot, fat, carbs = (round(sum(values) / len(known), 1) for values in zip(*known))
    return {"name": query, "calories_per_100g": kcal, "protein_per_100g": prot,
            "fat_per_100g": fat, "carbs_per_100g": carbs, "source": "builtin"}


def _is_relevant(product_name: str, query: str) -> bool:
    """Check if the OFF product name is relevant to our query."""
    if not product_name:
        return False
    q_words = set(query.lower().split())
    p_words = set(product_name.lower().split())
    return bool(q_words & p_words)  # at least one word in common


async def _search_off(query: str) -> Optional[dict]:
    """Search Open Food Facts with name relevance filter."""
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT, headers=_HEADERS) as client:
            resp = await client.get(
                "https://world.openfoodfacts.org/cgi/search.pl",
                params={
                    "search_terms": query,
                    "json": "1",
                    "page_size": 8,
                    "fields": "product_name,product_name_en,nutriments",
                },
            )
            if resp.status_code != 200 or not resp.content:
                return None
            data = resp.json()
    except Exception as exc:
        logger.debug("OFF search failed for '%s': %s", query, exc)
        return None

    for product in data.get("products", []):
        name = (product.get("product_name") or product.get("product_name_en") or "").strip()
        if not _is_relevant(name, query):
            continue

        n = product.get("nutriments", {})
        kcal = n.get("energy-kcal_100g")
        if not kcal:
            kj = n.get("energy_100g") or n.get("energy-kj_100g")
            if kj:
                kcal = float(kj) / 4.184
        if not kcal or float(kcal) <= 0:
            continue

        return {
            "name": name or query,
            "calories_per_100g": round(float(kcal), 1),
            "protein_per_100g":  round(float(n.get("proteins_100g")     or n.get("proteins")     or 0), 1),
            "fat_per_100g":      round(float(n.get("fat_100g")          or n.get("fat")          or 0), 1),
            "carbs_per_100g":    round(float(n.get("carbohydrates_100g") or n.get("carbohydrates") or 0), 1),
            "source": "openfoodfacts",
        }
    return None


def _outgoing(query: str) -> str:
    """The only words of a message that may leave the computer: the first food in it, three words at most."""
    return " ".join(re.findall(r"[^\W\d_][\w'’ʼ-]*", _DISH_SPLIT.split(query)[0])[:3])


async def search_food(query: str) -> Optional[dict]:
    """
    Look up nutrition data for a food item.
    1. Checks built-in DB (fast, offline)
    2. Falls back to Open Food Facts API with a short name
    Returns per-100g nutrients, or None if not found.
    """
    result = _lookup_builtin(query)
    if result:
        return result
    name = _outgoing(query)
    return await _search_off(name) if name else None


_DEFAULT_PORTIONS: dict[str, int] = {
    "soup": 300, "борщ": 300, "суп": 300,
    "drink": 250, "juice": 250, "сік": 250, "milk": 250, "молоко": 250, "кефір": 250, "coffee": 150, "кава": 150,
    "oatmeal": 250, "вівсянка": 250, "вівсяна каша": 250,
    "bread": 60, "хліб": 60,
    "banana": 120, "банан": 120,
    "apple": 150, "яблуко": 150,
    "egg": 60, "яйце": 60, "яйця": 60,
    # nobody eats 200 g of these at once
    "butter": 10, "масло": 10, "honey": 20, "мед": 20, "sour cream": 30, "сметана": 30, "garlic": 5, "часник": 5,
    "nuts": 30, "горіхи": 30, "peanut": 30, "арахіс": 30, "cheese": 40, "сир": 40, "cottage cheese": 200, "кисломолочний сир": 200, "sausage": 80, "ковбаса": 80,
    "chocolate": 30, "шоколад": 30, "cookies": 40, "печиво": 40, "chips": 50, "чіпси": 50, "cake": 120, "торт": 120,
}


_PORTION_BY_STEM = {_stems(name): grams for name, grams in _DEFAULT_PORTIONS.items()}

# One piece where a portion is not one: "3 cookies", "2 шматки хліба"
_PIECES: dict[str, int] = {
    "bread": 30, "хліб": 30, "cookies": 12, "печиво": 12, "nuts": 5, "горіхи": 5, "peanut": 1, "арахіс": 1, "chips": 2, "чіпси": 2,
    "chocolate": 10, "шоколад": 10, "cheese": 25, "сир": 25, "potato": 100, "картопля": 100, "tomato": 100, "помідор": 100,
    "cucumber": 100, "огірок": 100, "carrot": 70, "морква": 70, "pepper": 150, "перець": 150, "onion": 100, "цибуля": 100, "grape": 5, "виноград": 5, "orange": 150, "апельсин": 150, "мандарин": 70, "pear": 170, "груша": 170,
    "strawberry": 12, "полуниця": 12, "суниця": 12, "avocado": 150, "авокадо": 150, "котлета": 80, "вареники": 20,
    "burger": 200, "гамбургер": 200, "sushi": 25, "суші": 25, "rolls": 25, "роли": 25,
}
_PIECE_BY_STEM = _PORTION_BY_STEM | {_stems(name): grams for name, grams in _PIECES.items()}
_NUMBERS = {"half": 0.5, "пів": 0.5, "two": 2, "два": 2, "дві": 2, "three": 3, "три": 3, "four": 4, "чотири": 4, "five": 5, "п'ять": 5}
_COUNT = re.compile(rf"(?<![\d.,])([1-9]\d?(?:[.,]\d)?)(?![\d.,%]|\s*(?:%|(?:ml|мл|l|л|kg|кг|cm|см)\b))|\b({'|'.join(_NUMBERS)})\b")
_SLICE = re.compile(r"\b(?:slice|piece|шмат|скибк|кус)")


def estimate_portion(food_name: str, text: str) -> int:
    """Estimate portion size in grams from text: the weight, the number of pieces, or else a usual portion, 200 g by default."""
    m = re.search(r"(\d+)\s*(?:г\b|гр\b|грам|g\b|gram)", text.lower())
    if m:
        return int(m.group(1))
    food = _DISH_SPLIT.split(food_name.lower())[0]
    if count := _COUNT.search(food):
        piece = _find(_PIECE_BY_STEM, food) or (100 if _SLICE.search(food) else 200)
        return round(piece * (_NUMBERS[count[2]] if count[2] else float(count[1].replace(",", "."))))
    return _find(_PORTION_BY_STEM, food) or 200


async def nutrition_of(name: str, text: str = "") -> Optional[dict]:
    """What the whole portion gives, its weight and where the numbers come from. None if the food is not known."""
    found = await search_food(name)
    return calculate_nutrients(found, estimate_portion(name, text)) | {"method": found["source"]} if found else None


def calculate_nutrients(per_100g: dict, grams: int) -> dict:
    """Scale per-100g values to actual portion size."""
    ratio = grams / 100
    return {
        "calories": round(per_100g["calories_per_100g"] * ratio, 1),
        "protein":  round(per_100g["protein_per_100g"]  * ratio, 1),
        "fat":      round(per_100g["fat_per_100g"]       * ratio, 1),
        "carbs":    round(per_100g["carbs_per_100g"]     * ratio, 1),
        "grams":    grams,
    }
