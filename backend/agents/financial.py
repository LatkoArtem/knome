import re
from datetime import date

from graph.queries import add_transaction, get_spending
from llm.client import llm_respond
from llm.prompts import FINANCE_SYSTEM
from llm.context import format_context
from ml.classifier import classify

_SPEND_KW = ["витрат", "куп", "заплат", "paid", "spent", "bought", "buy"]
_SUMMARY_KW = ["скільки", "витрати", "бюджет", "статистик", "spending", "budget", "how much", "summary"]
_REGRET_KW = ["більше ніж хотів", "більше ніж хотіла", "перевитрат", "занадто багато витрат",
              "марно витрат", "не варт", "пошкодував", "пошкодувала", "ліміт витрат"]

_CURRENCY_MAP = {
    "грн": "UAH", "uah": "UAH", "₴": "UAH",
    "usd": "USD", "$": "USD", "дол": "USD",
    "eur": "EUR", "€": "EUR", "євро": "EUR",
}
_CURRENCY = r"(?:грн|uah|₴|usd|\$|€|eur|дол|євро)"
# Groups of three digits are thousands: 1 200, 1,200.50, 1 500,50. Money has no third decimal place
_SEP = "[ \u00a0\u202f,.]"
_GROUPED = rf"[1-9]\d{{0,2}}(?:{_SEP}\d{{3}})+(?:[.,]\d{{1,2}})?(?!\d)"
_NUMBER = rf"(?<![\d.,])(?:{_GROUPED}|\d+(?:[.,]\d+)?)"
_SPENT = "витратив|витратила|купив|купила|заплатив|заплатила|spent|paid|bought"
_ON = "(?:на|за|on|for)"


def _month_start() -> str:
    return date.today().replace(day=1).isoformat()


def _to_float(number: str) -> float:
    if re.fullmatch(_GROUPED, number):
        number = re.sub(rf"{_SEP}(?=\d{{3}})", "", number)
    return float(number.replace(",", "."))


def _parse_amount_currency(text: str) -> tuple[float, str] | None:
    for pattern in (rf"(?P<n>{_NUMBER})\s*(?P<cur>{_CURRENCY})", rf"(?P<cur>{_CURRENCY})\s*(?P<n>{_NUMBER})"):
        if m := re.search(pattern, text, re.IGNORECASE):
            return _to_float(m["n"]), _CURRENCY_MAP[m["cur"].lower()]
    # "spent 250 on groceries": no currency means hryvnia. "spent 2 hours on..." is not money
    m = re.search(rf"(?:{_SPENT})\s+({_NUMBER})(?=\s+{_ON}\s)", text, re.IGNORECASE)
    return (_to_float(m[1]), "UAH") if m else None


def is_expense(text: str) -> bool:
    """The message says that money was spent and how much."""
    text = text.lower()
    return any(w in text for w in _SPEND_KW) and _parse_amount_currency(text) is not None


def _description(message: str) -> str:
    """What the money went on: the message without the verb, the amount and the preposition."""
    text = re.sub(rf"^(?:{_SPENT})\s*", "", message, flags=re.IGNORECASE)
    text = re.sub(rf"{_CURRENCY}\s*{_NUMBER}|{_NUMBER}\s*{_CURRENCY}|^{_NUMBER}(?=\s+{_ON}\s)", " ", text, flags=re.IGNORECASE)
    text = re.sub(rf"^\s*{_ON}\s+|\s+{_ON}\s*$", "", text, flags=re.IGNORECASE)
    text = " ".join(text.split()).strip(" ,.-")
    return text if len(text) > 2 else message


def _llm_prompt(action: str, user_message: str, context: dict | None) -> str:
    ctx_str = format_context(context) if context else ""
    parts = [f"Action: {action}", f"User message: {user_message}"]
    if ctx_str:
        parts.insert(0, f"Context:\n{ctx_str}")
    return "\n\n".join(parts)


async def process(user_message: str, user_id: str, context: dict | None = None) -> tuple[str, list]:
    text = user_message.lower()
    parsed = _parse_amount_currency(text)

    # Spending regret — suggest budget
    if any(w in text for w in _REGRET_KW):
        spending = get_spending(user_id, since=_month_start())
        budget_note = "Постав ліміт на місяць на сторінці «Фінанси»: там видно, скільки вже витрачено в кожній категорії."
        if spending["count"]:
            fallback = f"Розумію! Витрачено вже {spending['total']:.0f} {spending['currency']} цього місяця.\n{budget_note}"
        else:
            fallback = f"Зрозумів — треба контролювати витрати, для цього є бюджет.\n{budget_note}"
        action = "User expressed regret about overspending. Suggest setting up a budget."
        response = await llm_respond(FINANCE_SYSTEM, _llm_prompt(action, user_message, context))
        return (f"{fallback}\n\n{response}" if response else fallback), []

    # Summary FIRST — "Скільки витратив?" must not fall into the expense-log branch
    spends = any(w in text for w in _SPEND_KW)
    if any(w in text for w in _SUMMARY_KW) and not (parsed and spends):
        spending = get_spending(user_id, since=_month_start())
        if not spending["count"]:
            fallback = "Цього місяця витрат ще не записано. Спробуй: «Витратив 500 грн на їжу»"
            action = "User asked for spending summary but no transactions recorded this month."
            response = await llm_respond(FINANCE_SYSTEM, _llm_prompt(action, user_message, context))
            return response or fallback, []
        total, currency = spending["total"], spending["currency"]
        lines = "\n".join(f"• {cat}: {amt:.0f}" for cat, amt in spending["by_category"].items())
        # Always include structured data to prevent LLM hallucination of amounts
        prefix = f"Твої витрати цього місяця (всього: {total:.0f} {currency}):\n{lines}"
        action = (
            f"User asked how much they spent. "
            f"Total: {total:.0f} {currency} this month across {spending['count']} transactions. "
            f"By category: {lines}"
        )
        response = await llm_respond(FINANCE_SYSTEM, _llm_prompt(action, user_message, context))
        return f"{prefix}\n\n{response}" if response else prefix, []

    # Log transaction
    if spends:
        if parsed:
            amount, currency = parsed
            desc = _description(user_message)
            category, _, _ = await classify(desc, amount)
            add_transaction(user_id, amount, currency, category, desc)
            fallback = f"Записав: {amount} {currency} — {category}."
            action = f"Logged expense: {amount} {currency} on «{category}» ({desc}). Saved."
            response = await llm_respond(FINANCE_SYSTEM, _llm_prompt(action, user_message, context))
            return response or fallback, []
        fallback = "Вкажи суму. Наприклад: «Витратив 200 грн на каву»"
        action = "User wants to log expense but no amount detected."
        response = await llm_respond(FINANCE_SYSTEM, _llm_prompt(action, user_message, context))
        return response or fallback, []

    fallback = (
        "Можу записати витрату або показати статистику. Наприклад:\n"
        "• «Витратив 500 грн на їжу»\n"
        "• «Заплатив $20 за Spotify»\n"
        "• «Які мої витрати?»"
    )
    response = await llm_respond(FINANCE_SYSTEM, _llm_prompt("", user_message, context))
    return response or fallback, []
