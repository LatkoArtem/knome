"""Only what happened is saved, on the day when it happened, and it changes only what was named."""
from datetime import date, timedelta

import pytest

NOTHING = "Нічого не записано"


def _records(person):
    return person.get("/api/user/export/{id}").json()["records"]


@pytest.mark.parametrize("phrases", [
    pytest.param([
        "Хочу купити ноутбук за 30000 грн", "Чи варто купити телефон за 8000 грн?", "не купив каву за 60 грн",
        "I want to buy a laptop for $1000", "Should I buy a phone for $500?", "I haven’t paid $20 for Spotify",
        "Купив каву за 60 грн?", "Якби купив телефон за 8000 грн, шкодував би", "купив би телефон за 8000 грн",
        "I almost bought a phone for $500", "Планую витратити 500 грн на їжу", "Мені заплатили 5000 грн", "I got paid $1000",
    ], id="money"),
    pytest.param([
        "Сьогодні не потренувався", "не зробила тренування", "haven't worked out this week", "Tomorrow, gym for 1 hour",
        "Plan for tomorrow: gym 1 hour, read 30 pages, sleep 8 hours",
        "Завтра жим 80кг 4×5, присід 100кг 3×8", "не робив жим 80кг 4×5", "Тренер сказав робити жим 80кг 4×5",
    ], id="workout"),
    pytest.param([
        "I haven't slept for 20 hours", "не спав 24 години", "no sleep for 20 hours", "I need 8 hours of sleep",
        "goal: sleep 8 hours", "не з'їв піцу", "I almost ate a pizza",
    ], id="health"),
    pytest.param([
        "Завтра треба вивчити SQL 2 години", "Я не позаймався сьогодні 30 хвилин", "haven't studied for 3 hours",
        "не прочитав 30 сторінок",
    ], id="learning"),
])
def test_plan_denial_or_question_is_not_a_record(person, phrases):
    answers = person.ask(*phrases)
    assert [phrase for phrase, answer in zip(phrases, answers) if NOTHING not in answer] == []
    assert _records(person) == {}


def test_phrase_without_a_record_and_without_a_hint_saves_nothing_either(person):
    person.ask(
        "Скільки я витратив, 500 грн чи більше?", "Is 6 hours of sleep enough?", "I want to read 30 pages",
        "I trained a model for 2 hours", "I worked out the budget", "Everything worked out well", "finished my workout plan",
        "яку вагу на жим 4×5", "жим 80кг 4×5?", "посилка 30x40 см, 5 кг", "режим роботи 5х2",
        "завтра починаю 25 хв", "не подав заявку на вакансію аналітика", "не зателефонував мамі",
        "Didn't buy a laptop for $1000, bought a cable", "Didn't pay $20 for Spotify, bought tea",
        "ran out of milk", "ran a meeting for 30 min", "walked home, worked 8 hours", "завтра біг 5 км", "didn't run 5 km",
        "бігала по магазинах 3 години", "зробив вправи з англійської 30 хв", "не купив хліб за 42", "bought dinner for 2", "ate out",
        "didnt spend 100 UAH on coffee, bought tea", "витратив 0 грн на каву", "Didn't study SQL for 1 hour. Read a book", "Didn't learn SQL for 1 hour. Read a book",
    )
    assert _records(person) == {}


@pytest.mark.parametrize("phrase, page, fields", [
    ("Не купив каву за 60 грн, купив чай за 40 грн", "Transaction", {"amount": 40, "description": "чай"}),
    ("Купив каву за 60 грн. Що далі?", "Transaction", {"amount": 60, "description": "каву"}),
    ("Купив квиток на завтра за 500 грн", "Transaction", {"amount": 500, "description": "квиток на завтра"}),
    ("Хочу записати, що витратив 200 грн на каву", "Transaction", {"amount": 200, "description": "каву"}),
    ("За таксі заплатив 200 грн", "Transaction", {"amount": 200, "description": "таксі"}),
    ("Треба купити подарунок за 500 грн", "ShoppingItem", {"name": "подарунок за 500 грн"}),
    ("need to buy milk", "ShoppingItem", {"name": "milk"}),
    ("Сьогодні не потренувався, спав 7 годин", "CheckIn", {"sleep_hours": 7}),
    ("went to sleep late and slept 5 hours", "CheckIn", {"sleep_hours": 5}),
    ("Спав 5 годин, бо не купив каву, настрій 4", "CheckIn", {"sleep_hours": 5, "mood": 4}),
    ("не вчив SQL, вчив Python 2 години", "LearningSession", {"duration": 120, "topic_id": "Python"}),
    ("Didn't buy coffee for 60 UAH, bought tea for 40 UAH", "Transaction", {"amount": 40, "description": "tea"}),
    ("Didn't pay for the 500 UAH ticket, spent 200 UAH on a taxi", "Transaction", {"amount": 200, "category": "транспорт"}),
    ("Didn't study SQL for 1 hour, studied Python for 2 hours", "LearningSession", {"duration": 120, "topic_id": "Python"}),
    ("Didn't train for 1 hour, worked out", "WorkoutSession", {"duration": None}),
    ("Didn't work out for 1 hour, trained legs", "WorkoutSession", {"duration": None}),
    ("Didn't eat 500 g of pizza, ate soup", "FoodEntry", {"name": "soup", "calories": 105}),
    # a sum or a duration of something else
    ("знижка на 100 грн, заплатив 400 грн за взуття", "Transaction", {"amount": 400, "description": "взуття"}),
    ("знижка на 100 грн, за взуття заплатив 400 грн", "Transaction", {"amount": 400, "description": "взуття"}),
    ("Знижка 100 грн, витратив 400 на взуття", "Transaction", {"amount": 400, "description": "взуття"}),
    ("замість кави за 60 грн купив чай за 40 грн", "Transaction", {"amount": 40, "description": "чай"}),
    ("Instead of a laptop for $1000 I bought a phone for $500", "Transaction", {"amount": 500, "description": "a phone"}),
    ("за 60 грн купив каву, а за 40 грн чай", "Transaction", {"amount": 60, "description": "каву"}),
    ("Кава за 60 грн, чай за 40 грн, купив", "Transaction", {"amount": 60, "description": "Кава, чай"}),
    ("Працював 8 годин, вчив SQL 2 години", "LearningSession", {"duration": 120, "topic_id": "SQL"}),
    ("Вчив SQL і Python 2 години", "LearningSession", {"duration": 120, "topic_id": "SQL і Python"}),
    ("Купив книгу на 500 сторінок, прочитав 90 сторінок", "LearningSession", {"duration": 30}),
    ("Працював 8 годин, потренувався 1 годину", "WorkoutSession", {"duration": 60}),
])
def test_fact_next_to_a_plan_or_a_denial_is_saved(person, phrase, page, fields):
    person.ask(phrase)
    saved = _records(person)
    saved.pop("TopicReview", None)
    assert list(saved) == [page]
    assert {field: saved[page][0].get(field) for field in fields} == fields


@pytest.mark.parametrize("phrase, page, days, fields", [
    ("вчора витратив 300 грн на таксі", "Transaction", 1, {"amount": 300, "description": "таксі"}),
    ("Yesterday I paid $20 for a taxi", "Transaction", 1, {"amount": 20, "description": "a taxi"}),
    ("позавчора спав 5 годин, настрій 3", "CheckIn", 2, {"sleep_hours": 5, "mood": 3}),
    ("вчора вчив SQL 2 години", "LearningSession", 1, {"duration": 120, "topic_id": "SQL"}),
    ("Вчора тренувалась 45 хв", "WorkoutSession", 1, {"duration": 45}),
    ("вчора жим 80кг 4×5", "WorkoutSession", 1, {"notes": "вчора жим 80кг 4×5"}),
    ("the day before yesterday ate pizza", "FoodEntry", 2, {"name": "pizza"}),
    ("сьогодні витратив 100 грн на каву", "Transaction", 0, {"amount": 100}),
    ("спав краще ніж вчора, 8 годин", "CheckIn", 0, {}),
])
def test_record_is_saved_on_its_day(person, phrase, page, days, fields):
    when = date.today() - timedelta(days=days)
    answer = person.ask(phrase)[0]
    saved = _records(person)[page][0] if fields else {"date": when.isoformat()}
    assert saved["date"][:10] == when.isoformat()
    assert {field: saved[field] for field in fields} == fields
    assert (f"Дата: {when:%d.%m.%Y}" in answer) == (days > 0)


def test_only_the_first_sum_is_saved_and_the_answer_says_so(person):
    both, one = person.ask("spent 100 on coffee and 200 on a taxi", "spent 100 on coffee")
    assert "записано лише одну" in both and "записано лише одну" not in one
    assert [(t["amount"], t["description"]) for t in _records(person)["Transaction"]] == [(100, "coffee")] * 2


# ── Several events in one message ────────────────────────────────────────────

@pytest.mark.parametrize("message, saved", [
    ("spent 250 on groceries, slept 8 hours, studied SQL for 40 min", {
        "Transaction": {"amount": 250, "description": "groceries"}, "CheckIn": {"sleep_hours": 8}, "LearningSession": {"duration": 40, "topic_id": "SQL"}}),
    ("вчив SQL і Python 2 години, спав 8 годин", {"LearningSession": {"duration": 120, "topic_id": "SQL і Python"}, "CheckIn": {"sleep_hours": 8}}),
    ("не потренувався, спав 7 годин, витратив 40 грн на чай", {"CheckIn": {"sleep_hours": 7}, "Transaction": {"amount": 40, "description": "чай"}}),
    ("потренувався 60 хв: жим 80кг 4×5, присід 100кг 3×8, їв борщ", {"WorkoutSession": {"duration": 60}, "FoodEntry": {"name": "борщ"}}),
    ("slept 7 hours, ran 5 km in 30 minutes and ate oatmeal", {"CheckIn": {"sleep_hours": 7}, "WorkoutSession": {"duration": 30}, "FoodEntry": {"name": "oatmeal"}}),
])
def test_every_event_of_a_message_goes_to_its_area(person, message, saved):
    person.ask(message)
    records = _records(person)
    for other in ("TopicReview", "ExerciseLog"):
        records.pop(other, None)
    assert {kind: len(rows) for kind, rows in records.items()} == dict.fromkeys(saved, 1)
    assert {kind: {field: records[kind][0].get(field) for field in fields} for kind, fields in saved.items()} == saved


def test_the_day_is_the_same_for_every_event_after_it(person):
    person.ask("yesterday spent 250 on groceries and slept 8 hours", "вчора витратив 300 на таксі, сьогодні спав 6 годин")
    today, yesterday = (date.today() - timedelta(days=days) for days in (0, 1))
    records = _records(person)
    assert {t["date"][:10] for t in records["Transaction"]} == {yesterday.isoformat()}
    assert {c["sleep_hours"]: c["date"][:10] for c in records["CheckIn"]} == {8: yesterday.isoformat(), 6: today.isoformat()}


def test_an_event_that_is_not_clear_is_named(person):
    answer = person.ask("витратив 250 на продукти, спав погано")[0]
    assert "Записав: 250 UAH" in answer and "Не записано: «спав погано»" in answer
    assert [t["description"] for t in _records(person)["Transaction"]] == ["продукти"]


@pytest.mark.parametrize("message, tasks, other", [
    # the examples under the field, in one message
    ("витратив 250 на продукти, задача: подзвонити в банк", ["подзвонити в банк"], {"Transaction": "продукти"}),
    ("spent 250 on groceries, task: call the bank", ["call the bank"], {"Transaction": "groceries"}),
    ("задача: подзвонити в банк, витратив 250 на продукти", ["подзвонити в банк"], {"Transaction": "продукти"}),
    ("задача: здати звіт завтра. Задача: помити авто, спав 7 годин", ["здати звіт завтра", "помити авто"], {"CheckIn": None}),
    ("Привіт! Задача: купити хліб", ["купити хліб"], {}),
    ("spent 250 on groceries, need to buy milk", [], {"Transaction": "groceries", "ShoppingItem": "milk"}),
    # a task keeps its own words
    ("task: call the bank, high priority", ["call the bank, high priority"], {}),
    ("task: go to the shop, buy milk and bread", ["go to the shop, buy milk and bread"], {}),
    ("task: sleep 8 hours, gym 40 min", ["sleep 8 hours, gym 40 min"], {}),
])
def test_a_task_next_to_a_record_is_a_task(person, message, tasks, other):
    answer = person.ask(message)[0]
    records = _records(person)
    assert sorted(t["title"] for t in records.pop("Task", [])) == sorted(tasks) and all(f"«{title}»" in answer for title in tasks)
    assert {kind: row.get("description") or row.get("name") for kind, [row] in records.items()} == other


@pytest.mark.parametrize("message, name, unsaved", [
    ("витратив 250 на продукти, подзвонив мамі", "продукти", "подзвонив мамі"),
    ("подзвонив мамі, витратив 250 на продукти", "продукти", "подзвонив мамі"),
    ("spent 250 on groceries, idea: new app", "groceries", "idea: new app"),
    ("spent 250 on groceries and cleaned the kitchen", "groceries", "cleaned the kitchen"),
    ("spent 250 on groceries, grateful for the sun", "groceries", "grateful for the sun"),
    ("витратив 250 на таксі, взяв парасолю", "таксі", "взяв парасолю"),
    # it is still about the purchase
    ("купила хліба, масла, приправ, огірків і слив за 250 грн", "хліба, масла, приправ, огірків і слив", None),
    ("bought a table for 250 UAH, made in Italy", "a table, made in Italy", None),
    ("витратив 250 на вечерю, продукти: сир, хліб", "вечерю, продукти: сир, хліб", None),
    ("spent 250 on milk, dried fruit and eggs", "milk, dried fruit and eggs", None),
])
def test_words_about_something_else_are_not_the_name_of_an_expense(person, message, name, unsaved):
    answer = person.ask(message)[0]
    assert [t["description"] for t in _records(person)["Transaction"]] == [name]
    assert f"Не записано: «{unsaved}»" in answer if unsaved else "Не записано" not in answer


def test_words_next_to_a_learning_session_or_a_task_are_named_too(person):
    study, task = person.ask("вивчав SQL 40 хв, подзвонив мамі", "подзвонив мамі, задача: здати звіт")
    assert "Тема: SQL" in study and "Не записано: «подзвонив мамі»" in study
    assert "«здати звіт»" in task and "Не записано: «подзвонив мамі»" in task


# ── A finished task ──────────────────────────────────────────────────────────

@pytest.mark.parametrize("tasks, report, closed", [
    (["call the bank, urgent", "buy the ticket"], "completed task: buy the ticket", "buy the ticket"),
    (["buy the ticket to Lviv", "buy the ticket"], "completed task: buy the ticket", "buy the ticket"),
    (["buy the ticket", "buy the ticket"], "completed task: buy the ticket", "buy the ticket"),
    (["здати звіт", "помити авто"], "виконала задачу помити авто", "помити авто"),
    (["здати звіт", "помити авто"], "готово: звіт", "здати звіт"),
    (["report"], "report task done", "report"),
    (["здати звіт"], "виконав задачу", "здати звіт"),
    # none of them, or not clear which one
    (["здати звіт"], "виконав задачу помити авто", None),
    (["продати авто"], "виконав задачу помити авто", None),
    (["call the bank"], "completed task: wash the car", None),
    (["здати звіт", "написати звіт"], "виконав задачу звіт", None),
    (["здати звіт", "помити авто"], "виконав задачу", None),
    (["здати звіт"], "не виконав задачу здати звіт", None),
])
def test_only_the_named_task_is_closed(person, tasks, report, closed):
    *_, answer = person.ask(*(f"task: {title}" for title in tasks), report)
    assert [t["title"] for t in _records(person)["Task"] if t["status"] == "done"] == ([closed] if closed else [])
    if closed is None:
        assert "не закрито" in answer and all(title in answer for title in tasks)


# ── Two currencies ───────────────────────────────────────────────────────────

def test_other_currencies_are_named_next_to_the_total(person):
    *_, total = person.ask(
        "spent 250 on groceries", "витратив 100 грн на каву", "витратив 90 грн на каву",
        "Spent $15 on groceries", "Paid $20 for Spotify", "How much did I spend?",
    )
    assert "всього: 440 UAH + 35 USD" in total and "лише в UAH" in total
    summary = person.get("/api/finance/summary/{id}").json()
    assert (summary["total_spent"], summary["currency"], summary["other_currencies"]) == (440, "UAH", {"USD": 35})
    assert "440 UAH + 35 USD" in person.ask("Покажи аналіз мого тижня")[0]
    assert "440 UAH + 35 USD" in person.post("/api/report/weekly/{id}").json()["report"]
    person.post("/api/finance/budget/{id}", {"category": "їжа", "limit_amount": 1000})
    limit = person.get("/api/finance/budgets/{id}").json()[0]
    assert (limit["spent"], limit["currency"]) == (440, "UAH")


def test_one_payment_abroad_does_not_change_the_main_currency(person):
    total = person.ask("Витратив 500 грн на їжу", "Заплатив $20 за Spotify", "Скільки я витратив?")[2]
    assert "всього: 500 UAH + 20 USD" in total and "їжа: 500" in total


def test_net_worth_is_counted_for_each_currency(person):
    for kind, field, amount, currency in (
        ("asset", "value", 84000, "UAH"), ("asset", "value", 1000, "USD"), ("debt", "amount", 1500, "USD"), ("debt", "amount", 200, "EUR"),
    ):
        person.post(f"/api/networth/{kind}/{person.id}", {"name": "x", field: amount, "currency": currency})
    totals = person.get("/api/networth/summary/{id}").json()["by_currency"]
    assert {t["currency"]: (t["total_assets"], t["total_debts"], t["net_worth"]) for t in totals} == {
        "UAH": (84000, 0, 84000), "USD": (1000, 1500, -500), "EUR": (0, 200, -200)}


def test_subscriptions_are_counted_for_each_currency(person):
    for amount, currency, cycle in ((100, "UAH", "monthly"), (1200, "UAH", "yearly"), (10, "USD", "monthly")):
        person.post("/api/subscriptions/{id}", {"name": "x", "amount": amount, "currency": currency, "billing_cycle": cycle})
    each = {"UAH": 200, "USD": 10}
    assert person.get("/api/subscriptions/{id}").json()["monthly_totals"] == each
    summary = person.get("/api/subscriptions/summary/{id}").json()
    assert (summary["monthly_totals"], summary["by_category"]) == (each, {"other": each})
