"""Everything the main screen shows next to the chat, in one answer. It asks again after every message."""
from datetime import date

from fastapi import APIRouter

from graph import queries as q

router = APIRouter()


@router.get("/today/{user_id}")
async def today(user_id: str):
    now, month = date.today().isoformat(), date.today().replace(day=1).isoformat()
    week = q.days_ago(6)
    spending = q.get_spending(user_id, month, q.get_spending(user_id, q.days_ago(29))["currency"])
    limits = {b["category"]: b["limit_amount"] for b in q.get_budgets(user_id)}
    categories = sorted({*limits, *spending["by_category"]}, key=lambda c: (c not in limits, -spending["by_category"].get(c, 0)))
    checkins = q.get_recent_checkins(user_id, since=week)
    studied = q.get_learning_sessions(user_id, limit=1000, since=week)
    tasks = q.get_tasks(user_id)
    workouts = [w for w in q.get_recent_workout_sessions(user_id, limit=30) if w["date"] >= week]

    def last(field: str):
        return next((c[field] for c in checkins if c[field] is not None), None)

    return {
        "money": {
            "currency": spending["currency"],
            "month": spending["total"],
            "today": q.get_spending(user_id, now, spending["currency"])["total"],
            "other_currencies": spending["other_currencies"],
            "categories": [
                {"category": c, "spent": round(spending["by_category"].get(c, 0), 2), "limit": limits.get(c)} for c in categories[:4]
            ],
        },
        "health": {
            "sleep": last("sleep_hours"), "mood": last("mood"), "energy": last("energy"),
            "average_sleep": q.average(checkins, "sleep_hours"), "average_mood": q.average(checkins, "mood"),
            "nights": [{"date": c["date"][:10], "sleep": c["sleep_hours"]} for c in reversed(checkins) if c["sleep_hours"] is not None],
            "calories": round(sum(f["calories"] or 0 for f in q.get_recent_food_entries(user_id, limit=100, since=now))),
        },
        "learning": {
            "minutes": sum(s["duration"] or 0 for s in studied),
            "sessions": len(studied),
            "due": [topic["topic_name"] for topic in q.get_due_reviews(user_id)][:3],
        },
        "tasks": {
            "active": len(tasks),
            "first": [{"id": t["id"], "title": t["title"], "due": t["due_date"], "important": t["priority"] >= 4} for t in tasks[:3]],
        },
        "workouts": len(workouts),
    }
