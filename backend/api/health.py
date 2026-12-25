from fastapi import APIRouter

from llm import client

router = APIRouter()


@router.get("/health")
async def health_check() -> dict:
    """`model` is null when answers come from rules, without a language model."""
    return {"status": "ok", "service": "knome", "model": client.MODEL if await client.is_available() else None}
