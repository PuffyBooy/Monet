"""Sparziele. Die Prognose rechnet die Oberfläche, damit sie beim Ändern sofort mitläuft."""
import time

from . import db, spending

SOURCES = {"depot": "Depot und Cash", "all": "Depot, Konten und Bargeld", "wallet": "Konten und Bargeld", "own": "Eigener Betrag"}


def listing(depot: float) -> list[dict]:
    wallet = sum(a["value"] for a in spending.wallet())
    have = {"depot": depot, "wallet": wallet, "all": depot + wallet}
    return [dict(r) | {"have": round(have.get(r["source"], r["saved"]), 2)} for r in db.q("SELECT * FROM goals ORDER BY created, id")]


def save(goal_id: int | None, name: str, target: float, source: str, saved: float, monthly: float, rate: float, due: str | None) -> None:
    if goal_id is None:
        db.q("INSERT INTO goals(name,target,source,saved,monthly,rate,due,created) VALUES(?,?,?,?,?,?,?,?)", name, target, source, saved, monthly, rate, due, int(time.time()))
    else:
        db.q("UPDATE goals SET name=?,target=?,source=?,saved=?,monthly=?,rate=?,due=? WHERE id=?", name, target, source, saved, monthly, rate, due, goal_id)


def remove(goal_id: int) -> None:
    db.q("DELETE FROM goals WHERE id=?", goal_id)
