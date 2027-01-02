"""What the pages count from: a message adds the record it is about and nothing else, and any record can be deleted."""
from datetime import date

import pytest

from graph import queries as q

TODAY = date.today().isoformat()


def _records(person):
    answer = person.get("/api/records/{id}")
    assert answer.status_code == 200, answer.text
    return answer.json()


def _delete(person, record_id):
    return person.client.delete(f"/api/record/{record_id}", headers=person.headers).status_code


def test_a_message_adds_its_record(person):
    assert _records(person) == {"currency": "UAH", "records": {}, "tasks": [], "due": []}

    person.ask("витратив 250 на продукти")
    first = _records(person)["records"]
    expense = first["Transaction"][0]
    assert list(first) == ["Transaction"] and len(first["Transaction"]) == 1
    assert (expense["amount"], expense["currency"], expense["category"], expense["date"][:10]) == (250, "UAH", "їжа", TODAY)

    person.ask("спав 7 годин, настрій 8", "позаймався SQL 40 хвилин", "задача: подзвонити в банк", "потренувався 30 хв")
    after = _records(person)
    records = after["records"]
    assert {name: len(records[name]) for name in ("Transaction", "CheckIn", "LearningSession", "WorkoutSession", "Task")} == {
        "Transaction": 1, "CheckIn": 1, "LearningSession": 1, "WorkoutSession": 1, "Task": 1,
    }
    night, study = records["CheckIn"][0], records["LearningSession"][0]
    assert (night["sleep_hours"], night["mood"], study["duration"], records["WorkoutSession"][0]["duration"]) == (7, 8, 40, 30)
    assert [task["title"] for task in after["tasks"]] == ["подзвонити в банк"]
    assert records["Transaction"] == first["Transaction"]


@pytest.mark.parametrize("message", ["скільки я витратив?", "не витратив 250 на продукти", "привіт"])
def test_a_question_adds_nothing(person, message):
    before = _records(person)
    person.ask(message)
    assert _records(person) == before


def test_only_two_months_are_sent(person):
    for days in (70, 40, 0):
        q.add_transaction(person.id, days + 1, "UAH", "інше", "", date=q.days_ago(days) + "T12:00:00+02:00")
    assert sorted(row["amount"] for row in _records(person)["records"]["Transaction"]) == [1, 41]


def test_a_task_remembers_when_it_was_done(person):
    task = q.add_task(person.id, "подзвонити в банк")
    for status, done_on in (("done", TODAY), ("active", ""), ("done", TODAY), ("cancelled", "")):
        assert person.client.patch(f"/api/productivity/task/{task}/status", json={"status": status}, headers=person.headers).status_code == 200
        assert _records(person)["records"]["Task"][0].get("done_at", "")[:10] == done_on


def test_a_record_is_corrected_by_its_owner(person, stranger):
    person.ask("витратив 250 на щось дивне, спав 7 годин, настрій 8")
    person.ask("з'їв щось дивне")
    def change(who, record, **fields):
        return who.client.patch(f"/api/record/{record['id']}", json=fields, headers=who.headers).status_code

    records = _records(person)["records"]
    [expense], [night], [food] = (records[kind] for kind in ("Transaction", "CheckIn", "FoodEntry"))
    assert "calories" not in food
    assert change(stranger, expense, amount=1) == 404
    assert change(person, expense, category="одяг", amount=260.5) == 200
    assert change(person, night, sleep_hours=6.5, mood=None, notes="") == 200  # a value can be taken back
    assert change(person, food, name="борщ 300 г", calories=None) == 200  # the calories come from the table
    wrong = (
        (expense, {"sleep_hours": 7}), (expense, {"amount": 0}), (expense, {"amount": None}), (expense, {}),
        (night, {"amount": 5}), (night, {"mood": 11}), (food, {"name": None}),
    )
    assert [change(person, record, **fields) for record, fields in wrong] == [422] * len(wrong)
    after = _records(person)["records"]
    assert after["Transaction"] == [{**expense, "category": "одяг", "amount": 260.5}]
    assert after["CheckIn"] == [{key: value for key, value in night.items() if key != "mood"} | {"sleep_hours": 6.5, "notes": ""}]
    assert (after["FoodEntry"][0]["name"], after["FoodEntry"][0]["calories"] > 50) == ("борщ 300 г", True)


def test_a_workout_without_a_duration_stays_without_it(person):
    q.add_workout_session(person.id, notes="пробіг 5 км")
    q.add_learning_session(person.id, 40, "SQL")
    records = _records(person)["records"]
    [run], [study] = records["WorkoutSession"], records["LearningSession"]
    answers = [
        person.client.patch(f"/api/record/{record['id']}", json={"duration": None, **more}, headers=person.headers).status_code
        for record, more in ((run, {"notes": "парк"}), (study, {}))
    ]
    assert answers == [200, 422]  # the minutes of learning are always known
    after = _records(person)["records"]
    assert after["WorkoutSession"] == [{**run, "notes": "парк"}] and "duration" not in run
    assert after["LearningSession"] == [study]


def test_the_form_saves_only_what_was_named(person):
    assert person.post("/api/health-domain/checkin/{id}", {"sleep_hours": 7.5}).status_code == 200
    [night] = _records(person)["records"]["CheckIn"]
    assert night["sleep_hours"] == 7.5 and "mood" not in night and "energy" not in night
    assert person.post("/api/health-domain/checkin/{id}", {"notes": "  "}).status_code == 422


def test_a_record_is_deleted_by_its_owner(person, stranger):
    workout = q.add_workout_session(person.id, duration=30)
    q.add_exercise_log(workout, "Присідання", 4, "8", "60")
    expense = q.add_transaction(person.id, 250, "UAH", "їжа", "")
    kept = q.add_transaction(person.id, 90, "UAH", "їжа", "")

    assert _delete(stranger, expense) == 404
    assert len(_records(person)["records"]["Transaction"]) == 2
    assert [_delete(person, record) for record in (expense, workout)] == [200, 200]
    assert {name: [row["id"] for row in rows] for name, rows in q.export_user(person.id).items()} == {"Transaction": [kept]}
    assert _delete(person, expense) == 404
