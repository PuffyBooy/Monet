"""Depots ohne Verbindung: Titel einmal eintragen, die Kurse laufen von selbst mit."""
import re
import time
from datetime import date

from . import db, quotes, spending
from .importer import ISIN, save_instrument

KINDS = {"ETF": "etf", "MUTUALFUND": "etf", "EQUITY": "stock", "CRYPTOCURRENCY": "crypto"}
MAX_DEPOTS = 30


class Refused(ValueError):
    """Mit einer Meldung, die direkt angezeigt werden kann."""


def valid(isin: str) -> bool:
    """Die letzte Ziffer einer ISIN ist eine Prüfziffer, Tippfehler fallen damit auf."""
    # Kryptowährungen haben hier ein eigenes Kürzel ohne Prüfziffer.
    if not ISIN.fullmatch(isin) or isin.startswith("XF000"):
        return isin.startswith("XF000") and len(isin) == 12
    digits = "".join(str(int(c, 36)) for c in isin)[::-1]
    return sum(sum(divmod(int(d) * (1 + n % 2), 10)) for n, d in enumerate(digits)) % 10 == 0


def by_name(name: str) -> str | None:
    """Kennung eines Depots ohne Verbindung mit diesem Namen, damit dasselbe Depot nicht zweimal zählt."""
    return next((a["id"] for a in db.q("SELECT id, name FROM accounts WHERE kind='broker' AND status='file' ORDER BY id")
                 if a["name"].strip().lower() == name.strip().lower()), None)


def create(name: str) -> str:
    name = " ".join(name.split())
    if not name:
        raise Refused("Das Depot braucht einen Namen.")
    if found := by_name(name):
        return found
    if db.one("SELECT COUNT(*) n FROM accounts WHERE kind='broker'")["n"] >= MAX_DEPOTS:
        raise Refused("Mehr Depots gehen nicht.")
    # Der spätere Export von DADAT soll dasselbe Depot treffen.
    aid = "dadat" if name.lower() == "dadat" else "liste-" + (re.sub(r"\W+", "-", name.lower()).strip("-") or "depot")
    if db.one("SELECT 1 FROM accounts WHERE id=?", aid):
        raise Refused("Diesen Namen gibt es schon.")
    db.q("INSERT INTO accounts(id,name,as_of) VALUES(?,?,?)", aid, name[:60], int(time.time()))
    spending.pair_transfers()
    return aid


def _mine(aid: str):
    a = db.one("SELECT id, name, status, cash, as_of FROM accounts WHERE id=? AND kind='broker'", aid)
    if not a:
        raise Refused("Dieses Depot gibt es nicht.")
    if a["status"] != "file":
        raise Refused("Dieses Depot ist verbunden und aktualisiert sich selbst.")
    return a


def view(aid: str) -> dict:
    return dict(_mine(aid)) | {"positions": [dict(r) for r in db.q(
        "SELECT p.isin, i.name, p.qty, p.cost, r.price FROM positions p JOIN instruments i USING(isin) LEFT JOIN prices r USING(isin) WHERE p.account=? ORDER BY i.name", aid)]}


def look_up(isin: str) -> dict:
    """Name und Art zu einer ISIN, damit man sieht, ob man sich vertippt hat."""
    if not valid(isin):
        raise Refused("Diese ISIN stimmt nicht. Sie hat zwölf Zeichen und steht im Depot bei jedem Titel.")
    if known := db.one("SELECT name, kind FROM instruments WHERE isin=?", isin):
        return {"isin": isin, "name": known["name"], "kind": known["kind"]}
    try:
        found = quotes.describe(isin)
    except Exception:
        found = None
    if not found:
        return {"isin": isin, "name": None, "kind": "stock"}
    return {"isin": isin, "name": found["name"], "kind": KINDS.get(found["type"], "stock")}


def save(aid: str, isin: str, qty: float, cost: float | None, name: str = "", day: date | None = None) -> None:
    """Trägt einen Titel ein oder ändert ihn. day ist der Kauftag, damit auch der Verlauf davor stimmt."""
    _mine(aid)
    found = look_up(isin)
    with db.tx():
        save_instrument(isin, name.strip()[:80] or found["name"], found["kind"])
        old = db.one("SELECT qty, cost FROM positions WHERE account=? AND isin=?", aid, isin)
        db.q("INSERT INTO positions VALUES(?,?,?,?) ON CONFLICT(account,isin) DO UPDATE SET qty=excluded.qty, cost=excluded.cost", aid, isin, qty, cost)
        _trade(aid, isin, old, qty, cost, day)
        if day is None:
            _assume(aid, isin, qty, cost)
        db.q("UPDATE accounts SET as_of=? WHERE id=?", int(time.time()), aid)


def _trade(aid: str, isin: str, old, qty: float, cost: float | None, day: date | None) -> None:
    """Hält den Verlauf passend zum Bestand. Ohne Kauftag und ohne frühere Käufe gibt es nichts nachzurechnen."""
    had = db.one("SELECT COUNT(*) n, COALESCE(SUM(qty),0) s FROM trades WHERE account=? AND isin=?", aid, isin)
    if cost is None or (not had["n"] and not day):
        return
    change = qty - had["s"]
    if abs(change) < 1e-9:
        return
    price = cost
    # Beim Nachkauf ist der neue Einstand ein Schnitt. Der Preis des Nachkaufs ergibt sich daraus.
    if change > 0 and had["n"] and old and old["cost"] is not None:
        price = (qty * cost - old["qty"] * old["cost"]) / change
        price = price if price > 0 else cost
    db.q("INSERT INTO trades(account,day,isin,qty,price) VALUES(?,?,?,?,?)", aid, (day or date.fromisoformat(quotes.vienna_day())).isoformat(), isin, change, price)


def _assume(aid: str, isin: str, qty: float, cost: float | None) -> None:
    """Ohne Kauftag gilt der Titel als schon länger im Depot. Das ändert nur etwas, wenn das Depot nicht erst heute dazukam."""
    start = db.get("start", {})
    if aid in start and not db.one("SELECT 1 FROM trades WHERE account=? AND isin=?", aid, isin) and isin not in start[aid]["titles"]:
        start[aid]["titles"][isin] = [qty, cost]
        db.put("start", start)


def _forget(aid: str, isin: str) -> None:
    start = db.get("start", {})
    if start.get(aid, {}).get("titles", {}).pop(isin, None):
        db.put("start", start)


def drop(aid: str, isin: str) -> None:
    _mine(aid)
    with db.tx():
        _forget(aid, isin)
        for table in ("positions", "trades"):
            db.q(f"DELETE FROM {table} WHERE account=? AND isin=?", aid, isin)
        db.q("UPDATE accounts SET as_of=? WHERE id=?", int(time.time()), aid)


def remove(aid: str) -> None:
    _mine(aid)
    if db.one("SELECT 1 FROM tx WHERE account=? LIMIT 1", aid):
        raise Refused("Zu diesem Depot gibt es Umsätze, darum bleibt es.")
    with db.tx():
        for table in ("positions", "trades", "cash_days", "account_days"):
            db.q(f"DELETE FROM {table} WHERE account=?", aid)
        db.q("DELETE FROM accounts WHERE id=?", aid)
    spending.pair_transfers()
