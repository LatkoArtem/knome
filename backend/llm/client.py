"""
Ollama client. Returns None when there is no answer, so callers fall back to rules.
"""
import logging
import os
import time
from typing import Optional

import httpx
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_ollama import ChatOllama

from lang import say

logger = logging.getLogger(__name__)

BASE_URL = os.getenv("OLLAMA_BASE_URL") or "http://localhost:11434"
MODEL = os.getenv("LLM_MODEL") or "qwen2.5:7b"

_CHECK_EVERY_SEC = 60
_client: ChatOllama | None = None
_checked: tuple[float, bool] = (float("-inf"), False)


async def is_available() -> bool:
    """True if Ollama answers and has the model. Remembered for a minute: without Ollama replies do not wait for it."""
    global _checked
    if time.monotonic() - _checked[0] > _CHECK_EVERY_SEC:
        try:
            async with httpx.AsyncClient(timeout=1) as client:
                models = (await client.get(f"{BASE_URL}/api/tags")).json()["models"]
            available = any(m["name"] in (MODEL, f"{MODEL}:latest") for m in models)
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            available = False
        _checked = (time.monotonic(), available)
    return _checked[1]


async def llm_respond(system: str, user: str, in_language: bool = True) -> Optional[str]:
    """Full text of the answer in the language of the user, or None if the model is not available."""
    global _client
    if not await is_available():
        return None
    if in_language:
        system += "\nAnswer only in " + say("Ukrainian", "English") + ", whatever language the user writes in."
    try:
        if _client is None:
            _client = ChatOllama(
                model=MODEL, base_url=BASE_URL, temperature=0.7, num_predict=256, client_kwargs={"timeout": 60}
            )
        result = await _client.ainvoke([SystemMessage(content=system), HumanMessage(content=user)])
        return result.content.strip() or None
    except Exception as exc:
        logger.warning("Ollama did not answer (%s), using rules", exc)
        return None
