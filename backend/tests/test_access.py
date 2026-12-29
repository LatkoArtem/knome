"""Nobody reads or changes the data of another user."""
import pytest
from fastapi.testclient import TestClient

from auth import db as auth_db
from conftest import Person, read_answer
from graph.schema import get_connection
from main import app

PUBLIC = {
    "/api/health", "/api/auth/register", "/api/auth/login", "/api/auth/guest", "/api/auth/demo", "/api/auth/refresh", "/api/auth/logout",
}


def _call(method, path, user_id, headers=None):
    """Status of a call where every {user_id} is `user_id` and every other id is unknown."""
    parts = [user_id if p == "{user_id}" else "some-id" if p.startswith("{") else p for p in path.split("/")]
    return TestClient(app).request(method, "/".join(parts), json={}, headers=headers).status_code


def test_every_private_route_checks_the_caller(person, stranger):
    """The list comes from the running app, so a new route without the check fails here."""
    routes = [
        (method.upper(), path)
        for path, methods in app.openapi()["paths"].items() if path not in PUBLIC
        for method in methods
    ]
    assert len(routes) > 70
    without_token = {r: _call(*r, person.id) for r in routes}
    assert {r: s for r, s in without_token.items() if s != 401} == {}

    personal = [r for r in routes if "_id}" in r[1]]
    as_somebody_else = {r: _call(*r, stranger.id, person.headers) for r in personal}
    expected = {r: 403 if "{user_id}" in r[1] else 404 for r in personal}
    assert as_somebody_else == expected


def test_record_of_another_user_cannot_be_changed(person, stranger):
    task = person.post("/api/productivity/task/{id}", {"title": "Звіт"}).json()["task_id"]
    url = f"/api/productivity/task/{task}/status"
    assert stranger.client.patch(url, json={"status": "done"}, headers=stranger.headers).status_code == 404
    assert person.client.patch(url, json={"status": "done"}, headers=person.headers).status_code == 200


@pytest.mark.parametrize("first_message", [
    '{"text": "Привіт"}', "not json", "[]", '{"auth": null}', '{"auth": "garbage"}',
])
def test_chat_needs_a_token(person, first_message):
    with person.client.websocket_connect(f"/ws/chat/{person.id}") as ws:
        ws.send_text(first_message)
        assert ws.receive()["code"] == 4401


def test_chat_of_another_user_is_closed(person, stranger):
    with person.client.websocket_connect(f"/ws/chat/{stranger.id}") as ws:
        ws.send_json({"auth": person.token})
        assert ws.receive()["code"] == 4401


def test_chat_closes_when_the_token_expires(person, monkeypatch):
    monkeypatch.setattr("api.chat.decode_token", lambda _token: {"sub": person.id, "exp": 0})
    with person.client.websocket_connect(f"/ws/chat/{person.id}") as ws:
        ws.send_json({"auth": person.token})
        assert ws.receive_json() == {"ready": True}
        assert ws.receive()["code"] == 4401


def test_broken_message_does_not_end_the_chat(person):
    with person.client.websocket_connect(f"/ws/chat/{person.id}") as ws:
        ws.send_json({"auth": person.token})
        ws.receive_json()
        for bad in ("not json", "[]", '{"text": 5}', '{"text": "  "}'):
            ws.send_text(bad)
        ws.send_json({"text": "Привіт"})
        assert read_answer(ws)[0]


def test_guest_gets_a_profile_and_only_their_own(server, person):
    client = person.client
    guest = client.post("/api/auth/guest").json()
    headers = {"Authorization": f"Bearer {guest['token']}"}
    assert client.get(f"/api/user/export/{person.id}", headers=headers).status_code == 403
    assert client.get(f"/api/learning/summary/{guest['user_id']}", headers=headers).status_code == 404

    with client.websocket_connect(f"/ws/chat/{guest['user_id']}") as ws:
        ws.send_json({"auth": guest["token"]})
        assert ws.receive_json() == {"ready": True}
        assert "Як тебе звати" in read_answer(ws)[0]
        for text in ("Привіт, мене звати Ірина", "навчання і гроші", "Python", "відкласти на відпустку"):
            ws.send_json({"text": text})
            answer, done = read_answer(ws)
    assert "Все готово, Ірина" in answer
    assert done == {"done": True, "onboarding_complete": True, "user_id": guest["user_id"], "name": "Ірина"}

    records = client.get(f"/api/user/export/{guest['user_id']}", headers=headers).json()["records"]
    assert {g["description"] for g in records["Goal"]} == {"Python", "відкласти на відпустку"}


def _stored():
    """How many records both databases hold."""
    tables = ("auth_users", "user_integrations", "refresh_tokens")
    return (
        get_connection().execute("MATCH (n) RETURN count(n)").get_next()[0],
        [auth_db._get_conn().execute(f"SELECT count(*) FROM {table}").fetchone()[0] for table in tables],
    )


def _fill(who):
    who.post("/api/reflection/journal/{id}", {"text": "Запис"})
    who.post("/api/workout/session/{id}", {"duration": 40, "exercises": [{"exercise_name": "жим", "sets": 3}]})
    who.ask("Витратив 250 грн на каву")


def test_export_has_everything_and_delete_leaves_nothing(server, stranger):
    _fill(stranger)
    before = _stored()
    person = Person(server)
    _fill(person)
    auth_db.save_integration(person.id, "monobank", "token")
    exported = person.get("/api/user/export/{id}").json()["records"]
    assert {"JournalEntry", "WorkoutSession", "ExerciseLog", "Transaction"} <= set(exported)
    nodes, tables = _stored()
    assert nodes == before[0] + 1 + sum(map(len, exported.values()))  # nothing is stored that the export does not show
    assert all(now > then for now, then in zip(tables, before[1]))

    deleted = person.client.delete(f"/api/user/delete/{person.id}", headers=person.headers)
    assert deleted.status_code == 200
    assert _stored() == before
    assert person.get("/api/finance/summary/{id}").status_code == 404
    assert person.post("/api/auth/refresh").status_code == 401
