"""Girokonten über Enable Banking (regulierter Kontodienst, nur lesend)."""
import hashlib
import logging
import secrets
import threading
import time
from collections import Counter
from datetime import date, datetime, timedelta, timezone

import jwt
from curl_cffi import requests

from . import config, db, quotes, service, spending, texts

log = logging.getLogger("bank")
API = "https://api.enablebanking.com"
# Ohne den Nutzer erlauben viele Banken nur vier Abfragen am Tag.
BACKGROUND_SECONDS = 6 * 3600
OPEN_SECONDS = 15 * 60
LIST_SECONDS = 24 * 3600
_banks: dict[str, tuple[float, list[dict]]] = {}
_lock = db.PerUser(threading.Lock)


class BankError(Exception):
    """Mit einer Meldung, die direkt angezeigt werden kann."""

    def __init__(self, message: str, status: int = 0, code: str = ""):
        super().__init__(message)
        self.status, self.code = status, code


def redirect_url() -> str:
    return f"{config.ORIGIN}/bank"


def _token(app: dict) -> str:
    now = int(time.time())
    return jwt.encode({"iss": "enablebanking.com", "aud": "api.enablebanking.com", "iat": now, "exp": now + 3600},
                      app["pem"], algorithm="RS256", headers={"kid": app["id"]})


def _call(method: str, path: str, app: dict | None = None, visitor: dict | None = None, **kw) -> dict:
    app = app or db.get_secret("bank_app")
    if not app:
        raise BankError("Die Kontoanbindung ist noch nicht eingerichtet.")
    try:
        r = requests.request(method, API + path, headers={"Authorization": f"Bearer {_token(app)}", **(visitor or {})}, timeout=60, **kw)
    except requests.RequestsError:
        raise BankError("Der Kontodienst ist gerade nicht erreichbar.") from None
    if r.ok:
        return r.json()
    try:
        code = str(r.json().get("error") or "")
    except ValueError:
        code = ""
    log.warning("Enable Banking: %s %s", r.status_code, code)
    raise BankError("Der Kontodienst hat die Anfrage abgelehnt.", r.status_code, code)


def save_app(app_id: str, pem: str) -> None:
    app = {"id": app_id, "pem": pem}
    try:
        _token(app)
    except (ValueError, TypeError, jwt.PyJWTError):
        raise BankError("Diese Schlüsseldatei ist nicht lesbar. Du brauchst die .pem-Datei von Enable Banking.") from None
    try:
        _call("GET", "/application", app)
    except BankError as e:
        if e.status in (401, 403):
            raise BankError("App-ID und Schlüsseldatei passen nicht zusammen.") from None
        raise
    db.put_secret("bank_app", app)


def _all_banks() -> list[dict]:
    """Die Liste ist für alle gleich und ändert sich selten, darum wird sie einen Tag lang behalten."""
    if db.get("bank_app") is None:
        raise BankError("Die Kontoanbindung ist noch nicht eingerichtet.")
    until, found = _banks.get(config.COUNTRY, (0, []))
    if until < time.time():
        found = _call("GET", "/aspsps", params={"country": config.COUNTRY})["aspsps"]
        _banks[config.COUNTRY] = (time.time() + LIST_SECONDS, found)
    return found


def banks() -> list[str]:
    return sorted(b["name"] for b in _all_banks() if "personal" in b.get("psu_types", ["personal"]))


def connect(name: str) -> str:
    found = next((b for b in _all_banks() if b["name"] == name), None)
    if not found:
        raise BankError("Diese Bank gibt es dort nicht.")
    # Eine Stunde Reserve, damit die Bank die Höchstdauer nicht als überschritten ablehnt.
    seconds = min(found.get("maximum_consent_validity") or 90 * 86400, 180 * 86400) - 3600
    until = datetime.now(timezone.utc) + timedelta(seconds=seconds)
    state = secrets.token_urlsafe(24)
    r = _call("POST", "/auth", json={"access": {"valid_until": until.isoformat(timespec="seconds")}, "aspsp": {"name": name, "country": config.COUNTRY},
                                     "state": state, "redirect_url": redirect_url(), "psu_type": "personal", "language": texts.language()})
    if not r["url"].startswith("https://"):
        raise BankError("Der Kontodienst hat eine ungültige Adresse geliefert.")
    db.put("bank_flow", {"state": hashlib.sha256(state.encode()).hexdigest(), "bank": name, "until": int(until.timestamp()), "ts": int(time.time())})
    return r["url"]


def finish(code: str, state: str) -> int:
    """Legt die freigegebenen Konten an. Stand und Umsätze holt danach refresh(), das kann bei manchen Banken Minuten dauern."""
    flow = db.get("bank_flow")
    if not flow or flow["ts"] < time.time() - 3600 or not secrets.compare_digest(flow["state"], hashlib.sha256(state.encode()).hexdigest()):
        raise BankError("Der Vorgang ist abgelaufen. Bitte die Bank noch einmal verbinden.")
    db.delete("bank_flow")
    r = _call("POST", "/sessions", json={"code": code})
    euro = [a for a in r["accounts"] if a.get("uid") and a.get("currency") in ("EUR", "XXX", None)]
    if not euro:
        raise BankError("Die Bank hat kein Euro-Konto freigegeben.")
    with db.tx():
        links = db.get("bank_links", {})
        for a in euro:
            aid = "b" + hashlib.sha256(a["identification_hash"].encode()).hexdigest()[:16]
            name = flow["bank"] + (f" {a['product']}" if a.get("product") and len(euro) > 1 else "")
            db.q("INSERT INTO accounts(id,name,kind,status) VALUES(?,?,'giro','loading') ON CONFLICT(id) DO UPDATE SET name=excluded.name, status='loading', message=NULL", aid, name)
            iban = spending.iban_mark((a.get("account_id") or {}).get("iban") or "")
            links[aid] = {"uid": a["uid"], "session": r["session_id"], "until": flow["until"], "fetched": 0, "iban": iban}
            # Dasselbe Konto kam vorher vielleicht schon als Datei.
            if iban:
                spending.merge(f"csv-{iban}", aid)
        db.put("bank_links", links)
    return len(euro)


def remove(aid: str) -> None:
    links = db.get("bank_links", {})
    link = links.pop(aid, None)
    if link and not any(x["session"] == link["session"] for x in links.values()):
        try:
            _call("DELETE", f"/sessions/{link['session']}")
        except BankError:
            log.warning("Freigabe konnte beim Dienst nicht beendet werden, sie läuft von selbst aus.")
    with db.tx():
        db.put("bank_links", links)
        db.q("DELETE FROM tx WHERE account=?", aid)
        db.q("DELETE FROM accounts WHERE id=? AND kind='giro'", aid)
    spending.pair_transfers()


def due(visitor: dict | None = None) -> list[str]:
    """Konten, deren letzte Abfrage lange genug her ist."""
    if not service.allowed("bank"):
        return []
    wait = OPEN_SECONDS if visitor else BACKGROUND_SECONDS
    return [aid for aid, link in db.get("bank_links", {}).items() if time.time() - link["fetched"] >= wait]


def refresh(visitor: dict | None = None, force: bool = False) -> None:
    """visitor: IP und Browser des Nutzers, wenn er die App gerade offen hat."""
    if not service.allowed("bank"):
        return
    # Sonst fragen zwei offene Geräte dieselbe Bank doppelt.
    with _lock():
        todo = list(db.get("bank_links", {})) if force else due(visitor)
        for aid in todo:
            _update(aid, visitor)


def _update(aid: str, visitor: dict | None) -> None:
    link = db.get("bank_links", {}).get(aid)
    if not link:
        return
    full = False
    try:
        _fetch(aid, link, visitor)
        status, message, full = "live", None, True
    except BankError as e:
        expired = e.status in (401, 403) or "SESSION" in e.code or link["until"] < time.time()
        status = "reauth" if expired else "error"
        message = "Die Freigabe ist abgelaufen. Bitte neu verbinden." if expired else str(e)
    except (KeyError, ValueError, TypeError, IndexError) as e:
        log.warning("Unbekannte Antwort der Bank: %s", type(e).__name__)
        status, message = "error", "Die Bank hat unerwartet geantwortet."
    with db.tx():
        links = db.get("bank_links", {})
        # Inzwischen getrennt oder neu verbunden: Dann gilt dieses Ergebnis nicht mehr.
        if links.get(aid, {}).get("session") != link["session"]:
            return
        db.q("UPDATE accounts SET status=?, message=? WHERE id=?", status, message, aid)
        links[aid]["fetched"] = int(time.time())
        links[aid]["full"] = links[aid].get("full", False) or full
        db.put("bank_links", links)


def leave() -> None:
    """Beendet alle Freigaben, bevor ein Konto gelöscht wird."""
    for aid in db.get("bank_links", {}):
        remove(aid)


def _get(path: str, visitor: dict | None, **kw) -> dict:
    try:
        return _call("GET", path, visitor=visitor, **kw)
    except BankError as e:
        # Manche Banken verlangen weitere Angaben über den Nutzer. Dann lieber ganz ohne.
        if e.status == 422 and visitor:
            return _call("GET", path, **kw)
        raise


def balance(items: list[dict]) -> float:
    """Gebuchter Stand zuerst, denn die Umsätze sind ebenfalls nur die gebuchten."""
    by = {b["balance_type"]: b["balance_amount"] for b in items if b["balance_amount"].get("currency", "EUR") == "EUR"}
    for kind in ("ITBD", "CLBD", "XPCD", "ITAV", "CLAV", *by):
        if kind in by:
            return float(by[kind]["amount"])
    raise ValueError("kein Kontostand")


def _fetch(aid: str, link: dict, visitor: dict | None) -> None:
    amount = balance(_get(f"/accounts/{link['uid']}/balances", visitor)["balances"])
    # Der Stand ist schnell da und soll nicht auf die Umsätze warten.
    db.q("UPDATE accounts SET cash=? WHERE id=?", amount, aid)
    last = db.one("SELECT MAX(day) d FROM tx WHERE account=?", aid)["d"]
    if link.get("full") and last:
        params = {"date_from": (date.fromisoformat(last) - timedelta(days=10)).isoformat()}
    else:
        # Beim ersten Mal so weit zurück, wie die Bank es erlaubt. Ein fester Zeitraum wird von manchen abgelehnt.
        params = {"date_from": (date.fromisoformat(quotes.vienna_day()) - timedelta(days=365)).isoformat(), "strategy": "longest"}
    rows, more = [], None
    for _ in range(100):
        page = _get(f"/accounts/{link['uid']}/transactions", visitor, params=params | ({"continuation_key": more} if more else {}))
        rows += page["transactions"]
        more = page.get("continuation_key")
        if not more:
            break
    if db.get("bank_links", {}).get(aid, {}).get("session") != link["session"]:
        return
    spending.add(aid, parse(rows))
    for other in db.q("SELECT id FROM accounts WHERE id LIKE 'csv-%'"):
        if spending.same_account(spending.bookings(aid), spending.bookings(other["id"])):
            spending.merge(other["id"], aid)
    db.q("UPDATE accounts SET as_of=? WHERE id=?", int(time.time()), aid)


def parse(rows: list[dict]) -> list[dict]:
    out, seen = [], Counter()
    # Manche Banken vergeben dieselbe Nummer mehrmals. Dann taugt sie nicht als Kennzeichen.
    refs = Counter(t.get("entry_reference") for t in rows if t.get("status") in (None, "BOOK"))
    for t in rows:
        if t.get("status") not in (None, "BOOK"):
            continue
        amount = abs(float(t["transaction_amount"]["amount"]))
        if t["credit_debit_indicator"] == "DBIT":
            amount = -amount
        note = " ".join(t.get("remittance_information") or [])
        name = ((t.get("creditor") if amount < 0 else t.get("debtor")) or {}).get("name") or note[:60]
        day = t.get("booking_date") or t.get("value_date") or t["transaction_date"]
        ref = t.get("entry_reference")
        if ref and refs[ref] == 1:
            ref = hashlib.sha256(ref.encode()).hexdigest()[:24]
        else:
            ref = spending.fingerprint(seen, day, amount, name, note)
        out.append({"id": ref, "day": day, "amount": amount, "name": name, "note": note, "mcc": t.get("merchant_category_code") or ""})
    return out
