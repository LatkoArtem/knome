from fastapi import APIRouter
from pydantic import BaseModel, Field
from graph import queries as q

router = APIRouter(prefix="/api/networth", tags=["networth"])


class AssetIn(BaseModel):
    name: str
    category: str = "other"
    value: float = Field(gt=0)
    currency: str = "UAH"
    notes: str = ""


class AssetValueIn(BaseModel):
    value: float = Field(ge=0)


class DebtIn(BaseModel):
    name: str
    category: str = "loan"
    amount: float = Field(gt=0)
    currency: str = "UAH"
    interest_rate: float = Field(0.0, ge=0)
    due_date: str = ""


@router.post("/asset/{user_id}")
async def add_asset(user_id: str, body: AssetIn):
    aid = q.add_asset(user_id, body.name, body.category, body.value, body.currency, body.notes)
    return {"id": aid}


@router.get("/assets/{user_id}")
async def get_assets(user_id: str):
    return q.get_assets(user_id)


@router.patch("/asset/{asset_id}")
async def update_asset(asset_id: str, body: AssetValueIn):
    q.update_asset_value(asset_id, body.value)
    return {"ok": True}


@router.delete("/asset/{asset_id}")
async def delete_asset(asset_id: str):
    q.delete_asset(asset_id)
    return {"ok": True}


@router.post("/debt/{user_id}")
async def add_debt(user_id: str, body: DebtIn):
    did = q.add_debt(user_id, body.name, body.category, body.amount,
                     body.currency, body.interest_rate, body.due_date)
    return {"id": did}


@router.get("/debts/{user_id}")
async def get_debts(user_id: str):
    return q.get_debts(user_id, active_only=False)


@router.patch("/debt/{debt_id}/paid")
async def mark_paid(debt_id: str):
    q.mark_debt_paid(debt_id)
    return {"ok": True}


@router.delete("/debt/{debt_id}")
async def delete_debt(debt_id: str):
    q.delete_debt(debt_id)
    return {"ok": True}


@router.get("/summary/{user_id}")
async def summary(user_id: str):
    assets = q.get_assets(user_id)
    debts = q.get_debts(user_id, active_only=True)

    # Each currency on its own: 1000 USD and 1000 UAH are not 2000 of anything
    totals: dict[str, dict] = {}
    for kind, records, field in (("total_assets", assets, "value"), ("total_debts", debts, "amount")):
        for record in records:
            of_currency = totals.setdefault(record["currency"], {"total_assets": 0, "total_debts": 0})
            of_currency[kind] += record[field]
    return {
        "asset_count": len(assets),
        "debt_count": len(debts),
        "by_currency": [
            {
                "currency": currency,
                "total_assets": round(t["total_assets"], 2),
                "total_debts": round(t["total_debts"], 2),
                "net_worth": round(t["total_assets"] - t["total_debts"], 2),
            }
            for currency, t in totals.items()
        ],
    }
