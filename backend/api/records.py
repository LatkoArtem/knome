"""The records of the last two months in one answer. The pages count their numbers from it, and ask again after every message."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from graph import queries as q
from integrations.food import nutrition_of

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


class RecordChange(BaseModel):
    """The fields that a person can correct. Each kind of record has its own, see queries.EDITABLE."""
    amount: float | None = Field(None, gt=0)
    currency: str | None = Field(None, pattern="^(UAH|USD|EUR)$")
    category: str | None = Field(None, min_length=1, max_length=50)
    description: str | None = Field(None, max_length=500)
    sleep_hours: float | None = Field(None, ge=0, le=24)
    mood: int | None = Field(None, ge=1, le=10)
    energy: int | None = Field(None, ge=1, le=10)
    name: str | None = Field(None, min_length=1, max_length=200)
    calories: float | None = Field(None, ge=0)
    duration: int | None = Field(None, ge=1, le=24 * 60)
    notes: str | None = Field(None, max_length=4000)


CAN_BE_UNKNOWN = {"sleep_hours", "mood", "energy", "calories"}


@router.patch("/record/{record_id}")
async def change_record(record_id: str, body: RecordChange):
    fields = body.model_dump(exclude_unset=True)
    if "calories" in fields and fields["calories"] is None and "name" in fields:  # like a new record without calories
        fields["calories"] = (await nutrition_of(fields["name"], fields["name"]) or {}).get("calories")
    unknown = {field for field, value in fields.items() if value is None}
    if not unknown <= CAN_BE_UNKNOWN or not q.change_record(record_id, fields):
        raise HTTPException(status_code=422, detail="This record does not have such a field")
    return {"ok": True}


@router.delete("/record/{record_id}")
async def delete_record(record_id: str):
    q.delete_record(record_id)
    return {"ok": True}
