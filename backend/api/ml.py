"""Burnout score and spending forecast."""
from dataclasses import asdict

from fastapi import APIRouter, HTTPException

from graph.queries import (
    days_ago,
    in_main_currency,
    get_recent_checkins,
    get_learning_sessions,
    get_recent_transactions,
    user_exists,
)
from ml.burnout import predict as burnout_predict
from ml.forecasting import MIN_DAYS, predict as forecast_predict

router = APIRouter(tags=["ml"])


def _sessions_in_window(sessions: list[dict], days_back: int, offset: int = 0) -> int:
    start = days_ago(offset + days_back)
    end = days_ago(offset)
    return sum(1 for s in sessions if start < s["date"][:10] <= end)


def get_burnout_result(user_id: str):
    sessions = get_learning_sessions(user_id, limit=1000, since=days_ago(13))
    return burnout_predict(
        get_recent_checkins(user_id, limit=14),
        sessions_7d=_sessions_in_window(sessions, days_back=7),
        sessions_prev7d=_sessions_in_window(sessions, days_back=7, offset=7),
    )


@router.get("/ml/burnout/{user_id}")
async def get_burnout(user_id: str):
    if not user_exists(user_id):
        raise HTTPException(status_code=404, detail="User not found")

    result = get_burnout_result(user_id)
    return {
        "score":           result.score,
        "level":           result.level,
        "factors":         result.factors,
        "recommendations": result.recommendations,
        "model":           result.model,
    }


@router.get("/ml/forecast/{user_id}")
async def get_forecast(user_id: str):
    if not user_exists(user_id):
        raise HTTPException(status_code=404, detail="User not found")

    transactions = in_main_currency(get_recent_transactions(user_id, limit=5000, since=days_ago(240)))
    result = forecast_predict(transactions)
    return {**asdict(result), "enough": result.enough, "min_days": MIN_DAYS}
