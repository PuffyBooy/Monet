"""Kalender: Dividenden, aus früheren Ausschüttungen geschätzt, und die nächsten Sparpläne."""
import logging
from collections import defaultdict
from datetime import date, timedelta

from . import db, quotes

log = logging.getLogger("dates")
# So lange nach dem Ex-Tag kann die Auszahlung noch ausstehen.
PENDING_DAYS = 28
STEP = {"weekly": 7, "biweekly": 14, "twoPerMonth": 14, "monthly": 1, "quarterly": 3}
LABEL = {"weekly": "wöchentlich", "biweekly": "alle zwei Wochen", "twoPerMonth": "zweimal im Monat", "monthly": "monatlich", "quarterly": "vierteljährlich"}


# --- Bestand an einem Tag --------------------------------------------------------

def quantity():
    """(ISIN, Tag) -> Stück am Ende dieses Tages. Vor der ersten Messung aus den Käufen zurückgerechnet."""
    held, first = defaultdict(dict), {}
    for r in db.q("SELECT * FROM held ORDER BY day"):
        held[r["day"]][r["isin"]] = r["qty"]
    days = sorted(held)
    trades = db.q("SELECT day, isin, qty FROM trades")
    if not days:
        first = {r["isin"]: r["q"] for r in db.q("SELECT isin, SUM(qty) q FROM positions GROUP BY isin")}

    def at(isin: str, day: str) -> float:
        past = [d for d in days if d <= day]
        if past:
            return held[past[-1]].get(isin, 0.0)
        start = held[days[0]].get(isin, 0.0) if days else first.get(isin, 0.0)
        return max(0.0, start - sum(t["qty"] for t in trades if t["isin"] == isin and t["day"] > day))
    return at


# --- Dividenden ------------------------------------------------------------------

def refresh() -> None:
    """Einmal am Tag je Titel, Krypto zahlt nichts aus."""
    today, done = quotes.vienna_day(), db.get("dividend_days", {})
    rows = db.q("SELECT DISTINCT i.isin, i.symbol FROM positions JOIN instruments i USING(isin) WHERE i.symbol IS NOT NULL AND i.kind IN ('stock','etf')")
    for r in rows:
        if done.get(r["isin"]) == today:
            continue
        try:
            found = quotes.dividends(r["symbol"])
        except Exception as e:
            log.warning("Keine Dividenden für %s: %s", r["symbol"], type(e).__name__)
            continue
        with db.tx():
            db.q("DELETE FROM dividends WHERE isin=?", r["isin"])
            db.executemany("INSERT INTO dividends VALUES(?,?,?)", [(r["isin"], d, a) for d, a in found.items()])
        done[r["isin"]] = today
        db.put("dividend_days", done)


def _workday(day: date) -> date:
    return day + timedelta(days=max(0, 7 - day.weekday()) if day.weekday() > 4 else 0)


def dividends(today: date) -> list[dict]:
    """Jede Ausschüttung des letzten Jahres wiederholt sich 52 Wochen später, bei regelmäßigen Zahlern mit dem letzten Betrag."""
    at, now, out = quantity(), today.isoformat(), []
    owned = {r["isin"]: r for r in db.q("SELECT i.isin, i.name, SUM(p.qty) qty FROM positions p JOIN instruments i USING(isin) GROUP BY i.isin")}
    paid = defaultdict(list)
    for r in db.q("SELECT day, name FROM tx WHERE name LIKE 'Dividende %' AND amount>0"):
        paid[r["name"].removeprefix("Dividende ").lower()].append(r["day"])
    for isin, p in owned.items():
        past = db.q("SELECT day, amount FROM dividends WHERE isin=? ORDER BY day", isin)
        year = [r for r in past if (today - date.fromisoformat(r["day"])).days < 364]
        for r in year:
            following = date.fromisoformat(r["day"]) + timedelta(days=364)
            each = year[-1]["amount"] if len(year) >= 3 else r["amount"]
            if p["qty"] * each >= .005:
                out.append({"kind": "dividend", "day": _workday(following).isoformat(), "isin": isin, "name": p["name"], "amount": round(p["qty"] * each, 2),
                            "each": each, "qty": p["qty"], "note": "geschätzt"})
        if past:
            last = past[-1]
            ex = date.fromisoformat(last["day"])
            # Wer am Vorabend des Ex-Tags Stücke hatte, bekommt die Dividende.
            qty = at(isin, (ex - timedelta(days=1)).isoformat())
            if 0 <= (today - ex).days <= PENDING_DAYS and qty * last["amount"] >= .005 and not any(d >= last["day"] for d in paid[p["name"].lower()]):
                out.append({"kind": "dividend", "day": now, "ex": last["day"], "isin": isin, "name": p["name"], "amount": round(qty * last["amount"], 2),
                            "each": last["amount"], "qty": qty, "note": "Auszahlung steht bevor"})
    return out


# --- Sparpläne -------------------------------------------------------------------

def save_plans(answer) -> None:
    """Antwort von Trade Republic. Sieht sie unbekannt aus, bleibt der letzte Stand."""
    if not isinstance(answer, dict) or not isinstance(answer.get("savingsPlans"), list):
        return
    out = []
    for p in answer["savingsPlans"]:
        try:
            amount = p["amount"]["value"] if isinstance(p["amount"], dict) else p["amount"]
            if not p.get("paused"):
                out.append({"isin": str(p["instrumentId"]).split(".")[0], "amount": float(amount), "interval": p["interval"],
                            "next": date.fromisoformat(p["nextExecutionDate"][:10]).isoformat()})
        except (KeyError, TypeError, ValueError):
            log.warning("Ein Sparplan war nicht lesbar.")
    db.put("plans", out)


def _month(day: date, n: int, wanted: int) -> date:
    m = day.year * 12 + day.month - 1 + n
    following = date(m // 12, m % 12 + 1, 28)
    return date(following.year, following.month, min(wanted, ((following + timedelta(days=4)).replace(day=1) - timedelta(days=1)).day))


def found_plans(today: date) -> list[dict]:
    """Ohne Verbindung zu Trade Republic: gleicher Betrag, gleicher Titel, gleicher Tag im Monat, mindestens dreimal."""
    groups, out = defaultdict(list), []
    for t in db.q("SELECT isin, day, qty, price FROM trades WHERE account='tr' AND qty>0 ORDER BY day"):
        groups[(t["isin"], round(t["qty"] * t["price"]))].append(date.fromisoformat(t["day"]))
    for (isin, amount), days in groups.items():
        gaps = [(b - a).days for a, b in zip(days, days[1:])]
        if amount < 1 or len(days) < 3 or not all(26 <= g <= 36 for g in gaps[-2:]) or (today - days[-1]).days > 62:
            continue
        # Fällt der Tag auf ein Wochenende, wird später gekauft, der früheste Tag ist also der gewählte.
        wanted, n = min(d.day for d in days[-6:]), 1
        while (following := _month(days[-1], n, wanted)) < today:
            n += 1
        out.append({"isin": isin, "amount": float(amount), "interval": "monthly", "next": following.isoformat(), "wanted": wanted})
    return out


def plans(today: date, until: date) -> list[dict]:
    names = {r["isin"]: r["name"] for r in db.q("SELECT isin, name FROM instruments")}
    live, out = db.get("plans"), []
    for p in live if live is not None else found_plans(today):
        step, first, n = STEP.get(p["interval"]), date.fromisoformat(p["next"]), 0
        while True:
            following = first if not n else _month(first, n * step, p.get("wanted", first.day)) if step < 7 else first + timedelta(days=n * step)
            if following > until:
                break
            if following >= today:
                out.append({"kind": "plan", "day": _workday(following).isoformat(), "isin": p["isin"], "name": names.get(p["isin"], p["isin"]), "amount": p["amount"],
                            "note": LABEL.get(p["interval"], "Sparplan")})
            n += 1
            if not step:
                break
    return out


def calendar(days: int = 365) -> dict:
    today = date.fromisoformat(quotes.vienna_day())
    until = today + timedelta(days=days)
    coming = dividends(today)
    events = [e for e in coming + plans(today, until) if e["day"] <= until.isoformat()]
    events.sort(key=lambda e: (e["day"], -e["amount"]))
    # Von jedem Titel nur der nächste Termin, sonst füllt ein Sparplan die ganze Vorschau.
    nearest = {}
    for e in events:
        nearest.setdefault((e["kind"], e["isin"], "ex" in e, e["amount"] if e["kind"] == "plan" else 0), e)
    return {"today": today.isoformat(), "events": events, "next": list(nearest.values()), "dividends": round(sum(e["amount"] for e in coming), 2),
            "plans_live": db.get("plans") is not None}
