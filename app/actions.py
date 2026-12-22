"""Alles, was man in Monet eintragen kann. Die Oberfläche und der Connector verwenden dieselben Regeln."""
import re
from datetime import date

from fastapi import HTTPException
from pydantic import BaseModel, Field

from . import assets, db, goals, quotes, review, spending


class Asset(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    category: str
    details: str = Field("", max_length=assets.MAX_DETAILS)
    bought: date
    price: float = Field(gt=0, lt=1e8)


class Cash(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    amount: float = Field(gt=-1e7, lt=1e7)
    category: str
    day: date


class Goal(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    target: float = Field(gt=0, lt=1e8)
    source: str
    saved: float = Field(0, ge=0, lt=1e8)
    monthly: float = Field(0, ge=0, lt=1e6)
    rate: float = Field(0, ge=0, le=15)
    due: date | None = None


def category(name: str) -> str:
    if name not in spending.CATEGORIES:
        raise HTTPException(400, "Unbekannte Kategorie.")
    return name


def add_cash(body: Cash) -> str:
    row = {"id": spending.manual_id(), "day": body.day.isoformat(), "amount": body.amount, "name": body.name.strip(), "category": category(body.category)}
    if spending.cash_value() is None:
        spending.set_cash(0)
    spending.add("cash", [row])
    return f"cash:{row['id']}"


def remove_cash(tid: str) -> bool:
    return bool(db.q("DELETE FROM tx WHERE id=? AND account='cash' RETURNING id", tid))


def set_budget(name: str, limit: float | None) -> None:
    if category(name) not in spending.SPENDING:
        raise HTTPException(400, "Dafür gibt es kein Budget.")
    budgets = db.get("budgets", {})
    budgets.pop(name, None)
    db.put("budgets", budgets | ({name: limit} if limit else {}))


def save_goal(goal_id: int | None, body: Goal) -> None:
    if body.source not in goals.SOURCES:
        raise HTTPException(400, "Unbekannte Quelle.")
    if body.due and body.due.isoformat() <= quotes.vienna_day():
        raise HTTPException(400, "Das Wunschdatum muss in der Zukunft liegen.")
    goals.save(goal_id, body.name.strip(), body.target, body.source, body.saved, body.monthly, body.rate, body.due.isoformat() if body.due else None)


def asset(asset_id: int) -> dict:
    found = assets.detail(asset_id)
    if not found:
        raise HTTPException(404, "Diesen Sachwert gibt es nicht mehr.")
    return found


def save_asset(asset_id: int | None, body: Asset) -> int:
    if asset_id is not None:
        asset(asset_id)
    if body.category not in assets.CATEGORIES:
        raise HTTPException(400, "Unbekannte Art.")
    if body.bought.isoformat() > quotes.vienna_day():
        raise HTTPException(400, "Das Kaufdatum liegt in der Zukunft.")
    return assets.save(asset_id, body.name.strip(), body.category, body.details.strip(), body.bought.isoformat(), body.price)


def closed_month(month: str) -> str:
    if not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", month) or not (review.first_month() or "9999") <= month <= review.last_month():
        raise HTTPException(404, "Für diesen Monat gibt es keinen Rückblick.")
    return month
