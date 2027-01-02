"""The rules behind the chat: what each phrase does when there is no language model."""
import asyncio
import json
import math
import re
import threading
import time
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from agents.duration import parse_minutes
from agents.financial import _parse_amount_currency, is_expense
from agents.health import _parse_checkin, _parse_food_name
from agents.learning import _extract_topic
from agents.onboarding import _extract_name
from agents.productivity import _parse_priority
from agents.workout import _parse_duration
from integrations.food import _lookup_builtin
from graph.queries import add_checkin, add_learning_session, add_transaction, add_workout_session
from graph.schema import get_connection
from llm import client as llm
from ml.classifier import classify_sync
from triggers import engine, rules, store


@pytest.mark.parametrize("phrase, expected", [
    ("Привіт!", ["Олена"]),
    ("Хочу трохи порухатись сьогодні", ["програм", "тренуванн"]),
    ("Мрію колись побувати в Японії", ["ціл"]),
    ("Знову витратив більше ніж хотів цього місяця", ["бюджет", "витрат"]),
    ("Вже давно не відкривав книгу, треба б взятись за себе", ["навчанн"]),
    ("Якось не по собі сьогодні, настрій нікудишній", ["чекін", "сон", "настрій"]),
    ("Думаю змінити роботу найближчим часом", ["резюм", "навич"]),
    ("Сьогодні справді вдалий день, все склалось добре", ["щоденник"]),
    ("Ой, завтра ж день народження мого друга Максима!", ["Максим"]),
    ("Треба б нарешті прибрати вдома, давно не робив", ["прибирання"]),
    ("Стомлююсь дуже швидко останнім часом, не знаю що з цим робити", ["сон", "відпочинок"]),
    ("Скільки коштує кава?", ["напиши, що сталося"]),
    ("你好,你今天怎么样?", ["українську та англійську"]),
])
def test_hint_is_understood(person, phrase, expected):
    answer = person.ask(phrase)[0].lower()
    assert [word for word in expected if word.lower() not in answer] == []


def test_expenses_are_saved_and_added_up(person):
    saved, _, _, total = person.ask(
        "Сьогодні витратив 850 грн на продукти в Сільпо",
        "Також заплатив 3200 грн за комунальні послуги",
        "Заплатив $20 за Spotify",
        "Скільки грошей я витратив?",
    )
    assert "850" in saved
    assert "4\u00a0050 UAH" in total and "комунальні: 3\u00a0200" in total  # 20 USD are not added to hryvnias
    summary = person.get("/api/finance/summary/{id}").json()
    assert summary["by_category"] == {"комунальні": 3200, "їжа": 850}
    assert summary["total_spent"] == 4050 and len(summary["recent_transactions"]) == 3


def test_only_this_month_counts_in_the_total_and_in_the_limit(person):
    last_month = date.today().replace(day=1) - timedelta(days=1)
    add_transaction(person.id, 999, "UAH", "їжа", "обід", date=last_month.isoformat())
    person.ask("Витратив 500 грн на їжу", "Витратив 200 грн на каву")
    person.post("/api/finance/budget/{id}", {"category": "їжа", "limit_amount": 1600})
    assert "всього: 700 UAH):\n• їжа: 700" in person.ask("Скільки я витратив?")[0]
    limit = person.get("/api/finance/budgets/{id}").json()[0]
    assert (limit["spent"], limit["pct"]) == (700, 43.8)


def test_every_expense_that_the_app_suggests_has_a_category():
    root = Path(__file__).parent.parent.parent
    agents = " ".join(path.read_text("utf-8") for path in (root / "backend/agents").glob("*.py"))
    texts = [json.loads((root / f"frontend/src/locales/{code}.json").read_text("utf-8"))["chat"] for code in ("ua", "en")]
    phrases = re.findall(r"«([^»{]+)»", agents) + [t[key] for t in texts for key in t if key.startswith("example_")]
    categories = {phrase: classify_sync(phrase) for phrase in phrases if is_expense(phrase)}
    assert len(categories) >= 5 and "інше" not in categories.values(), categories


@pytest.mark.parametrize("message, answer, page, records", [
    ("Прочитала 60 сторінок за 2 години", "120 хв", "LearningSession", [("duration", 120)]),
    ("Яке моє навчання?", "За останній тиждень: 0 хв", None, []),
    ("починаю 25 хв", "таймер не запускається. Він на сторінці «Задачі»", None, []),
    ("новий контакт Марія", "Контакт Марія додано", "Contact", [("name", "Марія")]),
    ("хочу поїхати в Карпати", "Карпати", "BucketItem", [("title", "Подорож: Карпати")]),
    ("купити молоко", "Додав до списку покупок", "ShoppingItem", [("name", "молоко")]),
    ("зробив прибирання", "Прибирання виконано", "HomeTask", [("last_done", date.today().isoformat())]),
    ("вдячний за 1. сонце 2. каву 3. друзів", "Подяку записано", "GratitudeEntry", [("item1", "сонце"), ("item3", "друзів")]),
    ("вдячна", "За що саме?", None, []),
    ("task: name", "Задачу додано: «name»", "Task", [("title", "name")]),
    ("finished workout", "Тренування записано", "WorkoutSession", [("notes", "finished workout")]),
    ("create a workout plan", "Дай відповіді по пунктах", None, []),
])
def test_phrase_that_the_app_suggests_works(person, message, answer, page, records):
    assert answer in person.ask(message)[0]
    saved = person.get("/api/user/export/{id}").json()["records"]
    assert list(saved) == ([page] if page else [])
    assert [(field, saved[page][0][field]) for field, _ in records] == records


@pytest.mark.parametrize("answers, name, days, minutes", [
    ("1. сила\n2. ні\n3. 3 дні\n4. без обладнання\n5. середній\n6. 45 хв", "Програма сила", 3, 45),
    ("1. маса 2. футбол 3. 4 — пн/вт/чт/пт 4. гантелі 5. просунутий 6. 90 хв", "Програма маса (футбол)", 4, 90),
    ("1) strength\n2) no\n3) 2\n4) no equipment\n5) beginner\n6) 30", "Програма сила", 2, 30),
])
def test_answers_to_the_questionnaire_replace_the_program(person, answers, name, days, minutes):
    old = {"name": "Стара", "goal": "тонус", "days_per_week": 5, "equipment": "власна вага", "level": "середній"}
    person.post("/api/workout/program/{id}", old)
    question, program = person.ask("create a workout plan", answers)
    assert "вже є активна програма «Стара»" in question and "6. Скільки часу на тренування?" in question
    assert "Програму збережено" in program and "Ср" not in program
    new = person.get("/api/workout/programs/{id}").json()["active"]
    assert (new["name"], new["days_per_week"], new["duration_min"]) == (name, days, minutes)


@pytest.mark.parametrize("message", [
    "вдячний за\n1. сонце\n2. каву\n3. друзів", "вправи: 1) жим штанги 80кг 4×5 2) тяга гантелі 3×8 3) присід 100кг 3×10",
])
def test_another_numbered_list_is_not_a_program(person, message):
    person.ask(message)
    assert "WorkoutProgram" not in person.get("/api/user/export/{id}").json()["records"]


def test_form_reads_exercises_like_the_chat(person):
    hint = json.loads((Path(__file__).parents[2] / "frontend/src/locales/en.json").read_text("utf-8"))["workout"]["exercises_placeholder"]
    lines = [*hint.split("\n"), "Clean and jerk 60kg 3×5", "Running 5 km"]
    person.post("/api/workout/session/{id}", {"duration": 60, "notes": "Good", "exercises": [{"name": line} for line in lines]})
    [workout] = person.get("/api/workout/sessions/{id}").json()["sessions"]
    saved = person.get(f"/api/workout/session/{workout['id']}/exercises").json()["exercises"]
    assert sorted((e["name"], e["sets"], e["reps"], e["weight"]) for e in saved) == [
        ("Bench press", 4, "5", "80.0"), ("Clean and jerk", 3, "5", "60.0"), ("Pull-ups", 3, "10", "0.0"),
        ("Running 5 km", 0, "", "0"), ("Squat", 3, "8", "100.0")]
    assert workout["notes"] == "; ".join(["Good", *lines])


@pytest.mark.parametrize("path, field, body", [
    ("/api/finance/transaction/{id}", "amount", {"category": "їжа"}),
    ("/api/finance/budget/{id}", "limit_amount", {"category": "їжа"}),
    ("/api/subscriptions/{id}", "amount", {"name": "Музика"}),
    ("/api/networth/asset/{id}", "value", {"name": "Готівка"}),
    ("/api/networth/debt/{id}", "amount", {"name": "Позика"}),
])
def test_money_is_more_than_zero(person, path, field, body):
    assert [person.post(path, {**body, field: money}).status_code for money in (-5, 0, 0.5)] == [422, 422, 200]
    assert len(sum(person.get("/api/user/export/{id}").json()["records"].values(), [])) == 1


def test_finished_task_is_not_added_again(person):
    assert "виконана" in person.ask("task: report", "completed task: report")[1]
    assert person.get("/api/productivity/tasks/{id}").json()["tasks"] == []


def test_home_task_is_done_once_and_not_added_again(person):
    person.ask("треба прибрати кухню", "зробила прибирання")
    [task] = person.get("/api/user/export/{id}").json()["records"]["HomeTask"]
    assert (task["name"], task["last_done"]) == ("Прибрати: кухню", date.today().isoformat())


def test_checkin_is_saved_for_today(person):
    answer, greeting = person.ask("Спав 7 годин, настрій 8, енергія 6", "Привіт")
    assert answer == "Записав: сон 7 год, настрій 8/10, енергія 6/10."
    assert "Ще немає чекіну" not in greeting
    summary = person.get("/api/health-domain/summary/{id}").json()
    assert (summary["avg_sleep_7d"], summary["avg_mood_7d"], summary["checkin_count"]) == (7, 8, 1)


def test_study_session_plans_a_review(person):
    person.ask("Позаймався Python 45 хвилин")
    summary = person.get("/api/learning/summary/{id}").json()
    assert (summary["total_minutes"], summary["recent_sessions"][0]["topic"]) == (45, "Python")
    assert person.get("/api/learning/due/{id}").json()["all"][0]["topic_name"] == "Python"


def _review(person):
    [review] = person.get("/api/learning/due/{id}").json()["all"]
    return review["topic_name"], review["interval_days"], review["next_review_date"]


def test_study_sessions_of_one_day_are_one_repetition(person):
    person.ask("Studied SQL for 1.5 hours", "Позаймався sql 2 години")
    person.post("/api/learning/session/{id}", {"topic": "SQL", "duration_min": 30})
    sessions = person.get("/api/user/export/{id}").json()["records"]["LearningSession"]
    assert sorted(s["duration"] for s in sessions) == [30, 90, 120]
    assert _review(person) == ("SQL", 1, _days_ago(-1))

    get_connection().execute(
        "MATCH (:User {id: $uid})-[:HAS_REVIEW]->(r:TopicReview) SET r.last_review_date = $day",
        {"uid": person.id, "day": _days_ago(1)},
    )
    person.ask("Позаймався sql 2 години")  # the first session of another day
    assert _review(person) == ("SQL", 6, _days_ago(-6))
    person.ask("Позаймався sql 2 години, але все забув")  # forgotten: from the start, even on the same day
    assert _review(person) == ("SQL", 1, _days_ago(-1))


def test_time_guessed_from_pages_is_called_a_guess(person):
    assert "30 хв навчання (приблизно, за кількістю сторінок)" in person.ask("Прочитав 60 сторінок")[0]
    assert "приблизно" not in person.ask("Прочитав 60 сторінок за 2 години")[0]


@pytest.mark.parametrize("text, minutes", [
    ("1.5 hours", 90), ("1,5 години", 90), ("2 години", 120), ("0.5 год", 30), ("45 хв", 45), ("30 min", 30),
    ("1 година 30 хвилин", 90), ("1h 30m", 90), ("1 hour and 15 minutes", 75), ("60-90 хв", 90),
    ("2 години тому", None), ("2 hours ago for 30 min", 30), ("2 години тому що треба", 120),
    ("1 and a half hours", 90), ("2 hours and a half", 150), ("1 з половиною години", 90),
    ("1/2 hour", None), ("1:30 години", None), ("100 годин", None), ("біг 500 м", None), ("9" * 400 + " год", None),
])
def test_minutes(text, minutes):
    assert parse_minutes(text) == minutes


def test_long_message_does_not_stop_the_server(person):
    start = time.monotonic()
    assert "задовге" in person.ask("потренувався " + "1" * 50_000)[0]
    assert "записано" in person.ask("потренувався " + "1" * 3_900)[0]
    assert time.monotonic() - start < 5


def test_task_from_the_chat_is_on_the_list(person):
    person.ask("Задача: купити квиток", "Нагадай заплатити за оренду", "Todo: call the bank, urgent")
    tasks = person.get("/api/productivity/tasks/{id}").json()["tasks"]
    assert sorted((t["title"], t["priority"]) for t in tasks) == [
        ("call the bank, urgent", 5), ("Нагадай заплатити за оренду", 3), ("купити квиток", 3)]


@pytest.mark.parametrize("text, priority", [
    ("buy flowers", 3), ("follow up on the lower price", 3), ("highlight the report", 3), ("нетерміново, неважлива дрібниця", 3),
    ("report, low priority", 2), ("report, high priority", 4), ("Important call", 4), ("важливий дзвінок", 4),
    ("здати звіт, низький пріоритет", 2), ("Терміново здати звіт", 5), ("critical bug", 5),
    ("urgently call the bank", 5), ("report, highest priority", 4), ("report, lowest priority", 2),
    ("Найважливіше: здати звіт", 4),
])
def test_priority_is_a_whole_word(text, priority):
    assert _parse_priority(text) == priority


@pytest.mark.parametrize("message, answer, duration, minutes_this_week, exercises", [
    ("потренувався 1,5 години", "Тренування записано! 90 хв.", 90, 90, []),
    ("потренувався, жим 80кг 4×5", "Тривалість: не вказано", None, None, [("жим", "80.0")]),
    ("потренувався 60 хв: жим 82,5кг 4×5, присід 100кг 3×8", "60 хв", 60, 60, [("жим", "82.5"), ("присід", "100.0")]),
    ("потренувався, жим 4×5 80кг", "Тривалість: не вказано", None, None, [("жим", "80.0")]),
    ("did a workout 40 min", "40 хв", 40, 40, []),
    ("gym for 1 hour", "60 хв", 60, 60, []),
    ("worked out 40 min", "40 хв", 40, 40, []),
    ("сходив у зал на 1 годину", "60 хв", 60, 60, []),
    ("completed workout: bench 80kg 4x5", "Тривалість: не вказано", None, None, [("bench", "80.0")]),
    ("trained legs today: squat 100 kg 3x8 and bench 60kg 4x10", "Тривалість", None, None, [("bench", "60.0"), ("squat", "100.0")]),
    ("bench 80kg 4x5", "Тривалість: не вказано", None, None, [("bench", "80.0")]),
    ("сьогодні зробила біцепс 12,5 кг 3×12", "Тривалість: не вказано", None, None, [("біцепс", "12.5")]),
    ("вправи: планка 3×60, 40 хв", "40 хв", 40, 40, [("планка", "0.0")]),
    ("зробив вправи 20 хв", "20 хв", 20, 20, []),
    ("ran 5 km in 30 minutes", "30 хв", 30, 30, []),
    ("went for a run, 5 km", "Тривалість: не вказано", None, None, []),
    ("пробіг 5 км за 30 хв", "30 хв", 30, 30, []),
    ("бігав 30 хвилин", "30 хв", 30, 30, []),
    ("swam 40 min", "40 хв", 40, 40, []),
    ("плавала 1 годину", "60 хв", 60, 60, []),
    ("went for a walk for 50 min", "50 хв", 50, 50, []),
    ("пройшла 5 км", "Тривалість: не вказано", None, None, []),
    ("cycled 15 km", "Тривалість: не вказано", None, None, []),
    ("каталась на велосипеді 2 години", "120 хв", 120, 120, []),
])
def test_workout_is_saved_as_it_was_told(person, message, answer, duration, minutes_this_week, exercises):
    assert answer in person.ask(message)[0]
    [workout] = person.get("/api/workout/sessions/{id}").json()["sessions"]
    saved = person.get(f"/api/workout/session/{workout['id']}/exercises").json()["exercises"]
    assert workout["duration"] == duration
    assert sorted((e["name"], e["weight"]) for e in saved) == exercises
    summary = person.get("/api/workout/summary/{id}").json()
    assert (summary["sessions_this_week"], summary["minutes_this_week"]) == (1, minutes_this_week)


def test_exercises_that_the_app_asks_for_go_to_the_saved_workout(person):
    add_workout_session(person.id, 45, date=_days_ago(1))
    hint = re.search("Хочеш записати вправи.*«(.+)»", person.ask("gym for 1 hour")[0])[1]
    added, _, advice = person.ask(hint, "вчора тяга 60кг 4×8", "яку вагу на жим у тренуванні?")
    assert "Вправи додано до записаного тренування" in added and "Останній жим: 80 кг. Наступного разу спробуй 82.5 кг" in advice
    exercises = {}
    for workout in person.get("/api/workout/sessions/{id}").json()["sessions"]:
        logged = person.get(f"/api/workout/session/{workout['id']}/exercises").json()["exercises"]
        exercises[workout["duration"]] = sorted(e["name"] for e in logged)
    assert exercises == {60: ["жим", "присід"], 45: ["тяга"]}


def test_workout_without_a_duration_does_not_count_in_minutes(person):
    add_workout_session(person.id, 45, date=_days_ago(7))
    *_, answer = person.ask("потренувався", "потренувався 40 хв", "Мій прогрес у тренуваннях")
    assert "За останні 7 днів: 2 тренування, 40 хв загалом" in answer
    assert person.get("/api/workout/summary/{id}").json()["minutes_this_week"] == 40
    assert "Останній жим: 82.5 кг. Наступного разу спробуй 85 кг" in person.ask("потренувався, жим 82,5 кг 4×5", "яку вагу на жим у тренуванні?")[1]


@pytest.mark.parametrize("answers, minutes", [
    ("1. сила\n2. ні\n3. 3 дні\n6. 1,5 години", 90), ("1. сила\n2. ні\n6.60 хв", 60), ("6) 45", 45),
])
def test_duration_in_the_questionnaire(answers, minutes):
    assert _parse_duration(answers) == minutes


def test_week_counts_every_checkin(person):
    for mood in [10] * 8 + [2] * 2:
        add_checkin(person.id, 8, mood, 5)
    summary = person.get("/api/health-domain/summary/{id}").json()
    assert (summary["checkin_count"], summary["avg_mood_7d"]) == (10, 8.4)


def test_examples_of_the_english_interface_work(person):
    person.ask("Studied Python for 30 minutes", "Spent $15 on groceries at Walmart", "Slept 7 hours, mood 8/10")
    assert person.get("/api/learning/summary/{id}").json()["total_minutes"] == 30
    assert person.get("/api/finance/summary/{id}").json()["by_category"] == {"їжа": 15}
    assert person.get("/api/health-domain/summary/{id}").json()["avg_sleep_7d"] == 7


@pytest.mark.parametrize("text, values", [
    ("mood 8", (None, 8, None)),
    ("настрій 8/10", (None, 8, None)),
    ("спав 6, настрій 7", (6, 7, None)),
    ("7 hours of sleep, mood is 9", (7, 9, None)),
    ("energy 6/10, slept 7.5h", (7.5, None, 6)),
    ("mood was really good today 8/10", (None, 8, None)),
    ("настрій чудовий бо спав 8 годин", (8, None, None)),
    ("slept badly, worked 10 hours", (None, None, None)),
    ("спав 7 год 30 хв", (7.5, None, None)),
    ("спав з 23 до 7", (None, None, None)),
    # the minutes are not lost
    ("slept 6h30m", (6.5, None, None)), ("slept 7h15m, mood 8", (7.25, 8, None)), ("slept 6h30", (6.5, None, None)),
    ("slept 6:30", (6.5, None, None)), ("спав 6:30", (6.5, None, None)), ("slept 7 and a half hours", (7.5, None, None)),
    ("slept 7 hours and a half", (7.5, None, None)), ("спав 7 з половиною годин", (7.5, None, None)),
    ("slept 7 hours and 30 minutes", (7.5, None, None)), ("slept 8 and mood 7", (8, 7, None)),
    # not one length, or not a length at all
    ("slept 7-8 hours, mood 8", (None, 8, None)), ("slept 7 or 8 hours", (None, None, None)), ("спав 7 і 30 хв", (None, None, None)),
    ("sleep 23:30", (None, None, None)), ("slept 23:30-7:00", (None, None, None)),
])
def test_checkin_values(text, values):
    assert _parse_checkin(text) == values


def test_unclear_night_is_asked_about_and_not_saved(person):
    alone, with_mood = person.ask("спав 7-8 годин", "спав 7-8 годин, настрій 8")
    assert "спав 6 год 30 хв" in alone and "не записано" in alone
    assert "спав 6 год 30 хв" in with_mood and "настрій 8/10" in with_mood
    [checkin] = person.get("/api/user/export/{id}").json()["records"]["CheckIn"]
    assert (checkin.get("sleep_hours"), checkin["mood"]) == (None, 8)


def test_a_night_has_one_length_the_last_one(person):
    add_checkin(person.id, 5.4, 6, 5, date=_days_ago(0) + "T00:00:01+02:00")
    add_checkin(person.id, 8, 6, 5, date=_days_ago(1) + "T07:00:00+02:00")
    today, yesterday = person.ask("спав 7 годин, настрій 8", "вчора спав 6 год 30 хв")
    assert "сон 7 год замість 5 год 24 хв" in today and "сон 6 год 30 хв замість 8 год" in yesterday
    summary = person.get("/api/health-domain/summary/{id}").json()
    assert (summary["avg_sleep_7d"], summary["avg_mood_7d"]) == (6.75, 6.5)  # the mood of a day is the mean of its records
    report = person.post("/api/report/weekly/{id}").json()["report"]
    assert "Середній настрій: 6,5/10. Середній сон: 6 год 45 хв." in report


@pytest.mark.parametrize("message, note", [
    ("спав 7 годин, настрій 8, прокидався 3 рази, снився кіт", "прокидався 3 рази, снився кіт"),
    ("Slept 6h30m, mood is 8/10, energy 6. Woke up at 5, Anna called", "Woke up at 5, Anna called"),
    ("вчора спав 6:30 і настрій 8", ""),
    ("спав погано, 5 годин", "спав погано, 5 годин"),
    ("спав 7-8 годин, настрій 8", "спав 7-8 годин"),  # it was not saved, so it stays here
])
def test_note_keeps_every_word_that_is_not_in_the_record_yet(person, message, note):
    person.ask(message)
    [checkin] = person.get("/api/user/export/{id}").json()["records"]["CheckIn"]
    assert checkin["notes"] == note


def test_report_writes_numbers_like_the_pages(person):
    person.ask("витратив 2228 грн на продукти", "позаймався SQL 65 хвилин", "позаймався Python 40 хвилин")
    report = person.post("/api/report/weekly/{id}").json()["report"]
    assert "Витрати за тиждень: 2\u00a0228 UAH. Навчання: 1 год 45 хв за 2 заняття." in report
    for day in (1, 2, 3, 4):
        add_transaction(person.id, 100, "UAH", "їжа", "хліб", date=_days_ago(day))
    assert "Сьогодні витрачено 2\u00a0228 UAH" in asyncio.run(rules.rule_spending_anomaly(person.id))


def test_value_that_was_not_named_does_not_count(person):
    _, answer = person.ask("mood 8", "Slept 7 hours, mood 8/10")
    assert answer == "Записав: сон 7 год, настрій 8/10."  # only what was saved
    person.ask("настрій 8", "Slept 7 hours")
    saved = person.get("/api/user/export/{id}").json()["records"]["CheckIn"]
    assert [("sleep_hours" in c, "mood" in c, "energy" in c) for c in saved].count((False, True, False)) == 2
    summary = person.get("/api/health-domain/summary/{id}").json()
    assert (summary["avg_sleep_7d"], summary["avg_mood_7d"], summary["checkin_count"]) == (7, 8, 4)
    assert person.get("/api/ml/burnout/{id}").json()["factors"] == ["no_recent_learning"]


def test_mood_alone_does_not_invent_a_sleep_problem(person):
    question = person.ask("mood 8", "mood 9", "Яке моє самопочуття?")[2]
    assert "настрій: 8,5/10" in question and "сон: не вказано" in question
    assert person.get("/api/health-domain/summary/{id}").json()["avg_sleep_7d"] is None
    burnout = person.get("/api/ml/burnout/{id}").json()
    assert (burnout["level"], burnout["factors"]) == ("low", ["no_recent_learning"])
    assert "8,5/10" in person.ask("Покажи аналіз мого тижня")[0]
    report = person.post("/api/report/weekly/{id}").json()["report"]
    assert "8,5/10" in report and "сон" not in report.lower()
    assert person.get("/api/insights/{id}").status_code == 200


def test_food_calories_come_from_the_built_in_table(person, sent_out):
    assert "ккал" in person.ask("З'їв банан")[0]
    assert person.get("/api/health-domain/summary/{id}").json()["avg_calories_7d"] > 50
    assert sent_out == []
    person.ask("З'їв кіноа")
    saved = person.get("/api/user/export/{id}").json()["records"]["FoodEntry"]
    assert {f["name"]: f["method"] for f in saved} == {"банан": "builtin", "кіноа": "manual"}


@pytest.mark.parametrize("name, kcal", [
    ("банани", 89), ("apples", 52), ("boiled eggs", 155), ("chicken breast", 165), ("chicken soup", 35), ("суп гороховий", 35),
    ("каву без цукру", 2), ("coffee without sugar", 2), ("огірок", 16),
    ("гречку з куркою", 128.5), ("борщ зі сметаною", 123),  # the average of the two
    ("tuna salad", 112), ("a tuna salad", 112), ("салат із тунцем", 112), ("chicken salad", 122.5), ("caesar salad", 80),
    # a word inside another word is not that food, and the start of a name is not the food
    ("steak", None), ("eggplant", None), ("pineapple", None), ("grapefruit", None), ("час", None), ("apple pie", None),
    ("quinoa with chicken", None),
])
def test_food_is_found_by_whole_words(name, kcal):
    found = _lookup_builtin(name)
    assert (found and found["calories_per_100g"]) == kcal


@pytest.mark.parametrize("message, least, most", [
    ("ate buckwheat", 150, 260), ("З'їв гречку", 150, 260), ("ate rice", 150, 260), ("ate oatmeal", 150, 260), ("їв вівсянку", 150, 260),
    ("ate pasta", 220, 320), ("Ate buckwheat with chicken", 200, 320), ("ate a tuna salad", 200, 420), ("ate chicken salad", 200, 420),
    ("їла борщ", 100, 250), ("ate cheese", 80, 200), ("ate honey", 30, 100),
    # a number before the food counts the pieces
    ("ate an egg", 80, 100), ("ate 2 eggs", 160, 200), ("з'їв два яйця", 160, 200), ("з'їла 3 варені яйця", 240, 300), ("ate 5 cookies", 200, 350),
    ("ate 2 slices of bread", 130, 190), ("ate half a banana", 45, 65), ("ate 2 pizzas", 900, 1200), ("з'їв 2 шматки піци", 450, 600),
    ("ate 2 kg of potatoes", 100, 250), ("з'їв 2 яйця 100 г", 150, 160),
])
def test_portion_is_what_a_person_eats(person, message, least, most):
    person.ask(message)
    [meal] = person.get("/api/user/export/{id}").json()["records"]["FoodEntry"]
    assert least <= meal["calories"] <= most, meal


@pytest.mark.parametrize("message, name, sum_", [
    ("ate pizza for 300", "pizza", "300"), ("ate pizza for $10", "pizza", "$10"), ("з'їв піцу за 300 грн", "піцу", "300 грн"),
    ("ate pizza for lunch", "pizza", None), ("їв борщ за 5 хвилин", "борщ", None),
])
def test_a_price_is_not_a_part_of_the_food(person, message, name, sum_):
    answer = person.ask(message)[0]
    records = person.get("/api/user/export/{id}").json()["records"]
    assert [(meal["name"], meal["calories"] > 100) for meal in records.pop("FoodEntry")] == [(name, True)] and records == {}
    assert ("Витрату не записано" in answer) == bool(sum_) and (not sum_ or f"«витратив {sum_} на {name}»" in answer)


def test_unknown_calories_are_not_zero(person):
    assert "Калорії не знайдено" in person.ask("їв шаурму")[0]
    person.post("/api/health-domain/food/{id}", {"name": "шаурма"})
    assert [meal.get("calories") for meal in person.get("/api/user/export/{id}").json()["records"]["FoodEntry"]] == [None, None]
    assert person.get("/api/health-domain/summary/{id}").json()["avg_calories_7d"] is None
    person.post("/api/health-domain/food/{id}", {"name": "гречка"})  # the form looks the food up like the chat
    person.post("/api/health-domain/food/{id}", {"name": "кіноа", "calories": 116})
    assert person.get("/api/health-domain/summary/{id}").json()["avg_calories_7d"] == 300
    assert person.post("/api/health-domain/food/{id}", {"name": "", "calories": 116}).status_code == 422


def test_unknown_food_is_looked_up_on_the_internet(person, sent_out):
    person.ask("ate steak", "ate eggplant", "З'їв гречку з куркою")
    assert sent_out == ["steak", "eggplant"]


@pytest.mark.parametrize("message", [
    "Slept 5 hours, mood 3, I was late and my boss Anna shouted at me",
    "Mood 3, I hated the meeting with my doctor about the diagnosis",
    "My mood is bad and food at the clinic was awful, doctor Smith says depression",
])
def test_message_that_is_not_about_a_meal_stays_here(person, sent_out, message):
    person.ask(message)
    assert "FoodEntry" not in person.get("/api/user/export/{id}").json()["records"]
    summary = person.get("/api/health-domain/summary/{id}").json()
    assert (summary["avg_calories_7d"], summary["avg_mood_7d"]) == (None, 3 if "ood 3" in message else None)
    assert sent_out == []


@pytest.mark.parametrize("message, saved, sent", [
    ("I ate quinoa because my doctor Smith said so", "quinoa", ["quinoa"]),
    ("Ate quinoa and cried about Anna", "quinoa and cried about anna", ["quinoa"]),
    ("Food: vegan protein bar deluxe edition", "vegan protein bar deluxe edition", ["vegan protein bar"]),
    ("З'їв 200 г кіноа, настрій 3", "кіноа", ["кіноа"]),
    ("Поїла на обід кіноа вдома", "кіноа", ["кіноа"]),
])
def test_only_a_short_name_of_a_food_goes_out(person, sent_out, message, saved, sent):
    assert _parse_food_name(message.lower()) == saved
    assert f"Записав їжу: {saved}." in person.ask(message)[0]
    assert sent_out == sent


def test_checkin_with_a_question_is_saved(person):
    assert "настрій 8/10" in person.ask("Спав 7 годин, настрій 8. Що далі?")[0]


def test_checkin_and_meal_in_one_message_are_both_saved(person):
    answer = person.ask("Slept 7 hours, ate pizza, mood 8")[0]
    assert "настрій 8/10" in answer and "Записав: pizza" in answer
    summary = person.get("/api/health-domain/summary/{id}").json()
    assert (summary["avg_sleep_7d"], summary["avg_mood_7d"], summary["avg_calories_7d"] > 0) == (7, 8, True)


def test_no_word_mixes_latin_and_cyrillic_letters():
    """Such a keyword looks right and never matches: "sleрt" with a Cyrillic letter inside."""
    mixed = []
    for path in Path(__file__).parent.parent.rglob("*.py"):
        if path == Path(__file__):
            continue
        code = re.sub(r"\\[a-z]|\[[^\]\n]*\]", " ", path.read_text("utf-8"))  # without \n, \b and [А-Яa-z]
        mixed += [w for w in re.findall(r"[^\W\d_]+", code) if re.search("[a-zA-Z]", w) and re.search("[Ѐ-ӿ]", w)]
    assert mixed == []


@pytest.mark.parametrize("text, topic", [
    ("Позаймався Python 45 хвилин", "Python"),
    ("позаймався 30 хв по React", "React"),
    ("Вивчав нейронні мережі 2 години.", "нейронні мережі"),
    ("Прочитав 60 сторінок", ""),
    ("studied SQL 40 min", "SQL"),
    ("studied SQL for 1.5 hours", "SQL"),
    ("позаймався Python 1.5 години", "Python"),
    ("studied Go for 1 hour and 30 minutes", "Go"),
    ("studied SQL 2 hours ago", "SQL"),
    ("Studied Python for 30 minutes", "Python"),
])
def test_topic(text, topic):
    assert _extract_topic(text) == topic


@pytest.mark.parametrize("text, name", [
    ("Артем", "Артем"), ("Привіт, мене звати Артем!", "Артем"), ("я Оля", "Оля"),
    ("Hi, I'm Kate", "Kate"), ("Привіт!", ""), ("Марія", "Марія"),
])
def test_name(text, name):
    assert _extract_name(text) == name


@pytest.mark.parametrize("text, parsed", [
    ("витратив 200 грн", (200, "UAH")), ("заплатив $20", (20, "USD")), ("12,5 євро", (12.5, "EUR")), ("витратив", None),
    ("витратив 1 200 грн на продукти", (1200, "UAH")), ("spent $1,200 on a laptop", (1200, "USD")),
    ("заплатив 1\u00a0500,50 грн за оренду", (1500.5, "UAH")), ("spent 1,500 on rent", (1500, "UAH")),
    ("spent $1,234.56 on a laptop", (1234.56, "USD")), ("12 500 000 грн", (12500000, "UAH")),
    ("рахунок 2024 200 грн", (200, "UAH")), ("витратив 12,50 на каву", (12.5, "UAH")),
])
def test_amount(text, parsed):
    assert _parse_amount_currency(text) == parsed


# ── Messages that Knome sends first ──────────────────────────────────────────

def _days_ago(days):
    return (date.today() - timedelta(days=days)).isoformat()


def _study(person, last):
    add_learning_session(person.id, 30, "SQL", date=_days_ago(last))


def _moods(person, *moods):
    for day, mood in enumerate(moods):
        add_checkin(person.id, 8, mood, 8, date=_days_ago(day))


def _tired(person, mood):
    for day in range(3):
        add_checkin(person.id, 4, mood, 2, date=_days_ago(day))


def _spend(person, today):
    for day in range(1, 8):
        add_transaction(person.id, 100, "UAH", "їжа", "обід", date=_days_ago(day))
    add_transaction(person.id, today, "UAH", "їжа", "обід", date=_days_ago(0))


@pytest.mark.parametrize("prepare, value, reminders", [
    (_study, [3], ["learning_gap"]),
    (_study, [2], []),
    (_moods, [4, 4, 4, 4], ["low_mood_streak"]),
    (_moods, [4, None, 4, 4, 4], ["low_mood_streak"]),
    (_moods, [4, 4, 4], []),
    (_moods, [4, 5, 4, 4, 4], []),
    (_spend, [200], ["spending_anomaly"]),
    (_spend, [150], []),
    (_tired, [2], ["burnout_risk"]),
    (_tired, [9], []),
])
def test_reminder_comes_when_it_should(person, prepare, value, reminders):
    prepare(person, *value)
    assert [kind for kind, _text in asyncio.run(rules.evaluate_all(person.id))] == reminders


def test_morning_message_comes_until_the_checkin_of_today(person):
    add_checkin(person.id, 8, 8, 8, date=_days_ago(1))
    assert "Доброго ранку, Олена" in asyncio.run(rules.rule_morning_checkin(person.id))
    add_checkin(person.id, 8, 8, 8)
    assert asyncio.run(rules.rule_morning_checkin(person.id)) is None


def test_weekly_message_comes_to_everyone(person):
    assert "Тиждень завершено" in asyncio.run(rules.rule_weekly_report(person.id))


def test_schedule_of_the_messages(server):
    friday = datetime(2026, 1, 2, 23, 50, tzinfo=engine._scheduler.timezone)
    first = {job.id: f"{job.trigger.get_next_fire_time(None, friday):%a %H:%M %Z}" for job in engine._scheduler.get_jobs()}
    assert first == {"morning_checkin": "Sat 09:00 EET", "weekly_report": "Sun 10:00 EET", "pattern_scan": "Sat 00:00 EET"}


@pytest.fixture
def clean_queue(monkeypatch):
    monkeypatch.setattr(store, "_sent", {})


def test_message_for_an_absent_user_waits_for_the_next_visit(person, clean_queue):
    assert store.enqueue(person.id, "Як справи?", "low_mood_streak")
    with person.client.websocket_connect(f"/ws/chat/{person.id}") as ws:
        ws.send_json({"auth": person.token})
        assert ws.receive_json() == {"ready": True}
        assert ws.receive_json() == {"text": "Як справи?", "trigger_type": "low_mood_streak"}
    assert store.pop_pending(person.id) == []


def test_no_more_than_two_messages_a_day_and_no_repeats(person, clean_queue):
    sent = [store.enqueue(person.id, "text", kind) for kind in ("a", "a", "b", "c")]
    assert sent == [True, False, True, False]
    store.pop_pending(person.id)


def test_closing_one_tab_keeps_the_other(person):
    first, second = object(), object()
    engine.register_connection(person.id, first)
    engine.register_connection(person.id, second)
    engine.unregister_connection(person.id, first)
    assert engine._active_connections[person.id] is second
    engine.unregister_connection(person.id, second)
    assert person.id not in engine._active_connections


# ── Language model, on a stub of the Ollama HTTP API ─────────────────────────

class OllamaStub(BaseHTTPRequestHandler):
    prompts: list = []
    reply = "Відповідь моделі"

    def log_message(self, *args):
        pass

    def _send(self, body):
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._send({"models": [{"name": "stub:latest"}]})

    def do_POST(self):
        self.prompts.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self._send({"model": "stub", "message": {"role": "assistant", "content": self.reply}, "done": True})


@pytest.fixture
def ollama(monkeypatch):
    stub = HTTPServer(("127.0.0.1", 0), OllamaStub)
    threading.Thread(target=stub.serve_forever, daemon=True).start()
    monkeypatch.setattr(OllamaStub, "prompts", [])
    monkeypatch.setattr(llm, "BASE_URL", f"http://127.0.0.1:{stub.server_port}")
    monkeypatch.setattr(llm, "MODEL", "stub")
    monkeypatch.setattr(llm, "_client", None)
    monkeypatch.setattr(llm, "_checked", (-math.inf, False))
    yield stub
    stub.shutdown()
    stub.server_close()


def test_model_answers_when_it_is_there(person, ollama):
    assert person.get("/api/health").json()["model"] == "stub"
    assert "Відповідь моделі" in person.ask("Позаймався Python 45 хвилин")[0]
    assert "45 minutes" in json.dumps(OllamaStub.prompts[0]["messages"])


def test_model_chooses_a_category_only_when_no_word_is_known(person, ollama, monkeypatch):
    monkeypatch.setattr(OllamaStub, "reply", "транспорт")
    known, unknown = person.ask("spent 250 on groceries", "spent 250 on a zorb")
    assert known.startswith("Записав: 250 UAH, їжа.") and unknown.startswith("Записав: 250 UAH, транспорт.")


def test_model_does_not_touch_the_fixed_confirmations(person, ollama):
    fixed = person.ask("задача: здати звіт", "виконав задачу здати звіт", "потренувався 40 хв", "купити молоко", "вдячний за сонце", "новий контакт Марія")
    assert OllamaStub.prompts == [] and not any("Відповідь моделі" in answer for answer in fixed)
    written = person.ask("вчив SQL 30 хв", "витратив 60 грн на каву", "спав 7 годин", "Привіт")
    assert all("Відповідь моделі" in answer for answer in written)


def test_journal_entry_does_not_invent_mood_and_energy(person):
    person.ask("Сьогодні чудовий день", "нотатка: здав звіт")
    person.post("/api/reflection/journal/{id}", {"text": "Запис"})
    entries = person.get("/api/reflection/journal/{id}").json()["entries"]
    assert [(e["mood"], e["energy"]) for e in entries] == [(None, None)] * 3


@pytest.mark.parametrize("message, shown", [
    ("Позаймався Python 45 хвилин", "45 хв навчання. Тема: Python."),
    ("Прочитав 60 сторінок", "Тема: не вказано."),
    ("вдячний за 1. сонце 2. каву", "Подяку записано: сонце, каву."),
    ("додай ціль: вивчити SQL", "«Вивчити SQL»"),
    ("ціль навчання: SQL", "«SQL»"),
])
def test_answer_shows_what_was_saved_with_a_model_too(person, ollama, message, shown):
    assert shown in person.ask(message)[0]


@pytest.mark.parametrize("message, page, name", [
    ("нова навичка Docker", "CareerSkill", "Docker"),
    ("навичка: REST API", "CareerSkill", "REST API"),
    ("навичка — .NET.", "CareerSkill", ".NET"),
    ("освоїв новий скіл Docker", "CareerSkill", "Docker"),
    ("нова навичка", "CareerSkill", None),
    ("Скільки коштує кава?", "CareerSkill", None),
    ("Чи варто додати навичку Excel у резюме?", "CareerSkill", None),
    ("новий контакт Марія", "Contact", "Марія"),
    ("новий контакт: Марія", "Contact", "Марія"),
    ("познайомилась із Марком", "Contact", "Марком"),
])
def test_name_is_saved_without_the_words_around_it(person, message, page, name):
    person.ask(message)
    records = person.get("/api/user/export/{id}").json()["records"]
    assert [r["name"] for r in records.get(page, [])] == ([name] if name else [])


@pytest.mark.parametrize("message, company, position", [
    ("подав заявку до Приклад Софт", "Приклад Софт", "Невідома позиція"),
    ("Подала заявку до приклад софт на посаду аналітика великих даних.", "приклад софт", "аналітика великих даних"),
    ("надіслав резюме до компанії «Приклад-Софт» вчора і чекаю", "Приклад-Софт", "Невідома позиція"),
    ("подав заявку на вакансію аналітика в компанії Приклад Софт, зарплата 3000 usd", "Приклад Софт", "аналітика"),
    ("applied for Data Analyst at Example Soft. Waiting", "Example Soft", "Data Analyst"),
])
def test_job_application_keeps_the_whole_name(person, message, company, position):
    assert f"{position} @ {company}" in person.ask(message)[0]
    [saved] = person.get("/api/user/export/{id}").json()["records"]["JobApplication"]
    assert (saved["company"], saved["position"]) == (company, position)


def test_missing_model_is_not_asked(person, ollama, monkeypatch):
    monkeypatch.setattr(llm, "MODEL", "not-pulled")
    assert person.get("/api/health").json()["model"] is None
    assert "Записав: 45 хв" in person.ask("Позаймався Python 45 хвилин")[0]
    assert OllamaStub.prompts == []


@pytest.mark.parametrize("message, amount, currency, description", [
    ("spent 250 on groceries", 250, "UAH", "groceries"),
    ("Витратив 100,50 на обід", 100.5, "UAH", "обід"),
    ("Заплатив $20 за Spotify", 20, "USD", "Spotify"),
    ("Купив 2 кави за 100 грн", 100, "UAH", "2 кави"),
    ("spent $1,200 on a laptop", 1200, "USD", "a laptop"),
    ("витратив 300 на книгу", 300, "UAH", "книгу"),
    ("витратив 300 на курс", 300, "UAH", "курс"),
    ("bought a phone for $500, it was worth it", 500, "USD", "a phone, it was worth it"),
    ("bought bread for 42", 42, "UAH", "bread"),
    ("купив хліб за 42", 42, "UAH", "хліб"),
    ("Купила 2 хліби за 42 вчора", 42, "UAH", "2 хліби"),
    ("заплатив за каву 42", 42, "UAH", "каву"),
    ("потратив 120 на каву", 120, "UAH", "каву"),
    ("витратів 90 на обід", 90, "UAH", "обід"),
    ("spent 250 on milk, bread and eggs", 250, "UAH", "milk, bread and eggs"),
    ("spent 300 on a course to learn SQL", 300, "UAH", "a course to learn SQL"),
])
def test_expense_is_understood(person, message, amount, currency, description):
    written = f"{amount:,.2f}".removesuffix(".00").replace(",", "\u00a0").replace(".", ",")  # like on the cards: 1 200 and 100,50
    assert f": {written} {currency}, " in person.ask(message)[0]
    saved = person.get("/api/finance/summary/{id}").json()["recent_transactions"][0]
    assert (saved["amount"], saved["currency"], saved["description"]) == (amount, currency, description)


@pytest.mark.parametrize("message, said", [
    ("spnet 120 on cofee", "Try it like this"), ("asdf", "Try it like this"),
    ("вытратил 120 на каву", "Спробуй так"), ("витратли 90 на обід", "витратив 90 на обід"),
])
def test_answer_says_that_it_did_not_understand(person, message, said):
    english = message.isascii()
    answer = person.ask(message, lang="en" if english else "ua")[0]
    assert answer.startswith("I did not understand the message. Nothing was saved." if english else "Не зрозумів повідомлення. Нічого не записано.")
    assert said in answer


def test_question_about_money_in_english_and_time_that_is_not_money(person):
    _, total, hours = person.ask("spent 250 on groceries", "How much did I spend?", "spent 2 hours on reading")
    assert "250 UAH" in total
    assert "120 хв навчання" in hours and "UAH" not in hours
    assert len(person.get("/api/finance/summary/{id}").json()["recent_transactions"]) == 1


def test_answer_does_not_wait_for_a_model_that_is_away(person):
    start = time.monotonic()
    assert "Записав: сон 7 год" in person.ask("Спав 7 годин, настрій 8")[0]
    assert time.monotonic() - start < 2
