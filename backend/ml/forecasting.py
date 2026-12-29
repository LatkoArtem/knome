"""
Spending forecast for the next 30 days.

Payments that come once a month are found by their description and put on their dates. Everything else is the
average of the same weekday over the last 12 weeks. The method is checked on the past of the same person: it
forecasts 30 days that are already over, next to the plain daily average, and both errors go into the answer.
"""
from __future__ import annotations

import calendar
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

HORIZON = 30
MIN_DAYS = 28       # four of each weekday
WINDOW = 84         # 12 weeks
MIN_PAST = 62       # a monthly payment is seen only after the second one, so a check starts with two months of records
MAX_CHECKS = 12


@dataclass
class Forecast:
    currency: str = "UAH"
    days_of_history: int = 0
    total: float = 0.0
    by_day: list[dict] = field(default_factory=list)        # {date, amount, regular}
    categories: list[dict] = field(default_factory=list)    # {category, amount}
    regular: list[dict] = field(default_factory=list)       # {description, amount, date}
    checks: int = 0                                         # how many past months it was tried on
    error_pct: float | None = None                          # average distance from what was really spent
    simple_error_pct: float | None = None                   # the same for the plain daily average

    @property
    def enough(self) -> bool:
        return self.days_of_history >= MIN_DAYS


def _next_month(day: date, wanted: int) -> date:
    """The same day a month later, or the last day of a shorter month."""
    year, month = (day.year + 1, 1) if day.month == 12 else (day.year, day.month + 1)
    return date(year, month, min(wanted, calendar.monthrange(year, month)[1]))


def _monthly(spent: list[dict], end: date) -> list[list[dict]]:
    """Groups of the same payment, about a month apart, with a similar sum, and not stopped."""
    groups = defaultdict(list)
    for tx in spent:
        if name := tx["description"].strip().lower():
            groups[name, tx["category"]].append(tx)
    found = []
    for group in groups.values():
        group.sort(key=lambda tx: tx["day"])
        gaps = [(b["day"] - a["day"]).days for a, b in zip(group, group[1:])]
        amounts = [tx["amount"] for tx in group]
        if gaps and all(26 <= gap <= 35 for gap in gaps) and max(amounts) <= 1.3 * min(amounts) and (end - group[-1]["day"]).days <= 35:
            found.append(group)
    return found


def _project(spent: list[dict], end: date) -> tuple[list[dict], dict[str, float], list[dict]]:
    """The 30 days after `end`, from the records up to it: days, categories and monthly payments."""
    monthly = _monthly(spent, end)
    planned = {id(tx) for group in monthly for tx in group}
    first = max(min(tx["day"] for tx in spent), end - timedelta(days=WINDOW - 1))
    days_seen = [first + timedelta(days=n) for n in range((end - first).days + 1)]
    seen = [sum(day.weekday() == weekday for day in days_seen) for weekday in range(7)]
    average = defaultdict(lambda: [0.0] * 7)  # category -> an average for each weekday
    for tx in spent:
        if tx["day"] >= first and id(tx) not in planned:
            weekday = tx["day"].weekday()
            average[tx["category"]][weekday] += tx["amount"] / seen[weekday]

    days = [end + timedelta(days=n) for n in range(1, HORIZON + 1)]
    categories = {category: sum(week[day.weekday()] for day in days) for category, week in average.items()}
    regular = []
    for group in monthly:
        amount, category = group[-1]["amount"], group[-1]["category"]
        day = _next_month(group[-1]["day"], group[0]["day"].day)
        while day <= days[-1]:
            if day > end:
                regular.append({"description": group[-1]["description"], "amount": amount, "date": day.isoformat()})
                categories[category] = categories.get(category, 0) + amount
            day = _next_month(day, group[0]["day"].day)
    paid = defaultdict(float)
    for payment in regular:
        paid[payment["date"]] += payment["amount"]
    by_day = [
        {
            "date": day.isoformat(),
            "amount": round(sum(week[day.weekday()] for week in average.values()), 2),
            "regular": round(paid[day.isoformat()], 2),
        }
        for day in days
    ]
    return by_day, categories, sorted(regular, key=lambda payment: payment["date"])


def _total(by_day: list[dict]) -> float:
    return sum(day["amount"] + day["regular"] for day in by_day)


def _check(spent: list[dict], end: date) -> tuple[int, float | None, float | None]:
    """Forecast 30 days that are over and compare with what was spent. The simple rival is the daily average times 30."""
    first = min(tx["day"] for tx in spent)
    errors, simple = [], []
    cut = end - timedelta(days=HORIZON)
    while (cut - first).days + 1 >= MIN_PAST and len(errors) < MAX_CHECKS:
        past = [tx for tx in spent if tx["day"] <= cut]
        real = sum(tx["amount"] for tx in spent if cut < tx["day"] <= cut + timedelta(days=HORIZON))
        if real:
            window = [tx["amount"] for tx in past if (cut - tx["day"]).days < WINDOW]
            average = sum(window) / min(WINDOW, (cut - first).days + 1) * HORIZON
            errors.append(abs(_total(_project(past, cut)[0]) - real) / real)
            simple.append(abs(average - real) / real)
        cut -= timedelta(days=7)
    if not errors:
        return 0, None, None
    return len(errors), round(100 * sum(errors) / len(errors), 1), round(100 * sum(simple) / len(simple), 1)


def predict(transactions: list[dict], today: date | None = None) -> Forecast:
    """`transactions` in one currency: {amount, currency, category, description, date}."""
    if not transactions:
        return Forecast()
    end = (today or date.today()) - timedelta(days=1)  # today is not over yet
    spent = [
        {
            "amount": tx["amount"], "category": tx.get("category") or "інше", "description": tx.get("description") or "",
            "day": date.fromisoformat(tx["date"][:10]),
        }
        for tx in transactions
    ]
    spent = [tx for tx in spent if tx["day"] <= end]
    result = Forecast(currency=transactions[0]["currency"])
    if not spent:
        return result
    result.days_of_history = (end - min(tx["day"] for tx in spent)).days + 1
    if not result.enough:
        return result
    result.by_day, categories, result.regular = _project(spent, end)
    result.total = round(_total(result.by_day), 2)
    result.categories = [
        {"category": name, "amount": round(amount, 2)} for name, amount in sorted(categories.items(), key=lambda c: -c[1])
    ]
    result.checks, result.error_pct, result.simple_error_pct = _check(spent, end)
    return result
