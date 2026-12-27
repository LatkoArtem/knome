from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional

from agents.workout import parse_exercise
from graph.queries import (
    user_exists,
    create_workout_program,
    days_ago,
    get_workout_programs,
    get_active_workout_program,
    add_workout_session,
    add_exercise_log,
    get_recent_workout_sessions,
    get_session_exercises,
    total_minutes,
)

router = APIRouter()


class WorkoutProgramRequest(BaseModel):
    name: str
    goal: str
    days_per_week: int
    equipment: str
    level: str
    duration_min: int = 60


class WorkoutSessionRequest(BaseModel):
    duration: Optional[int] = None
    notes: str = ""
    rating: int = 0
    program_id: str = ""
    exercises: list[dict] = []


class ExerciseLogRequest(BaseModel):
    exercise_name: str
    sets: int
    reps: str
    weight: str = "0"
    rpe: float = 0.0


@router.get("/workout/programs/{user_id}")
async def get_programs(user_id: str):
    if not user_exists(user_id):
        raise HTTPException(status_code=404, detail="User not found")
    programs = get_workout_programs(user_id)
    active = get_active_workout_program(user_id)
    return {"programs": programs, "active": active}


@router.post("/workout/program/{user_id}")
async def create_program(user_id: str, body: WorkoutProgramRequest):
    if not user_exists(user_id):
        raise HTTPException(status_code=404, detail="User not found")
    program_id = create_workout_program(
        user_id,
        name=body.name,
        goal=body.goal,
        days_per_week=body.days_per_week,
        equipment=body.equipment,
        level=body.level,
        duration_min=body.duration_min,
    )
    return {"program_id": program_id, "message": "Program created and set as active"}


@router.post("/workout/session/{user_id}")
async def log_session(user_id: str, body: WorkoutSessionRequest):
    if not user_exists(user_id):
        raise HTTPException(status_code=404, detail="User not found")
    # A line of the form comes as {"name": "Bench press 80kg 4×5"}. The notes keep it as it was typed, like in the chat
    typed = [ex["name"] for ex in body.exercises if ex.keys() == {"name"}]
    session_id = add_workout_session(
        user_id,
        duration=body.duration,
        notes="; ".join(filter(None, [body.notes, *typed])),
        rating=body.rating,
        program_id=body.program_id,
    )
    for ex in body.exercises:
        if ex.keys() == {"name"}:
            ex = parse_exercise(ex["name"]) or ex
        add_exercise_log(
            session_id,
            exercise_name=ex.get("exercise_name", ex.get("name", "")),
            sets=ex.get("sets", 0),
            reps=str(ex.get("reps", "")),
            weight=str(ex.get("weight", "0")),
            rpe=float(ex.get("rpe", 0.0)),
        )
    return {"session_id": session_id, "exercises_logged": len(body.exercises)}


@router.get("/workout/sessions/{user_id}")
async def get_sessions(user_id: str, limit: int = 10):
    if not user_exists(user_id):
        raise HTTPException(status_code=404, detail="User not found")
    sessions = get_recent_workout_sessions(user_id, limit=limit)
    return {"sessions": sessions, "count": len(sessions)}


@router.get("/workout/session/{session_id}/exercises")
async def get_exercises(session_id: str):
    exercises = get_session_exercises(session_id)
    return {"exercises": exercises}


@router.get("/workout/summary/{user_id}")
async def workout_summary(user_id: str):
    if not user_exists(user_id):
        raise HTTPException(status_code=404, detail="User not found")
    sessions = get_recent_workout_sessions(user_id, limit=1000)
    active = get_active_workout_program(user_id)

    total = len(sessions)
    last_date = sessions[0]["date"] if sessions else None

    weekly = [s for s in sessions if s["date"] >= days_ago(6)]

    return {
        "total_sessions": total,
        "sessions_this_week": len(weekly),
        "minutes_this_week": total_minutes(weekly),
        "last_session_date": last_date,
        "active_program": active,
    }
