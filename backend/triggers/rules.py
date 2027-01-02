"""
Trigger condition evaluators.
Each rule returns a message string if triggered, None otherwise.
"""
import logging
from datetime import date
from typing import Optional

from api.ml import get_burnout_result
from graph.queries import (
    get_user_context,
    get_recent_checkins,
    get_learning_sessions,
    get_recent_transactions,
    days_ago,
    in_main_currency,
)
from lang import count, counted, grouped, say
from llm.client import llm_respond

logger = logging.getLogger(__name__)


async def _llm_or(system: str, prompt: str, fallback: str) -> str:
    result = await llm_respond(system, prompt)
    return result if result else fallback


# ── Individual rule functions ────────────────────────────────────────────────

_MORNING_SYSTEM = """You are Knome sending a proactive morning message to the user.
Keep it warm, brief (1 sentence).
Mention their name if provided. Prompt them to log today's check-in."""

_WEEKLY_SYSTEM = """You are Knome sending a Sunday weekly recap to the user.
Keep it encouraging, 2-3 sentences.
Summarize what was good this week based on the context provided."""


async def rule_morning_checkin(user_id: str) -> Optional[str]:
    """09:00 daily — nudge if no check-in today."""
    checkins = get_recent_checkins(user_id, limit=1)
    today = date.today().isoformat()
    if checkins and checkins[0].get("date", "")[:10] == today:
        return None  # already done

    ctx = get_user_context(user_id)
    name = ctx.get("user", {}).get("name", "")
    name_part = f", {name}" if name else ""
    fallback = say(
        f"Доброго ранку{name_part}! Як пройшла ніч? Запиши сон і настрій.",
        f"Good morning{name_part}! How was the night? Write down your sleep and mood.",
    )
    return await _llm_or(
        _MORNING_SYSTEM,
        f"User name: {name}. Morning nudge for daily check-in.",
        fallback,
    )


async def rule_learning_gap(user_id: str) -> Optional[str]:
    """Pattern: 3+ days without any learning session."""
    sessions = get_learning_sessions(user_id, limit=1)
    if not sessions:
        return None  # new user — hasn't started yet, no gap to report

    last_date = sessions[0].get("date", "")[:10]
    try:
        last = date.fromisoformat(last_date)
        gap_days = (date.today() - last).days
    except ValueError:
        return None

    if gap_days < 3:
        return None

    ctx = get_user_context(user_id)
    name = ctx.get("user", {}).get("name", "")
    name_part = f", {name}" if name else ""
    return say(
        f"Привіт{name_part}! Вже {count(gap_days, 'день', 'дні', 'днів')} без навчання. Сьогодні вистачить і 10 хвилин.",
        f"Hi{name_part}! It has been {counted(gap_days, 'day')} without studying. Even 10 minutes today will help.",
    )


async def rule_low_mood_streak(user_id: str) -> Optional[str]:
    """Pattern: mood < 5 in the last 4 check-ins that name it."""
    moods = [c["mood"] for c in get_recent_checkins(user_id, limit=30) if c["mood"] is not None][:4]
    if len(moods) < 4 or max(moods) >= 5:
        return None

    ctx = get_user_context(user_id)
    name = ctx.get("user", {}).get("name", "")
    avg = round(sum(moods) / len(moods), 1)
    name_part = f", {name}" if name else ""
    fallback = say(
        f"Привіт{name_part}. Настрій останніми днями {avg}/10. Як справи?",
        f"Hi{name_part}. Your mood was {avg}/10 lately. How are you?",
    )
    return await _llm_or(
        "You are Knome. The user had 4 consecutive low mood check-ins. Send a caring, brief (1-2 sentences) message. Don't be dramatic.",
        f"User: {name}. Last 4 moods: {moods}. Avg: {avg}/10.",
        fallback,
    )


async def rule_spending_anomaly(user_id: str) -> Optional[str]:
    """Event: today's spending > 2x the daily average for this week."""
    txs = in_main_currency(get_recent_transactions(user_id, limit=1000, since=days_ago(7)))
    if len(txs) < 5:
        return None

    today = date.today().isoformat()
    today_total = sum(t["amount"] for t in txs if t["date"][:10] == today)
    if today_total == 0:
        return None

    # Average daily spending (last 7 days excluding today)
    past = [t["amount"] for t in txs if t["date"][:10] < today]
    if not past:
        return None
    daily_avg = sum(past) / 7

    if today_total < daily_avg * 2:
        return None

    currency = txs[0]["currency"] if txs else "UAH"
    ctx = get_user_context(user_id)
    name = ctx.get("user", {}).get("name", "")
    name_part = f", {name}" if name else ""
    fallback = say(
        f"Привіт{name_part}. Сьогодні витрачено {grouped(today_total)} {currency}, щонайменше вдвічі більше, ніж зазвичай за день.",
        f"Hi{name_part}. You spent {grouped(today_total)} {currency} today, at least twice your usual day.",
    )
    return await _llm_or(
        "You are Knome. The user spent 2x their daily average today. Send a brief, non-judgmental check-in.",
        f"User: {name}. Today: {today_total:.0f} {currency}. Daily avg: {daily_avg:.0f} {currency}.",
        fallback,
    )


async def rule_weekly_report(user_id: str) -> Optional[str]:
    """Sunday 10:00 — weekly summary."""
    ctx = get_user_context(user_id)
    if not ctx:
        return None

    from llm.context import format_context
    ctx_str = format_context(ctx)
    name = ctx.get("user", {}).get("name", "")
    name_part = f", {name}" if name else ""
    fallback = say(
        f"Привіт{name_part}! Тиждень завершено. Його числа є на сторінці «Огляд».",
        f"Hi{name_part}! The week is over. Its numbers are on the Overview page.",
    )
    return await _llm_or(
        _WEEKLY_SYSTEM,
        f"User data for the week:\n{ctx_str}",
        fallback,
    )


async def rule_burnout_risk(user_id: str) -> Optional[str]:
    """Pattern: burnout score >= 60 (high risk)."""
    result = get_burnout_result(user_id)
    if result.level != "high":
        return None

    ctx = get_user_context(user_id)
    name = ctx.get("user", {}).get("name", "")
    top_factor = result.factors[0] if result.factors else ""
    name_part = f", {name}" if name else ""
    fallback = say(
        f"Привіт{name_part}. Схоже на перевтому: {result.score} зі 100 балів. Може, варто зробити паузу?",
        f"Hi{name_part}. You may be overworked: {result.score} points out of 100. Maybe it is time for a break?",
    )
    return await _llm_or(
        "You are Knome. The user shows high burnout risk. Send a caring, brief (2 sentences) message. Mention signs of fatigue. Don't be dramatic.",
        f"User: {name}. Burnout score: {result.score}/100. Top factor: {top_factor}. Recommendations: {', '.join(result.recommendations[:2])}.",
        fallback,
    )


# ── Run all event/pattern rules for one user ────────────────────────────────

async def evaluate_all(user_id: str) -> list[tuple[str, str]]:
    """
    Run all pattern/event rules. Returns list of (trigger_type, message).
    Called by the scheduler every 15 minutes.
    """
    results = []
    checks = [
        ("learning_gap",    rule_learning_gap),
        ("low_mood_streak", rule_low_mood_streak),
        ("spending_anomaly", rule_spending_anomaly),
        ("burnout_risk",    rule_burnout_risk),
    ]
    for trigger_type, fn in checks:
        try:
            msg = await fn(user_id)
            if msg:
                results.append((trigger_type, msg))
        except Exception:
            logger.exception("Trigger %s failed", trigger_type)
    return results
