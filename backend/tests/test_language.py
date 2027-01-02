"""English answers. Every example that an English answer suggests must work when a person repeats it."""
import re

import pytest

from graph import queries as q
from conftest import Person, read_answer

CYRILLIC = re.compile("[а-яіїєґ]", re.I)


@pytest.fixture
def person(server):
    return Person(server, "Olena")


# What to write, what the answer says, what appears in the database
EXAMPLES = [
    ("Spent 200 UAH on coffee", "Saved: 200 UAH, food", q.get_recent_transactions, "coffee"),
    ("spent 250 UAH on groceries", "Saved: 250 UAH, food", q.get_recent_transactions, "groceries"),
    ("Paid $20 for Spotify", "Saved: 20 USD, fun", q.get_recent_transactions, "Spotify"),
    ("Bought a book for 300 UAH", "Saved: 300 UAH, learning", q.get_recent_transactions, "book"),
    ("How much did I spend?", "No spending is saved this month yet", None, ""),
    ("Slept 7 hours, mood 8, energy 7", "Saved: sleep 7 h, mood 8/10, energy 7/10.", q.get_recent_checkins, 7.0),
    ("Ate buckwheat with chicken", "Saved", q.get_recent_food_entries, "buckwheat"),
    ("How is my health?", "There are no notes about sleep and mood this week yet", None, ""),
    ("Studied Python for 45 minutes", "45 min of study. Topic: Python", q.get_learning_sessions, 45),
    ("studied 30 min on SQL", "30 min of study. Topic: SQL", q.get_learning_sessions, 30),
    ("Want to learn React", "Goal added: «React»", q.get_learning_goals, "React"),
    ("Show my learning progress", "The last 7 days", None, ""),
    ("task: call the bank", "Task added: «call the bank»", q.get_tasks, "call the bank"),
    ("list tasks", "There are no active tasks", None, ""),
    ("journal: a calm day", "Saved to the journal", q.get_journal_entries, "calm day"),
    ("gratitude: sun, coffee, a friend", "Gratitude saved", q.get_gratitude_entries, "sun"),
    ("add contact Maria", "Maria is added to the contacts", q.get_contacts, "Maria"),
    ("talked to Maria", "First write: «add contact Maria»", None, ""),
    ("skill: Docker", "The skill «Docker» is added", q.get_career_skills, "Docker"),
    ("applied for analyst at Example Soft", "The job application is saved", q.get_job_applications, "Example Soft"),
    ("life goal: run a half marathon", "is added", q.get_life_goals, "half marathon"),
    ("trip to the Carpathians", "Added to the bucket list", q.get_bucket_items, "Carpathians"),
    ("buy milk", "Added to the shopping list: «milk»", q.get_shopping_items, "milk"),
    ("cleaning the kitchen", "is added to the home tasks", q.get_home_tasks, "kitchen"),
    ("did a workout, 40 min", "The workout is saved. 40 min", q.get_recent_workout_sessions, 40),
    ("bench 80kg 4×5, squat 100kg 3×8", "bench: 4×5, 80.0 kg", q.get_recent_workout_sessions, "bench"),
    ("completed workout 60 min: bench 80kg 4×5, squat 100kg 3×8", "squat: 3×8, 100.0 kg", q.get_recent_workout_sessions, 60),
    ("create a workout plan", "Answer point by point", None, ""),
    ("hello", "slept 7 hours, mood 8", None, ""),
    ("what can you do?", "spent 200 UAH on coffee", None, ""),
]


@pytest.mark.parametrize("message, expected, read, saved", EXAMPLES, ids=[example[0] for example in EXAMPLES])
def test_english_example_works(person, message, expected, read, saved):
    [answer] = person.ask(message, lang="en")
    assert expected in answer
    assert not CYRILLIC.search(answer), answer
    if read:
        records = read(person.id)
        values = [value for record in records for value in record.values()]
        assert saved in values or any(isinstance(v, str) and str(saved) in v for v in values), records


def test_english_answers_to_the_questionnaire_give_an_english_plan(person):
    answers = "1. weight loss\n2. football\n3. 3, Mon/Wed/Fri\n4. barbell\n5. beginner\n6. 45 min"
    [plan] = person.ask(answers, lang="en")
    assert "3 days a week" in plan and "Mon / Wed / Fri" in plan and "Barbell squat: 3×10-12" in plan and "Football" in plan
    assert not CYRILLIC.search(plan), plan
    program = person.get("/api/workout/programs/{id}").json()["active"]
    assert (program["goal"], program["level"], program["days_per_week"], program["duration_min"]) == ("схуднення", "початківець", 3, 45)
    [today] = person.ask("going to the gym", lang="en")
    assert "day 1 of 3" in today and "Barbell squat" in today and not CYRILLIC.search(today.replace(program["name"], ""))


def test_a_talk_is_saved_when_the_contact_is_there(person):
    assert "in touch with Maria" in person.ask("add contact Maria", "talked to Maria", lang="en")[1]
    [contact] = q.get_contacts(person.id)
    assert contact["last_talk"] == q.days_ago(0)
    assert len(q.get_interactions(person.id, contact["id"])) == 1


def test_language_changes_between_two_messages(person):
    with person.client.websocket_connect(f"/ws/chat/{person.id}") as ws:
        ws.send_json({"auth": person.token, "lang": "en"})
        ws.receive_json()
        for lang, expected in (("en", "Saved: 100 UAH, food"), ("ua", "Записав: 100 UAH"), (None, "Записав: 100 UAH")):
            ws.send_json({"text": "spent 100 UAH on coffee", **({"lang": lang} if lang else {})})
            assert expected in read_answer(ws)[0]
    assert q.get_user(person.id)["language"] == "ua"  # the reminders use it


def test_pages_answer_in_the_language_of_the_request(server):
    demo = server.post("/api/auth/demo", headers={"Accept-Language": "en"}).json()
    headers = {"Authorization": f"Bearer {demo['token']}", "Accept-Language": "en"}
    for path in ("insights", "ml/burnout"):
        assert not CYRILLIC.search(server.get(f"/api/{path}/{demo['user_id']}", headers=headers).text)
    assert not CYRILLIC.search(server.post(f"/api/report/weekly/{demo['user_id']}", headers=headers).text)
    assert server.get(f"/api/insights/{demo['user_id']}", headers={"Accept-Language": "en"}).json() == {"detail": "Sign in first"}
    assert CYRILLIC.search(server.get(f"/api/insights/{demo['user_id']}", headers={**headers, "Accept-Language": "ua"}).text)
