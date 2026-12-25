"""Tests run on a temporary database, without a network and without a model."""
import math
import os
import tempfile
import uuid

_tmp = tempfile.mkdtemp(prefix="knome-test-")
os.environ.update(
    KUZU_DB_PATH=os.path.join(_tmp, "graph.db"),
    AUTH_DB_PATH=os.path.join(_tmp, "auth.db"),
    JWT_SECRET="only-for-tests-only-for-tests-only-for-tests",
    ENV="test",
)

import pytest
from fastapi.testclient import TestClient

from api.limiter import limiter
from integrations import food
from llm import client as llm
from main import app

limiter.enabled = False


@pytest.fixture(scope="session")
def server():
    with TestClient(app) as client:
        yield client


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    async def not_found(_query):
        return None

    monkeypatch.setattr(food, "_search_off", not_found)
    monkeypatch.setattr(llm, "_checked", (math.inf, False))  # Ollama is not there and nobody asks again


class Person:
    """A signed-in user with their own cookies."""

    def __init__(self, server, name="Олена"):
        self.client = TestClient(app)  # no lifespan: `server` already runs it
        self.id = self.token = ""
        self.email = f"{uuid.uuid4().hex}@example.com"
        self.password = "correct-password"
        answer = self.post("/api/auth/register", {"name": name, "email": self.email, "password": self.password})
        assert answer.status_code == 200, answer.text
        self.id, self.token = answer.json()["user_id"], answer.json()["token"]

    @property
    def headers(self):
        return {"Authorization": f"Bearer {self.token}"} if self.token else {}

    def get(self, path):
        return self.client.get(path.format(id=self.id), headers=self.headers)

    def post(self, path, body=None):
        return self.client.post(path.format(id=self.id), json=body or {}, headers=self.headers)

    def ask(self, *messages):
        """Send chat messages and return the answers."""
        return chat(self.client, self.id, self.token, *messages)


def read_answer(ws):
    text = ""
    while True:
        frame = ws.receive_json()
        if frame.get("done"):
            return text, frame
        text += frame.get("token", "")


def chat(client, user_id, token, *messages):
    with client.websocket_connect(f"/ws/chat/{user_id}") as ws:
        ws.send_json({"auth": token})
        assert ws.receive_json() == {"ready": True}
        answers = []
        for message in messages:
            ws.send_json({"text": message})
            answers.append(read_answer(ws)[0])
        return answers


@pytest.fixture
def person(server):
    return Person(server)


@pytest.fixture
def stranger(server):
    return Person(server, "Петро")
