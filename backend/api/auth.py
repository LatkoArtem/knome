"""Sign-in: register, login, guest, refresh, logout, me.

The browser gets a short access token in the answer and a refresh token in an httpOnly cookie.
Every refresh replaces the refresh token, see auth/db.py.
"""
import hashlib
import secrets
import time
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, field_validator

from lang import language, say
from seed import create_demo_user
from api.limiter import limiter
from auth.db import (
    create_auth_user, email_exists, get_auth_by_email, get_auth_by_user_id,
    revoke_session, save_refresh_token, use_refresh_token,
)
from auth.deps import current_user_id
from auth.security import IS_PRODUCTION, create_access_token, hash_password, verify_password
from graph.queries import create_user, get_user

router = APIRouter(prefix="/auth", tags=["auth"])

_COOKIE = "knome_refresh"
_COOKIE_PATH = "/api/auth"
_REFRESH_TTL = timedelta(days=30)


class RegisterRequest(BaseModel):
    name: str
    email: EmailStr
    password: str

    @field_validator("password")
    @classmethod
    def password_length(cls, v: str) -> str:
        if len(v) < 6:
            raise ValueError(say("Пароль має містити мінімум 6 символів", "The password needs at least 6 characters"))
        return v

    @field_validator("name")
    @classmethod
    def name_not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError(say("Ім'я не може бути порожнім", "The name cannot be empty"))
        return v.strip()


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class AuthResponse(BaseModel):
    user_id: str
    name: str
    email: str
    token: str


class TokenResponse(BaseModel):
    user_id: str
    token: str
    name: str | None = None


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _start_session(response: Response, user_id: str, family: str | None = None) -> str:
    """Set a new refresh cookie and return an access token."""
    refresh_token = secrets.token_urlsafe(32)
    save_refresh_token(
        _hash(refresh_token), user_id, family or uuid.uuid4().hex, time.time() + _REFRESH_TTL.total_seconds()
    )
    response.set_cookie(
        _COOKIE, refresh_token, max_age=int(_REFRESH_TTL.total_seconds()), path=_COOKIE_PATH,
        httponly=True, samesite="strict", secure=IS_PRODUCTION,
    )
    return create_access_token(user_id)


@router.post("/register", response_model=AuthResponse)
@limiter.limit("3/minute")
async def register(request: Request, response: Response, body: RegisterRequest):
    if email_exists(body.email):
        raise HTTPException(status_code=409, detail=say("Email вже використовується", "This email is already used"))

    user_id = create_user(name=body.name, language=language.get())
    create_auth_user(
        user_id=user_id,
        email=body.email,
        password_hash=hash_password(body.password),
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    return AuthResponse(user_id=user_id, name=body.name, email=body.email, token=_start_session(response, user_id))


@router.post("/login", response_model=AuthResponse)
@limiter.limit("10/minute")
async def login(request: Request, response: Response, body: LoginRequest):
    auth = get_auth_by_email(body.email)
    if not auth or not verify_password(body.password, auth["password_hash"]):
        raise HTTPException(status_code=401, detail=say("Невірний email або пароль", "Wrong email or password"))

    user_id = auth["user_id"]
    user = get_user(user_id)
    name = user["name"] if user else ""
    return AuthResponse(user_id=user_id, name=name, email=body.email, token=_start_session(response, user_id))


@router.post("/guest", response_model=TokenResponse)
@limiter.limit("10/minute")
async def guest(request: Request, response: Response):
    """A session without an account. The profile itself appears after the onboarding chat."""
    user_id = str(uuid.uuid4())
    return TokenResponse(user_id=user_id, token=_start_session(response, user_id))


@router.post("/demo", response_model=TokenResponse)
@limiter.limit("3/minute")
async def demo(request: Request, response: Response):
    """A guest session with invented data, a new one each time. Everything in it can be changed or deleted."""
    # ponytail: nobody deletes these guests, clean them up by created_at if a public server fills with them
    user_id = create_demo_user()
    return TokenResponse(user_id=user_id, token=_start_session(response, user_id), name=get_user(user_id)["name"])


@router.post("/refresh", response_model=TokenResponse)
async def refresh(response: Response, knome_refresh: str = Cookie(default="")):
    session = use_refresh_token(_hash(knome_refresh))
    if not session:
        raise HTTPException(status_code=401, detail=say("Сесія завершилась, увійди знову", "The session is over, sign in again"))
    user_id = session["user_id"]
    return TokenResponse(user_id=user_id, token=_start_session(response, user_id, session["family"]))


@router.post("/logout")
async def logout(response: Response, knome_refresh: str = Cookie(default="")):
    revoke_session(_hash(knome_refresh))
    response.delete_cookie(_COOKIE, path=_COOKIE_PATH)
    return {"ok": True}


@router.get("/me")
async def me(user_id: str = Depends(current_user_id)):
    user = get_user(user_id)
    if not user:
        raise HTTPException(status_code=404, detail=say("Користувача не знайдено", "User not found"))
    auth = get_auth_by_user_id(user_id)
    return {
        "user_id": user_id,
        "name": user["name"],
        "email": auth["email"] if auth else None,  # a guest has no email
        "language": user["language"],
        "created_at": user["created_at"],
    }
