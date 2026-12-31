"""The records of the last two months in one answer. The pages count their numbers from it, and ask again after every message."""
from fastapi import APIRouter

from graph import queries as q

router = APIRouter()

DAYS = 62  # this month next to the month before


@router.get("/records/{user_id}")
async def records(user_id: str):
    return {
        "currency": q.get_spending(user_id, q.days_ago(29))["currency"],
        "records": q.get_records(user_id, q.days_ago(DAYS - 1)),
        "tasks": q.get_tasks(user_id),
        "due": [topic["topic_name"] for topic in q.get_due_reviews(user_id)],
    }


@router.delete("/record/{record_id}")
async def delete_record(record_id: str):
    q.delete_record(record_id)
    return {"ok": True}
