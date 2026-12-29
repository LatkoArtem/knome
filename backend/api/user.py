"""User data management: export and account deletion."""
import logging
from datetime import datetime, timezone

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from lang import say
from api.chat import forget_session
from auth.db import delete_auth_user, get_auth_by_user_id
from graph import queries as q

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/user", tags=["user"])


@router.get("/export/{user_id}")
async def export_user_data(user_id: str):
    """All records of the user as JSON."""
    auth = get_auth_by_user_id(user_id)
    return JSONResponse(
        content={
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "user": {**q.get_user(user_id), "email": auth["email"] if auth else None},
            "records": q.export_user(user_id),
        },
        headers={"Content-Disposition": f'attachment; filename="knome_export_{user_id[:8]}.json"'},
    )


@router.delete("/delete/{user_id}")
async def delete_user(user_id: str):
    """Delete all user data from Kuzu and SQLite."""
    q.delete_user(user_id)
    delete_auth_user(user_id)
    forget_session(user_id)
    logger.info("User %s deleted", user_id)
    return {"ok": True, "message": say("Всі дані видалено", "All data is deleted")}
