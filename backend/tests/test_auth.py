"""Sign-in, short access tokens and refresh tokens that work once."""
import os
import subprocess
import sys
import time

import jwt

import auth.db
from auth import security


def test_login_and_me(person):
    assert person.get("/api/auth/me").json()["email"] == person.email
    wrong = person.post("/api/auth/login", {"email": person.email, "password": "wrong-password"})
    assert wrong.status_code == 401
    right = person.post("/api/auth/login", {"email": person.email, "password": person.password})
    assert right.json()["user_id"] == person.id


def test_email_is_used_once(person):
    again = person.post("/api/auth/register", {"name": "X", "email": person.email, "password": "123456"})
    assert again.status_code == 409


def test_access_token_lives_15_minutes(person):
    expires = jwt.decode(person.token, options={"verify_signature": False})["exp"]
    assert 14 * 60 < expires - time.time() <= 15 * 60


def test_forged_and_expired_tokens_are_refused(person):
    now = int(time.time())
    for token in (
        jwt.encode({"sub": person.id, "exp": now + 60}, "another-secret-another-secret-another", algorithm="HS256"),
        jwt.encode({"sub": person.id, "exp": now - 1}, security._SECRET, algorithm="HS256"),
        jwt.encode({"sub": person.id}, security._SECRET, algorithm="HS256"),
        jwt.encode({"sub": person.id, "exp": now + 60}, None, algorithm="none"),
        "garbage",
    ):
        person.token = token
        assert person.get("/api/auth/me").status_code == 401


def test_refresh_cookie_is_hidden_from_scripts(person):
    header = person.post("/api/auth/login", {"email": person.email, "password": person.password}).headers["set-cookie"]
    assert "HttpOnly" in header and "SameSite=strict" in header and "Path=/api/auth" in header


def test_refresh_replaces_the_token(person):
    old = person.client.cookies["knome_refresh"]
    answer = person.post("/api/auth/refresh")
    assert answer.status_code == 200
    assert person.client.cookies["knome_refresh"] != old
    person.token = answer.json()["token"]
    assert person.get("/api/auth/me").status_code == 200


def test_copied_refresh_token_ends_the_session(person, monkeypatch):
    stolen = person.client.cookies["knome_refresh"]
    assert person.post("/api/auth/refresh").status_code == 200

    monkeypatch.setattr(auth.db, "REUSE_GRACE_SEC", -1)
    own = person.client.cookies["knome_refresh"]
    person.client.cookies.clear()
    thief = person.client.post("/api/auth/refresh", headers={"Cookie": f"knome_refresh={stolen}"})
    assert thief.status_code == 401
    owner = person.client.post("/api/auth/refresh", headers={"Cookie": f"knome_refresh={own}"})
    assert owner.status_code == 401


def test_two_tabs_may_refresh_at_the_same_moment(person):
    cookie = {"Cookie": f"knome_refresh={person.client.cookies['knome_refresh']}"}
    person.client.cookies.clear()
    first = person.client.post("/api/auth/refresh", headers=cookie)
    person.client.cookies.clear()
    second = person.client.post("/api/auth/refresh", headers=cookie)
    assert (first.status_code, second.status_code) == (200, 200)


def test_logout_ends_the_session(person):
    cookie = {"Cookie": f"knome_refresh={person.client.cookies['knome_refresh']}"}
    assert person.post("/api/auth/logout").status_code == 200
    person.client.cookies.clear()
    assert person.client.post("/api/auth/refresh", headers=cookie).status_code == 401


def _secret_of_a_new_process(tmp_path, **env):
    code = "from auth.security import _SECRET; print(_SECRET)"
    env = {"SYSTEMROOT": os.environ.get("SYSTEMROOT", ""), "AUTH_DB_PATH": str(tmp_path / "auth.db"), **env}
    return subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True)


def test_production_does_not_start_without_a_secret(tmp_path):
    result = _secret_of_a_new_process(tmp_path, ENV="production")
    assert result.returncode != 0 and "JWT_SECRET is required" in result.stderr


def test_development_secret_is_random_and_kept(tmp_path):
    first, second = _secret_of_a_new_process(tmp_path), _secret_of_a_new_process(tmp_path)
    assert first.stdout == second.stdout and len(first.stdout.strip()) == 64
    assert (tmp_path / "jwt_secret").read_text() == first.stdout.strip()
