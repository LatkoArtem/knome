"""Forecast, burnout score, repetition schedule, spending categories and the bank import."""
import time
import uuid
from datetime import date, timedelta

import httpx
import pytest

from graph.queries import add_checkin, add_learning_session, add_transaction
from integrations import monobank
from ml import burnout, forecasting, sm2
from main import app
from ml.classifier import classify_sync


def _ago(days):
    return (date.today() - timedelta(days=days)).isoformat()


def _spent(amount, day, description="обід", currency="UAH"):
    return {"amount": amount, "currency": currency, "category": "їжа", "description": description, "date": _ago(day)}


def test_forecast_knows_the_weekday():
    weekend = [day for day in range(1, 85) if (date.today() - timedelta(days=day)).weekday() >= 5]
    result = forecasting.predict([_spent(700, day) for day in weekend])
    for day in result.by_day:
        assert day["amount"] == (700 if date.fromisoformat(day["date"]).weekday() >= 5 else 0)


def test_forecast_puts_a_monthly_payment_on_its_day():
    today = date(2026, 12, 29)
    rent = [
        {"amount": amount, "currency": "UAH", "category": "комунальні", "description": name, "date": f"2026-{month}-05"}
        for month, name, amount in (("09", "Оренда", 6000), ("10", "оренда ", 6000), ("11", "Оренда", 6500), ("12", "Оренда", 6500))
    ]
    result = forecasting.predict(rent, today)
    assert result.regular == [{"description": "Оренда", "amount": 6500, "date": "2027-01-05"}]
    assert result.total == 6500 and result.categories == [{"category": "комунальні", "amount": 6500}]
    # it stopped two months ago
    assert forecasting.predict(rent, date(2027, 2, 20)).regular == []


def test_forecast_is_checked_on_the_months_that_are_over():
    result = forecasting.predict([_spent(100, day) for day in range(1, 126)])
    assert (result.days_of_history, result.total, result.checks) == (125, 3000, 5)
    assert result.error_pct == result.simple_error_pct == 0
    jump = forecasting.predict([_spent(100 if day > 30 else 200, day) for day in range(1, 93)])
    assert (jump.checks, jump.error_pct) == (1, 50)  # nobody could know that the spending doubles


@pytest.mark.parametrize("days, enough, checks", [(27, False, 0), (28, True, 0), (91, True, 0), (92, True, 1)])
def test_forecast_says_how_much_it_knows(days, enough, checks):
    result = forecasting.predict([_spent(100, day) for day in range(0, days + 1)])  # today is not over and does not count
    assert (result.enough, result.checks) == (enough, checks)
    assert bool(result.by_day) == enough


def test_forecast_route_does_not_mix_currencies(person):
    assert person.get("/api/ml/forecast/{id}").json()["enough"] is False
    for day in range(30):
        add_transaction(person.id, 100, "UAH", "їжа", "обід", date=_ago(day))
    add_transaction(person.id, 1000, "USD", "інше", "ноутбук", date=_ago(1))
    result = person.get("/api/ml/forecast/{id}").json()
    assert (result["currency"], result["total"]) == ("UAH", 3000)


@pytest.mark.parametrize("mood, sleep, level", [(8, 8, "low"), (5, 6, "medium"), (2, 4, "high")])
def test_burnout_level(person, mood, sleep, level):
    for day in range(7):
        add_checkin(person.id, sleep, mood, energy=mood, date=_ago(day))
        add_learning_session(person.id, 30, "SQL", date=_ago(day))
        add_learning_session(person.id, 30, "SQL", date=_ago(day + 7))
    result = person.get("/api/ml/burnout/{id}").json()
    assert (result["level"], result["model"]) == (level, "rule_based")


def test_burnout_sees_a_drop_in_learning():
    fine = [{"mood": 8, "sleep_hours": 8, "energy": 8}]
    assert burnout.predict(fine, 7, 7).score == 0
    assert burnout.predict(fine, 1, 7).factors == ["learning_drop:85%"]


@pytest.mark.parametrize("minutes, texts", [
    ([], ["коротку сесію замість довгої", "Цього тижня ще немає навчання"]),
    ([10], ["коротку сесію замість довгої"]),
    ([40, 40], ["чи вплине це сьогодні на навчання"]),
])
def test_short_night_and_learning_are_linked_once(person, minutes, texts):
    add_checkin(person.id, 4, 8, 8)
    for duration in minutes:
        add_learning_session(person.id, duration, "")
    tips = [tip["text"] for tip in person.get("/api/insights/{id}").json()["insights"]]
    assert len(tips) == len(texts) and all(any(text in tip for tip in tips) for text in texts), tips


def test_tips_of_the_demo_are_about_the_records(server):
    demo = server.post("/api/auth/demo", headers={"Accept-Language": "ua"}).json()
    headers = {"Authorization": f"Bearer {demo['token']}", "Accept-Language": "ua"}
    tips = [tip["text"] for tip in server.get(f"/api/insights/{demo['user_id']}", headers=headers).json()["insights"]]
    assert "Сьогодні час повторити SQL." in tips and not any("Харчування" in tip or "ккал" in tip for tip in tips), tips


def test_demo_button_gives_everybody_their_own_data(server):
    first, second = (server.post("/api/auth/demo", headers={"Accept-Language": "en"}).json() for _ in range(2))
    assert first["user_id"] != second["user_id"]
    headers = {"Authorization": f"Bearer {first['token']}"}
    page = server.get(f"/api/finance/summary/{first['user_id']}", headers=headers).json()
    assert "Groceries" in {t["description"] for t in page["recent_transactions"]}
    assert server.get(f"/api/finance/summary/{second['user_id']}", headers=headers).status_code == 403


def test_sm2_schedule():
    ease, interval, repetitions = 2.5, 0, 0
    intervals = []
    for _ in range(4):
        ease, interval, repetitions = sm2.sm2_next(ease, interval, repetitions, 5)
        intervals.append(interval)
    assert intervals[:2] == [1, 6] and intervals[2] < intervals[3]
    assert sm2.sm2_next(ease, interval, repetitions, 1)[1:] == (1, 0)  # forgotten: from the start


@pytest.mark.parametrize("text, category", [
    ("кава і круасан", "їжа"), ("Uber додому", "транспорт"), ("Netflix", "розваги"), ("щось дивне", "інше"),
    # every case of a word
    ("їжу", "їжа"), ("каву", "їжа"), ("піцу", "їжа"), ("вечерю", "їжа"), ("хліб і молоко", "їжа"), ("маршрутку", "транспорт"),
    ("гру", "розваги"), ("книгу", "навчання"), ("книжки", "навчання"), ("аптеку", "здоров'я"), ("ліки в аптеці", "здоров'я"),
    ("оренду", "комунальні"), ("воду", "комунальні"), ("газ", "комунальні"), ("куртку", "одяг"),
    # a keyword inside another word is not that word
    ("магазин", "інше"), ("програму", "інше"), ("газету", "інше"), ("barber", "інше"), ("training", "інше"), ("facebook", "інше"),
    # as a bank writes it
    ("LIQPAY*ATB", "їжа"), ("shop_atb", "їжа"),
    # every food that the app knows, and it does not take the words of the other categories
    ("milk", "їжа"), ("bread", "їжа"), ("tea", "їжа"), ("juice", "їжа"), ("сік", "їжа"), ("яйця", "їжа"), ("сир", "їжа"), ("курку", "їжа"),
    ("ковбаса", "їжа"), ("купив воду", "їжа"), ("bought water", "їжа"), ("paid water", "комунальні"), ("зубна паста", "здоров'я"),
    ("apple watch", "інше"), ("кросівки", "одяг"), ("светр", "одяг"), ("a new dress", "одяг"), ("sneakers", "одяг"),
])
def test_category_by_words(text, category):
    assert classify_sync(text) == category


# ── Monobank, on a stub of its API ───────────────────────────────────────────

@pytest.fixture
def bank(monkeypatch):
    """Answers like api.monobank.ua. Amounts are in kopecks, spending is negative."""
    five_days_ago = int(time.time()) - 5 * 86400
    payments = [
        {"id": "a1", "time": five_days_ago, "description": "Кав'ярня", "mcc": 5814, "amount": -8500, "currencyCode": 980},
        {"id": "a2", "time": five_days_ago + 60, "description": "Кав'ярня", "mcc": 5814, "amount": -8500, "currencyCode": 980},
        {"id": "a3", "time": five_days_ago, "description": "Uber", "mcc": 9999, "amount": -15050, "currencyCode": 980},
        {"id": "a4", "time": five_days_ago, "description": "Зарплата", "mcc": 4829, "amount": 5000000, "currencyCode": 980},
    ]

    def answer(request):
        if request.headers["X-Token"] != "good":
            return httpx.Response(403, json={"errorDescription": "Unknown 'X-Token'"})
        if request.url.path == "/personal/client-info":
            return httpx.Response(200, json={"name": 'Олена "Тест"'})
        return httpx.Response(200, json=payments)

    real = httpx.AsyncClient
    monkeypatch.setattr(monobank.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(answer), **kw))


def test_bank_import_keeps_dates_and_runs_twice_safely(person, bank):
    assert person.post("/api/monobank/setup/{id}", {"token": "bad"}).status_code == 401
    assert person.post("/api/monobank/setup/{id}", {"token": "good"}).json()["name"] == 'Олена "Тест"'

    first = person.post("/api/monobank/sync/{id}").json()
    second = person.post("/api/monobank/sync/{id}").json()
    assert (first["imported"], second["imported"], second["skipped"]) == (3, 0, 3)

    saved = person.get("/api/finance/summary/{id}").json()
    assert saved["by_category"] == {"їжа": 170, "транспорт": 150.5}
    assert {t["date"][:10] for t in saved["recent_transactions"]} == {_ago(5)}
    assert "token" not in person.get("/api/monobank/status/{id}").text


def test_seed_fills_every_page(server, monkeypatch, capsys):
    import seed

    monkeypatch.setattr(seed, "EMAIL", f"{uuid.uuid4().hex}@example.com")
    seed.main()
    password = capsys.readouterr().out.split("Password: ")[1].split()[0]
    signed_in = server.post("/api/auth/login", json={"email": seed.EMAIL, "password": password})
    assert signed_in.status_code == 200
    user_id, headers = signed_in.json()["user_id"], {"Authorization": f"Bearer {signed_in.json()['token']}"}
    forecast = server.get(f"/api/ml/forecast/{user_id}", headers=headers).json()
    assert forecast["days_of_history"] == seed.SPENDING_DAYS and forecast["checks"] == 5
    assert [payment["description"] for payment in forecast["regular"]] == ["Оренда кімнати", "Спортзал"]

    def due():
        return [topic["topic_name"] for topic in server.get(f"/api/learning/due/{user_id}", headers=headers).json()["due"]]

    assert due() == ["SQL"]
    server.post(f"/api/learning/review/{user_id}", json={"topic_name": "SQL", "quality": 4}, headers=headers)
    assert due() == []

    pages = [path for path, methods in app.openapi()["paths"].items() if "get" in methods and path.endswith("/{user_id}")]
    answers = {path: server.get(path.format(user_id=user_id), headers=headers).status_code for path in pages}
    assert len(pages) > 25 and set(answers.values()) == {200}, answers

    seed.main()  # a second run replaces the account
    assert "Password: " in capsys.readouterr().out
    assert server.post("/api/auth/login", json={"email": seed.EMAIL, "password": password}).status_code == 401
