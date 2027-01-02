import asyncio
import json
import logging
import time
import unicodedata
from typing import Dict, Any
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from agents.onboarding import create_onboarding_agent, initial_greeting
from agents.orchestrator import create_orchestrator, split_events
from auth.security import decode_token
from graph.queries import get_user, set_user_language, user_exists
from lang import language, say, use_language
from triggers.store import pop_pending
from triggers.engine import register_connection, unregister_connection

logger = logging.getLogger(__name__)
router = APIRouter()

UNAUTHORIZED = 4401  # close code: the client takes a new access token and connects again
_AUTH_TIMEOUT_SEC = 10
_WORD_PAUSE_SEC = 0.03
_MAX_MESSAGE = 4000  # the regular expressions of the agents need seconds for 50 000 digits, and everybody else waits


def _is_supported_language(text: str) -> bool:
    """Return False if the message contains >25% chars outside Cyrillic/Latin."""
    meaningful = [
        ch for ch in text
        if not unicodedata.category(ch).startswith("Z")  # not whitespace
        and unicodedata.category(ch) not in ("Nd", "No", "Nl")  # not digits
        and unicodedata.category(ch) not in ("Po", "Ps", "Pe", "Pi", "Pf", "Pd", "Pc")  # not punctuation
        and unicodedata.category(ch) != "So"  # not emoji/symbols
    ]
    if not meaningful:
        return True
    other = sum(
        1 for ch in meaningful
        if unicodedata.category(ch).startswith("L")
        and not ("Ѐ" <= ch <= "ӿ")  # Cyrillic
        and not ("A" <= ch <= "Z" or "a" <= ch <= "z")  # Latin
    )
    return (other / len(meaningful)) <= 0.25

_sessions: Dict[str, Dict[str, Any]] = {}
_onboarding_agent = None
_orchestrator = None


def _get_onboarding_agent():
    global _onboarding_agent
    if _onboarding_agent is None:
        _onboarding_agent = create_onboarding_agent()
    return _onboarding_agent


def _get_orchestrator():
    global _orchestrator
    if _orchestrator is None:
        _orchestrator = create_orchestrator()
    return _orchestrator


def _init_session() -> Dict[str, Any]:
    return {
        "phase": "greeting",
        "name": "",
        "goals": [],
        "context_goal_index": 0,
        "context_answers": {},
        "saved": False,
    }


def forget_session(user_id: str) -> None:
    _sessions.pop(user_id, None)


async def _authenticate(websocket: WebSocket, user_id: str) -> float | None:
    """The first message must be {"auth": "<access token>", "lang": "en"}. Returns the time when the token expires.

    A browser cannot add headers to a WebSocket, and a token in the URL would end up in the server log.
    """
    payload = None
    try:
        message = json.loads(await asyncio.wait_for(websocket.receive_text(), _AUTH_TIMEOUT_SEC))
        payload = decode_token(message["auth"])
        _switch_language(message)
    except (asyncio.TimeoutError, ValueError, KeyError, TypeError):
        pass
    if not payload or payload["sub"] != user_id:
        await websocket.close(UNAUTHORIZED)
        return None
    return payload["exp"]


def _switch_language(message: dict) -> None:
    """The interface may change its language between two messages. Without `lang` it stays as it was."""
    if isinstance(message.get("lang"), str):
        use_language(message["lang"])


def _message_text(raw: str) -> str:
    try:
        message = json.loads(raw)
        text = message["text"]
        _switch_language(message)
    except (ValueError, KeyError, TypeError):
        return ""
    return text.strip() if isinstance(text, str) else ""


async def _stream_text(websocket: WebSocket, text: str, extra: Dict[str, Any] | None = None) -> None:
    """Stream text word-by-word, then send done signal."""
    words = text.split(" ")
    for i, word in enumerate(words):
        token = word if i == len(words) - 1 else word + " "
        await websocket.send_json({"token": token})
        await asyncio.sleep(_WORD_PAUSE_SEC)
    done_payload: Dict[str, Any] = {"done": True}
    if extra:
        done_payload.update(extra)
    await websocket.send_json(done_payload)


async def _onboard(websocket: WebSocket, user_id: str, user_text: str) -> None:
    session = _sessions[user_id]
    result = await _get_onboarding_agent().ainvoke({
        "user_id": user_id,
        "user_message": user_text,
        **session,
        "response": "",
    })
    _sessions[user_id] = {
        "phase": result["phase"],
        "name": result.get("name") or session["name"],
        "goals": result.get("goals") or session["goals"],
        "context_goal_index": result.get("context_goal_index", session["context_goal_index"]),
        "context_answers": result.get("context_answers") or session["context_answers"],
        "saved": result.get("saved", session["saved"]),
    }
    extra = None
    if result["phase"] == "done" and result.get("saved"):
        extra = {"onboarding_complete": True, "user_id": user_id, "name": result["name"]}
    await _stream_text(websocket, result["response"], extra=extra)


async def _answer(websocket: WebSocket, user_id: str, user_text: str) -> None:
    events, unsaved = split_events(user_text)
    answers = []
    for event in events:
        result = await _get_orchestrator().ainvoke({
            "user_id": user_id,
            "user_message": event,
            "domain": "",
            "graph_context": {},
            "response": "",
            "graph_updates": [],
        })
        answers.append(result["response"])
    if unsaved:
        said = ", ".join(f"«{part}»" for part in unsaved)
        answers.append(say(f"Не записано: {said}. Напиши це окремо й докладніше.", f"Not saved: {said}. Write it separately, with more detail."))
    await _stream_text(websocket, "\n".join(answers))


@router.websocket("/ws/chat/{user_id}")
async def websocket_chat(websocket: WebSocket, user_id: str):
    await websocket.accept()
    try:
        expires_at = await _authenticate(websocket, user_id)
        if expires_at is None:
            return
        await websocket.send_json({"ready": True})
        register_connection(user_id, websocket)

        if user_id not in _sessions:
            _sessions[user_id] = _init_session()
            if user_exists(user_id):
                _sessions[user_id].update(phase="done", name=get_user(user_id)["name"], saved=True)
        if _sessions[user_id]["phase"] == "greeting":
            await _stream_text(websocket, initial_greeting())

        for message in pop_pending(user_id):  # proactive messages that came while the user was away
            await websocket.send_json(message)

        while True:
            try:
                raw = await asyncio.wait_for(websocket.receive_text(), max(0, expires_at - time.time()))
            except asyncio.TimeoutError:
                await websocket.close(UNAUTHORIZED)
                return
            user_text = _message_text(raw)
            if not user_text:
                continue
            if len(user_text) > _MAX_MESSAGE:
                await _stream_text(websocket, say(
                    f"Повідомлення задовге. Найбільше {_MAX_MESSAGE} символів.",
                    f"The message is too long. The limit is {_MAX_MESSAGE} characters.",
                ))
                continue
            if not _is_supported_language(user_text):
                await _stream_text(websocket, say(
                    "Вибач, я розумію лише українську та англійську.", "Sorry, I understand only Ukrainian and English."
                ))
                continue
            set_user_language(user_id, language.get())
            handle = _answer if _sessions[user_id]["phase"] == "done" else _onboard
            try:
                await handle(websocket, user_id, user_text)
            except WebSocketDisconnect:
                raise
            except Exception:
                logger.exception("Chat error for user %s", user_id)
                await _stream_text(websocket, say("Вибач, сталася помилка. Спробуй ще раз.", "Sorry, something went wrong. Try again."))
    except WebSocketDisconnect:
        pass
    finally:
        unregister_connection(user_id, websocket)
