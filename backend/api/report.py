"""On-demand AI report generation."""
from fastapi import APIRouter, HTTPException
from graph.queries import user_exists, get_user_context
from lang import count, counted, decimal, lasting, say
from llm.client import llm_respond
from llm.context import format_context

router = APIRouter(prefix="/report", tags=["report"])

_WEEKLY_SYSTEM = """You are Knome, a personal AI agent. Generate a warm, insightful weekly summary for the user.
Structure it as:
1. One encouraging opening line about their week
2. 2-3 key observations about learning, health, or finance
3. One actionable suggestion for next week

Keep it to 4-6 sentences total. Use their name if provided."""


@router.post("/weekly/{user_id}")
async def generate_weekly_report(user_id: str):
    if not user_exists(user_id):
        raise HTTPException(status_code=404, detail="User not found")

    ctx = get_user_context(user_id)
    name = ctx.get("user", {}).get("name", "")
    ctx_str = format_context(ctx)

    prompt = f"User name: {name}\n\nWeek data:\n{ctx_str}"
    report = await llm_respond(_WEEKLY_SYSTEM, prompt)

    if not report:
        # Rule-based fallback
        h = ctx.get("health", {})
        f = ctx.get("finance", {})
        l = ctx.get("learning", {})
        name_part = f", {name}" if name else ""
        parts = [say(f"Привіт{name_part}! Ось твій тижневий підсумок.", f"Hi{name_part}! Here is your week.")]
        if "avg_mood" in h:
            parts.append(say(f"Середній настрій: {decimal(h['avg_mood'])}/10.", f"Average mood: {decimal(h['avg_mood'])}/10."))
        if "avg_sleep" in h:
            parts.append(say("Середній сон", "Average sleep") + f": {lasting(h['avg_sleep'] * 60)}.")
        if f.get("total_spent"):
            parts.append(say(f"Витрати за тиждень: {f['total_spent']}.", f"Spent this week: {f['total_spent']}."))
        if l.get("total_minutes"):
            sessions = l.get("session_count", 0)
            parts.append(say(
                f"Навчання: {lasting(l['total_minutes'])} за {count(sessions, 'заняття', 'заняття', 'занять')}.",
                f"Study: {lasting(l['total_minutes'])} in {counted(sessions, 'session')}.",
            ))
        report = " ".join(parts)

    return {"report": report, "user_name": name}
