import re
from datetime import date

from lang import grouped, say
from agents.facts import DAY_WORDS, clauses, day, day_note, is_plain, not_understood, told
from graph.queries import add_transaction, get_spending, spending_line
from llm.client import llm_respond
from llm.prompts import FINANCE_SYSTEM
from llm.context import format_context
from ml.classifier import category_name, classify

_SPEND_KW = ["витрат", "куп", "заплат", "paid", "pay ", "spent", "spend", "bought", "buy"]  # about money, spent or not
# A plan or an income: there is nothing to save, and it is clear why
_NOT_SPENT = re.compile(r"\b(?:мені|нам|куп(?:ити|лю|ую|уємо|ує)|(?:за|с|о)плачу|(?:за|с|о)платити|витра(?:тити|чу|чаю)|got paid|paid (?:me|us)|buy|pay|spend)\b", re.I)
_SUMMARY = re.compile(r"скільки|\bвитрати?\b|бюджет|статистик|spending|budget|how much|summary", re.I)
_REGRET_KW = ["більше ніж хотів", "більше ніж хотіла", "перевитрат", "занадто багато витрат",
              "марно витрат", "не варт", "пошкодував", "пошкодувала", "ліміт витрат"]

_CURRENCIES = {
    "UAH": r"грн|гривень|гривн[яюі]|uah|hryvnias?|₴",
    "USD": r"usd|\$|дол(?:ар\w*)?\b|dollars?|bucks?",
    "EUR": r"euros?|eur|€|євро",
}
_CURRENCY = f"(?:{'|'.join(_CURRENCIES.values())})"
# Groups of three digits are thousands: 1 200, 1,200.50, 1 500,50. Money has no third decimal place
_SEP = "[ \u00a0\u202f,.]"
_GROUPED = rf"[1-9]\d{{0,2}}(?:{_SEP}\d{{3}})+(?:[.,]\d{{1,2}})?(?!\d)"
_NUMBER = rf"(?<![\d.,])(?!0+(?:[.,]0+)?(?![\d.,]))(?:{_GROUPED}|\d+(?:[.,]\d+)?)"  # zero is not a sum
# Only the past: "купити" and "buy" are a plan. "Мені заплатили" and "paid me" are an income
_SPENT = (
    r"(?:(?<!мені )(?<!нам )\b(?:(?:ви|по)?трат[иі](?:в|ла|ли)|купив|купила|купили|(?:за|с|о)платив|(?:за|с|о)платила|"
    r"(?:за|с|о)платили|придбав|придбала|придбали|витрачено|куплено|(?:за|с|о)плачено)|"
    r"(?<!was )(?<!got )(?<!get )\b(?:spent|paid|bought))\b(?!\s+(?:мені|нам|me|us(?!\s?\$))\b)"
)
_SPENT_RE = re.compile(rf"{_SPENT}|^\s*(?:витрат[аи]|expense)\b", re.I)
_ON = r"\b(?:на|за|on|for)"
# "купив хліб за 42", "заплатив за каву 42": the sum ends the phrase. English says "dinner for 2" about people
_ENDS = rf"(?=\s*(?:$|[,;!?\n]|\.(?!\d)|(?:{DAY_WORDS}|and|і|й|та)(?:\s|$)))"
_LAST = re.compile(
    rf"\b(?:купи(?:в|ла|ли)|придба(?:в|ла|ли))\b[^.;!?\n]*?\sза\s+({_NUMBER}){_ENDS}|"
    rf"\bbought\b[^.;!?\n]*?\sfor\s+((?=\d\d|\d+[.,]\d){_NUMBER}){_ENDS}|"
    rf"\b(?:(?:ви|по)?трат[иі](?:в|ла|ли)|(?:за|с|о)плати(?:в|ла|ли)|spent|paid)\b(?:[^.,;!?\n]*[^\W\d])?(?<!\sза)(?<!\sfor)\s+({_NUMBER}){_ENDS}",
    re.I,
)
MONEY = rf"{_NUMBER}\s*{_CURRENCY}|{_CURRENCY}\s*{_NUMBER}"


def _month_start() -> str:
    return date.today().replace(day=1).isoformat()


def _to_float(number: str) -> float:
    if re.fullmatch(_GROUPED, number):
        number = re.sub(rf"{_SEP}(?=\d{{3}})", "", number)
    return float(number.replace(",", "."))


def _amounts(text: str) -> list[re.Match]:
    """Sums of money in the order of the message."""
    found = list(re.finditer(MONEY, text, re.I))
    if not found and _SPENT_RE.search(text):
        # "spent 250 on groceries": no currency means hryvnia. "spent 2 hours on..." is not money
        first = re.search(rf"{_SPENT}\s+(?:(?:{DAY_WORDS}|about|around|десь|приблизно|майже)\s+)?({_NUMBER})(?=\s+{_ON}\s)", text, re.I)
        found = list(re.compile(rf"{_NUMBER}(?=\s+{_ON}\s)", re.I).finditer(text, first.start(1))) if first else []
        if not found and (last := _LAST.search(text)):
            found = [re.compile(_NUMBER).match(text, last.start(last.lastindex))]
    return found


def _parse_amount_currency(text: str) -> tuple[float, str] | None:
    if not (found := _amounts(text)):
        return None
    amount = found[0].group()
    currency = next((code for code, words in _CURRENCIES.items() if re.search(words, amount, re.I)), "UAH")
    return _to_float(re.search(_NUMBER, amount).group()), currency


def is_expense(text: str) -> bool:
    """The message says that money was spent and how much."""
    text = told(text, _SPENT_RE)
    return bool(_SPENT_RE.search(text) and _amounts(text))


def _spending(text: str) -> str:
    """The part with the sum that was spent: "знижка на 100 грн, заплатив 400 грн за взуття" is about 400."""
    sums = [m.group() for m in _amounts(text)]
    for clause, _ in clauses(text):
        if (verb := _SPENT_RE.search(clause)) and (own := _amounts(clause)):
            after = clause[verb.start():]
            # "замість кави за 60 грн купив чай за 40 грн": with a sum on both sides the one after the verb is right
            part = after if len(own) > len(_amounts(after)) > 0 else clause
            return part if [m.group() for m in _amounts(part)] != sums else text
    return text


def _description(text: str) -> str:
    """What the money went on: the words after the verb, or before it, without the amount, the day and the preposition."""
    message, amounts = text, _amounts(text)
    if len(amounts) == 1 and not re.search(MONEY, text, re.I):  # "купив хліб за 42" reads like "купив хліб за 42 uah"
        text = f"{text[:amounts[0].end()]} uah{text[amounts[0].end():]}"
    if len(amounts) > 1:  # "coffee for 60 and tea for 40": only the first one is saved
        first, second = amounts[:2]
        cut = text[:first.end() if re.search(rf"{_ON}\s*$", text[:first.start()], re.I) else second.start()]
        text = cut if _SPENT_RE.search(cut) else text
    before, after = _SPENT_RE.split(text, maxsplit=1)
    before = re.sub(r"\b(?:я|ми|також|ще|щойно|нарешті|i|we|also|just|finally|have)\b|['’]ve\b", " ", before, flags=re.I)
    for part in (after, before):
        part = re.sub(rf"(?:{_ON}\s+)?(?:{MONEY})|^\s*{_NUMBER}(?=\s+{_ON}\s)|{DAY_WORDS}", " ", part, flags=re.I)
        for sentence in re.split(r"[.!?\n](?=\s|$)", part):
            sentence = re.sub(rf"^\W*{_ON}\s|\s(?:{_ON}|and|і|й|та)\W*$", " ", f" {sentence} ", flags=re.I)
            sentence = re.sub(r"\s+(?=[,;:])", "", " ".join(sentence.split())).strip(" ,.:;!-")
            if len(sentence) > 2:
                return sentence
    return message.strip()


def _llm_prompt(action: str, user_message: str, context: dict | None) -> str:
    ctx_str = format_context(context) if context else ""
    parts = [f"Action: {action}", f"User message: {user_message}"]
    if ctx_str:
        parts.insert(0, f"Context:\n{ctx_str}")
    return "\n\n".join(parts)


async def process(user_message: str, user_id: str, context: dict | None = None) -> tuple[str, list]:
    text = user_message.lower()

    if is_expense(user_message):
        fact = told(user_message, _SPENT_RE)
        spending = _spending(fact)
        amount, currency = _parse_amount_currency(spending)
        desc, when = _description(spending), day(fact)
        category, _, _ = await classify(f"{_SPENT_RE.search(spending).group()} {desc}", amount)
        add_transaction(user_id, amount, currency, category, desc, date=when)
        money = grouped(amount, 0 if amount == int(amount) else 2)
        saved = say(f"Записав: {money} {currency}, {category}.{day_note(when)}", f"Saved: {money} {currency}, {category_name(category)}.{day_note(when)}")
        if len(_amounts(fact)) > 1:
            saved += say(
                "\nУ повідомленні кілька сум, записано лише одну. Інші витрати напиши окремо.",
                "\nThe message has several sums and only one is saved. Write the others separately.",
            )
        action = f"Logged expense: {amount} {currency} on «{category}» ({desc}). Saved."
        response = await llm_respond(FINANCE_SYSTEM, _llm_prompt(action, user_message, context))
        # The parsed numbers always come first: they show what was saved
        return f"{saved}\n\n{response}" if response else saved, []

    # Spending regret — suggest budget
    if any(w in text for w in _REGRET_KW):
        spending = get_spending(user_id, since=_month_start())
        budget_note = say(
            "Постав ліміт на місяць на сторінці «Фінанси»: там видно, скільки вже витрачено в кожній категорії.",
            "Set a monthly limit on the Money page: it shows how much of each category is already spent.",
        )
        if spending["count"]:
            fallback = say(
                f"Розумію! Витрачено вже {spending_line(spending)} цього місяця.\n{budget_note}",
                f"I see. You have already spent {spending_line(spending)} this month.\n{budget_note}",
            )
        else:
            fallback = say(f"Зрозумів — треба контролювати витрати, для цього є бюджет.\n{budget_note}", f"A budget helps to keep spending under control.\n{budget_note}")
        action = "User expressed regret about overspending. Suggest setting up a budget."
        response = await llm_respond(FINANCE_SYSTEM, _llm_prompt(action, user_message, context))
        return (f"{fallback}\n\n{response}" if response else fallback), []

    if _SUMMARY.search(text):
        spending = get_spending(user_id, since=_month_start())
        if not spending["count"]:
            fallback = say("Цього місяця витрат ще не записано. Спробуй: «Витратив 500 грн на їжу»", "No spending is saved this month yet. Try: «Spent 500 UAH on food»")
            action = "User asked for spending summary but no transactions recorded this month."
            response = await llm_respond(FINANCE_SYSTEM, _llm_prompt(action, user_message, context))
            return response or fallback, []
        total = spending_line(spending)  # 20 USD and 20 UAH must not become 40
        lines = "\n".join(f"• {category_name(cat)}: {grouped(amt)}" for cat, amt in spending["by_category"].items())
        if spending["other_currencies"]:
            lines += say(f"\nКатегорії пораховано лише в {spending['currency']}.", f"\nThe categories count only {spending['currency']}.")
        # Always include structured data to prevent LLM hallucination of amounts
        prefix = say(f"Твої витрати цього місяця (всього: {total}):\n{lines}", f"Your spending this month ({total} in total):\n{lines}")
        action = (
            f"User asked how much they spent. "
            f"Total: {total} this month. "
            f"By category: {lines}"
        )
        response = await llm_respond(FINANCE_SYSTEM, _llm_prompt(action, user_message, context))
        return f"{prefix}\n\n{response}" if response else prefix, []

    if any(w in text for w in _SPEND_KW):
        if _SPENT_RE.search(told(user_message, _SPENT_RE)):
            fallback = say("Вкажи суму. Наприклад: «Витратив 200 грн на каву»", "How much was it? For example: «Spent 200 UAH on coffee»")
            action = "User wants to log expense but no amount detected."
        elif is_plain(text) and "?" not in text and not _NOT_SPENT.search(text) and not _SPENT_RE.search(text):
            fallback = f"{not_understood()} " + say("Напиши так: «витратив 90 на обід».", "Write it like this: «spent 90 on lunch».")
            action = "The message is not clear. Nothing was saved."
        else:
            fallback = say(
                "Нічого не записано: я зберігаю лише витрати, які вже зроблено. Коли купиш, напиши: «Купив книгу за 300 грн». Для списку покупок: «купити молоко».",
                "Nothing was saved: I keep only what is already spent. After you buy it, write: «Bought a book for 300 UAH». For the shopping list: «buy milk».",
            )
            action = "User talks about money that is not spent: a plan, a question or a denial. Nothing was saved."
        response = await llm_respond(FINANCE_SYSTEM, _llm_prompt(action, user_message, context))
        return f"{fallback}\n\n{response}" if response else fallback, []

    fallback = say(
        "Можу записати витрату або показати статистику. Наприклад:\n"
        "• «Витратив 500 грн на їжу»\n"
        "• «Заплатив $20 за Spotify»\n"
        "• «Які мої витрати?»",
        "I can save an expense or show your spending. For example:\n"
        "• «Spent 500 UAH on food»\n"
        "• «Paid $20 for Spotify»\n"
        "• «How much did I spend?»",
    )
    response = await llm_respond(FINANCE_SYSTEM, _llm_prompt("", user_message, context))
    return response or fallback, []
