"""Alles, was man in Monet eintragen kann. Die Oberfläche und der Connector verwenden dieselben Regeln."""
import re
from datetime import date
from typing import Literal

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


class Step(BaseModel):
    name: str = Field("", max_length=40)
    amount: float = Field(gt=0, lt=1e8)


class Part(BaseModel):
    account: str = Field(min_length=1, max_length=200)
    part: Literal[*goals.PARTS] = "all"
    amount: float | None = Field(None, gt=0, lt=1e8)


class Goal(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    target: float = Field(gt=0, lt=1e8)
    source: str
    saved: float = Field(0, ge=0, lt=1e8)
    monthly: float = Field(0, ge=0, lt=1e6)
    rate: float = Field(0, ge=0, le=15)
    auto: bool | None = None
    due: date | None = None
    steps: list[Step] = Field([], max_length=goals.MAX_STEPS)
    parts: list[Part] = Field([], max_length=100)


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


def save_goal(goal_id: int | None, body: Goal) -> int:
    if body.source not in goals.SOURCES:
        raise HTTPException(400, "Unbekannte Quelle.")
    if body.due and body.due.isoformat() <= quotes.vienna_day():
        raise HTTPException(400, "Das Wunschdatum muss in der Zukunft liegen.")
    if goal_id is not None:
        goal(goal_id)
    if any(s.amount <= body.target for s in body.steps):
        raise HTTPException(400, "Jede weitere Stufe muss über dem Mindestbetrag liegen.")
    parts = [p.model_dump() for p in body.parts] if body.source == "pick" else []
    if body.source == "pick" and not parts and not body.saved:
        raise HTTPException(400, "Wähle mindestens ein Konto aus.")
    if len({p["account"] for p in parts}) < len(parts) or any(p["part"] == "amount" and not p["amount"] for p in parts):
        raise HTTPException(400, "Die Auswahl der Konten stimmt nicht.")
    return goals.save(goal_id, body.name.strip(), body.target, body.source, body.saved, body.monthly, body.rate, body.due.isoformat() if body.due else None,
                      [{"name": s.name.strip(), "amount": s.amount} for s in body.steps], parts, body.auto)


def goal(goal_id: int) -> None:
    if not goals.exists(goal_id):
        raise HTTPException(404, "Dieses Sparziel gibt es nicht.")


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
