"""The rules behind the chat: what each phrase does when there is no language model."""
import asyncio
import json
import math
import re
import threading
import time
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from agents.financial import _parse_amount_currency
from agents.health import _parse_checkin, _parse_food_name
from agents.learning import _extract_topic
from agents.onboarding import _extract_name
from graph.queries import add_checkin, add_learning_session, add_transaction
from llm import client as llm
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
    assert "4050 UAH" in total  # 20 USD are not added to hryvnias
    summary = person.get("/api/finance/summary/{id}").json()
    assert summary["by_category"] == {"комунальні": 3200, "їжа": 850}
    assert summary["total_spent"] == 4050 and len(summary["recent_transactions"]) == 3


def test_checkin_is_saved_for_today(person):
    answer, greeting = person.ask("Спав 7 годин, настрій 8, енергія 6", "Привіт")
    assert "Настрій: 8/10" in answer and "не вказано" not in answer
    assert "Ще немає чекіну" not in greeting
    summary = person.get("/api/health-domain/summary/{id}").json()
    assert (summary["avg_sleep_7d"], summary["avg_mood_7d"], summary["checkin_count"]) == (7, 8, 1)


def test_study_session_plans_a_review(person):
    person.ask("Позаймався Python 45 хвилин")
    summary = person.get("/api/learning/summary/{id}").json()
    assert (summary["total_minutes"], summary["recent_sessions"][0]["topic"]) == (45, "Python")
    assert person.get("/api/learning/due/{id}").json()["all"][0]["topic_name"] == "python"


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
    ("спав з 23 до 7", (None, None, None)),
])
def test_checkin_values(text, values):
    assert _parse_checkin(text) == values


def test_value_that_was_not_named_does_not_count(person):
    _, answer = person.ask("mood 8", "Slept 7 hours, mood 8/10")
    assert "Енергія: не вказано" in answer
    person.ask("настрій 8", "Slept 7 hours")
    saved = person.get("/api/user/export/{id}").json()["records"]["CheckIn"]
    assert [("sleep_hours" in c, "mood" in c, "energy" in c) for c in saved].count((False, True, False)) == 2
    summary = person.get("/api/health-domain/summary/{id}").json()
    assert (summary["avg_sleep_7d"], summary["avg_mood_7d"], summary["checkin_count"]) == (7, 8, 4)
    assert person.get("/api/ml/burnout/{id}").json()["factors"] == ["no_recent_learning"]


def test_mood_alone_does_not_invent_a_sleep_problem(person):
    question = person.ask("mood 8", "mood 9", "Яке моє самопочуття?")[2]
    assert "настрій: 8.5/10" in question and "сон: не вказано" in question
    assert person.get("/api/health-domain/summary/{id}").json()["avg_sleep_7d"] is None
    burnout = person.get("/api/ml/burnout/{id}").json()
    assert (burnout["level"], burnout["factors"]) == ("low", ["no_recent_learning"])
    assert "8.5/10" in person.ask("Покажи аналіз мого тижня")[0]
    report = person.post("/api/report/weekly/{id}").json()["report"]
    assert "8.5/10" in report and "сон" not in report.lower()
    assert person.get("/api/insights/{id}").status_code == 200


def test_food_calories_come_from_the_built_in_table(person, sent_out):
    assert "ккал" in person.ask("З'їв банан")[0]
    assert person.get("/api/health-domain/summary/{id}").json()["avg_calories_7d"] > 50
    assert sent_out == []


@pytest.mark.parametrize("message", [
    "Slept 5 hours, mood 3, I was late and my boss Anna shouted at me",
    "Mood 3, I hated the meeting with my doctor about the diagnosis",
    "My mood is bad and food at the clinic was awful, doctor Smith says depression",
])
def test_message_that_is_not_about_a_meal_stays_here(person, sent_out, message):
    assert "Записав" not in person.ask(message)[0]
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
    assert "Настрій: 8/10" in person.ask("Спав 7 годин, настрій 8. Що далі?")[0]


def test_checkin_and_meal_in_one_message_are_both_saved(person):
    answer = person.ask("Slept 7 hours, ate pizza, mood 8")[0]
    assert "Настрій: 8/10" in answer and "Записав: pizza" in answer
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
])
def test_reminder_comes_when_it_should(person, prepare, value, reminders):
    prepare(person, *value)
    assert [kind for kind, _text in asyncio.run(rules.evaluate_all(person.id))] == reminders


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
        self._send({"model": "stub", "message": {"role": "assistant", "content": "Відповідь моделі"}, "done": True})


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
    ("spent 300 on a course to learn SQL", 300, "UAH", "a course to learn SQL"),
])
def test_expense_is_understood(person, message, amount, currency, description):
    assert f"{float(amount)} {currency}" in person.ask(message)[0]
    saved = person.get("/api/finance/summary/{id}").json()["recent_transactions"][0]
    assert (saved["amount"], saved["currency"], saved["description"]) == (amount, currency, description)


def test_question_about_money_in_english_and_time_that_is_not_money(person):
    _, total, hours = person.ask("spent 250 on groceries", "How much did I spend?", "spent 2 hours on reading")
    assert "250 UAH" in total
    assert "Записав" not in hours


def test_answer_does_not_wait_for_a_model_that_is_away(person):
    start = time.monotonic()
    assert "Енергія: не вказано" in person.ask("Спав 7 годин, настрій 8")[0]
    assert time.monotonic() - start < 2
