from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, model_validator
from graph.queries import (
    add_checkin, add_food_entry, average, days_ago, get_recent_checkins, get_recent_food_entries, user_exists,
)
from integrations.food import nutrition_of

router = APIRouter()


class CheckInRequest(BaseModel):
    """A value that the person did not name stays empty."""
    sleep_hours: float | None = Field(None, ge=0, le=24)
    mood: int | None = Field(None, ge=1, le=10)
    energy: int | None = Field(None, ge=1, le=10)
    notes: str = ""

    @model_validator(mode="after")
    def says_something(self):
        if self.sleep_hours is self.mood is self.energy is None and not self.notes.strip():
            raise ValueError("Name the sleep, the mood or the energy, or write a note")
        return self


class FoodEntryRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    calories: float | None = Field(None, ge=0)


@router.get("/health-domain/summary/{user_id}")
async def health_summary(user_id: str):
    if not user_exists(user_id):
        raise HTTPException(status_code=404, detail="User not found")
    checkins = get_recent_checkins(user_id, since=days_ago(6))
    food = get_recent_food_entries(user_id, limit=1000, since=days_ago(6))
    counted = [f for f in food if f["calories"] is not None]
    days_with_food = len({f["date"][:10] for f in counted})
    return {
        "recent_checkins": checkins,
        "avg_calories_7d": round(sum(f["calories"] for f in counted) / days_with_food) if counted else None,
        "avg_mood_7d": average(checkins, "mood"),
        "avg_sleep_7d": average(checkins, "sleep_hours"),
        "checkin_count": len(checkins),
    }


@router.post("/health-domain/checkin/{user_id}")
async def log_checkin(user_id: str, body: CheckInRequest):
    if not user_exists(user_id):
        raise HTTPException(status_code=404, detail="User not found")
    cid = add_checkin(user_id, body.sleep_hours, body.mood, body.energy, body.notes)
    return {"checkin_id": cid}


@router.post("/health-domain/food/{user_id}")
async def log_food(user_id: str, body: FoodEntryRequest):
    if not user_exists(user_id):
        raise HTTPException(status_code=404, detail="User not found")
    macros = {"calories": body.calories} if body.calories is not None else await nutrition_of(body.name, body.name) or {}
    macros.pop("grams", None)
    fid = add_food_entry(user_id, body.name, **macros)
    return {"food_entry_id": fid}
