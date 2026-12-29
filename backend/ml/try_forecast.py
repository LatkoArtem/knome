"""How wrong the spending forecast is on invented people, next to a plain daily average.

    python -m ml.try_forecast      from the backend folder, no database needed

Each person spends by the chances in seed.py, with rent and a gym once a month. The method sees the first days and
forecasts the 30 that follow, 20 people for each month of the year: 240 forecasts in a row of the table. Invented spending is more regular than real spending, so read it as a check of
the method and not as a promise.
"""
import random
from datetime import date, timedelta

from ml.forecasting import HORIZON, WINDOW, _project, _total
from seed import MONTHLY, SPENDING

PEOPLE = 20
LAST_DAYS = [date(2026, month, 15) for month in range(1, 13)]  # the last day that the method sees


def invent(seed: int, days: int, cut: date) -> list[dict]:
    rnd, spent = random.Random(seed), []
    for n in range(days + HORIZON):
        day = cut + timedelta(days=HORIZON - n)
        for name, _, category, low, high, weekday, weekend in SPENDING:
            if rnd.random() < (weekend if day.weekday() >= 5 else weekday):
                spent.append({"amount": rnd.randint(low, high), "category": category, "description": name, "day": day})
        spent += [
            {"amount": price, "category": category, "description": name, "day": day}
            for name, _, category, price, day_of_month in MONTHLY if day.day == day_of_month
        ]
    return spent


def errors(days: int) -> tuple[float, float]:
    """Average error in percent: the forecast and the daily average times 30."""
    ours = simple = 0.0
    cases = [(seed, cut) for seed in range(PEOPLE) for cut in LAST_DAYS]
    for seed, cut in cases:
        spent = invent(seed, days, cut)
        past = [tx for tx in spent if tx["day"] <= cut]
        real = sum(tx["amount"] for tx in spent if tx["day"] > cut)
        window = sum(tx["amount"] for tx in past if (cut - tx["day"]).days < WINDOW)
        ours += abs(_total(_project(past, cut)[0]) - real) / real
        simple += abs(window / min(WINDOW, days) * HORIZON - real) / real
    return round(100 * ours / len(cases), 1), round(100 * simple / len(cases), 1)


if __name__ == "__main__":
    print("days of records | forecast, % | daily average, %")
    for days in (30, 60, 90, 120):
        ours, simple = errors(days)
        print(f"{days:15} | {ours:11} | {simple:16}")
