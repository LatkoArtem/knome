from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from typing import Optional
from datetime import date
from graph import queries as q

router = APIRouter(prefix="/api/subscriptions", tags=["subscriptions"])


def _user_exists(user_id: str) -> bool:
    return bool(q.get_user(user_id))


def _monthly_totals(subs: list[dict]) -> dict[str, float]:
    """Each currency on its own: 100 UAH and 10 USD are not 110 of anything."""
    totals: dict[str, float] = {}
    for s in subs:
        monthly = s["amount"] * {"yearly": 1 / 12, "weekly": 4.33}.get(s["billing_cycle"], 1)
        totals[s["currency"]] = totals.get(s["currency"], 0) + monthly
    return {currency: round(total, 2) for currency, total in totals.items()}


class SubscriptionRequest(BaseModel):
    name: str
    amount: float = Field(gt=0)
    currency: str = "UAH"
    billing_cycle: Optional[str] = "monthly"
    category: Optional[str] = "other"
    next_billing: Optional[str] = ""


@router.post("/{user_id}")
def add_subscription(user_id: str, req: SubscriptionRequest):
    if not _user_exists(user_id):
        raise HTTPException(404, "User not found")
    next_billing = req.next_billing or date.today().isoformat()
    sub_id = q.add_subscription(
        user_id, req.name, req.amount, req.currency,
        req.billing_cycle, req.category, next_billing
    )
    return {"id": sub_id, "status": "created"}


@router.get("/{user_id}")
def get_subscriptions(user_id: str):
    if not _user_exists(user_id):
        raise HTTPException(404, "User not found")
    subs = q.get_subscriptions(user_id)
    return {"subscriptions": subs, "monthly_totals": _monthly_totals(subs)}


@router.patch("/{sub_id}/deactivate")
def deactivate_subscription(sub_id: str):
    q.deactivate_subscription(sub_id)
    return {"status": "deactivated"}


@router.get("/summary/{user_id}")
def get_summary(user_id: str):
    if not _user_exists(user_id):
        raise HTTPException(404, "User not found")
    active = q.get_subscriptions(user_id)
    return {
        "active_count": len(active),
        "monthly_totals": _monthly_totals(active),
        "by_category": {
            category: _monthly_totals([s for s in active if s["category"] == category])
            for category in {s["category"] for s in active}
        },
        "upcoming_billing": sorted(
            [s for s in active if s.get("next_billing")],
            key=lambda x: x["next_billing"]
        )[:5],
    }
