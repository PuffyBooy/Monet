"""Lesender Zugriff auf Trade Republic über pytr (inoffiziell).

Die PIN wird nur für die Anmeldung verwendet und nie gespeichert. Abgelegt wird allein die
verschlüsselte Sitzung. Bestellfunktionen von pytr werden hier nirgends aufgerufen.
"""
import asyncio
import logging
import secrets
import threading
import time

import requests
from pytr.api import TradeRepublicApi, TradeRepublicError

from . import db, service

log = logging.getLogger("traderepublic")
KINDS = {"stock": "stock", "fund": "etf", "etf": "etf", "crypto": "crypto", "bond": "bond", "derivative": "derivative"}


class SessionExpired(Exception):
    pass


class Client(TradeRepublicApi):
    def __init__(self, phone: str, pin: str = "-"):
        super().__init__(phone_no=phone, pin=pin, locale="de", save_cookies=False, use_v2_login=True)
        # In pytr sind das Klassenattribute und damit zwischen Instanzen geteilt.
        self.subscriptions, self._previous_responses, self._lock = {}, {}, asyncio.Lock()

    def _stable_device_id(self):
        # Der Container bekommt bei jedem Neubau einen neuen Namen, das Gerät soll gleich bleiben.
        device = db.get("tr_device")
        if not device:
            device = secrets.token_hex(64)
            db.put("tr_device", device)
        return device

    def export_cookies(self) -> list[dict]:
        return [{"name": c.name, "value": c.value, "domain": c.domain, "path": c.path,
                 "secure": c.secure, "expires": c.expires} for c in self._websession.cookies]

    def import_cookies(self, cookies: list[dict]) -> None:
        for c in cookies:
            self._websession.cookies.set(**c)


# --- Verbinden -----------------------------------------------------------------

_logins = db.PerUser(dict)  # {"now": laufende Anmeldung}
_pending_lock = db.PerUser(threading.Lock)


def connect(phone: str, pin: str) -> dict:
    """Startet die Anmeldung. Danach bestätigt man in der TR-App oder gibt den Code ein."""
    with _pending_lock():
        p = _logins().get("now")
        if p and p["state"] == "waiting" and p["until"] > time.time():
            raise ValueError("Es läuft schon eine Anmeldung. Bitte in der Trade-Republic-App bestätigen.")
        api = Client(phone, pin)
        try:
            seconds = api.initiate_weblogin()
        except requests.HTTPError as e:
            code = e.response.status_code if e.response is not None else 0
            raise ValueError("Telefonnummer oder PIN stimmt nicht." if code in (400, 401)
                             else "Trade Republic hat die Anmeldung abgelehnt. Bitte später noch einmal versuchen.") from None
        finally:
            api.pin = None
        needs_code = api.weblogin_needs_authenticator
        p = _logins()["now"] = {"api": api, "phone": phone, "until": time.time() + seconds,
                                "state": "code" if needs_code else "waiting", "message": None}
        if not needs_code:
            db.spawn(_finish, p, None)
    return pending()


def submit_code(code: str) -> dict:
    p = _logins().get("now")
    if not p or p["state"] != "code":
        raise ValueError("Es läuft gerade keine Anmeldung.")
    _finish(p, code)
    if p["state"] == "failed" and p["until"] > time.time():
        p["state"] = "code"
    return pending()


def _finish(p: dict, code: str | None) -> None:
    try:
        p["api"].complete_weblogin(code)
        db.put_secret("tr_session", {"phone": p["phone"], "cookies": p["api"].export_cookies()})
        # Der nächste Abgleich soll das Depot gleich holen, auch wenn der letzte gerade erst war.
        db.put("last_sync", 0)
        p.update(state="done", message=None, api=None)
    except TimeoutError:
        p.update(state="failed", message="Die Anmeldung wurde nicht rechtzeitig bestätigt.")
    except Exception as e:
        log.warning("TR-Anmeldung fehlgeschlagen: %s", type(e).__name__)
        p.update(state="failed", message="Trade Republic hat die Anmeldung nicht bestätigt.")


def pending() -> dict:
    p = _logins().get("now")
    if not p:
        return {"state": "none"}
    return {"state": p["state"], "message": p["message"], "seconds": max(0, int(p["until"] - time.time()))}


def connected() -> bool:
    return db.get("tr_session") is not None and service.allowed("tr")


def disconnect() -> None:
    _logins().clear()
    db.delete("tr_session")


# --- Abfragen ------------------------------------------------------------------

def _num(v) -> float | None:
    if isinstance(v, dict):
        v = v.get("value", v.get("amount"))
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


async def _collect(api: Client, subs: dict[str, str], timeout: float) -> dict[str, object]:
    """Wartet auf je eine Antwort. Einzelne Fehler oder Aussetzer lassen den Rest gelten."""
    out, deadline = {}, time.monotonic() + timeout
    while subs and (left := deadline - time.monotonic()) > 0:
        try:
            sid, _, payload = await asyncio.wait_for(api.recv(), left)
        except asyncio.TimeoutError:
            break
        except TradeRepublicError as e:
            subs.pop(getattr(e, "subscription_id", None), None)
            continue
        if sid in subs:
            out[subs.pop(sid)] = payload
            await api.unsubscribe(sid)
    return out


def parse_portfolio(portfolio, cash) -> tuple[list[dict], float]:
    """Bricht ab, wenn die Antwort unbekannt aussieht, statt den Bestand mit nichts zu überschreiben."""
    if not isinstance(portfolio, dict) or not isinstance(portfolio.get("categories"), list):
        raise ValueError("Unbekannte Antwort beim Depot")
    if not isinstance(cash, list) or not cash:
        raise ValueError("Unbekannte Antwort beim Guthaben")
    positions = []
    for cat in portfolio["categories"]:
        for p in cat.get("positions", []):
            isin, qty = p.get("isin") or p.get("instrumentId"), _num(p.get("netSize"))
            if not isin or qty is None:
                raise ValueError("Unbekannte Antwort bei einer Position")
            if qty:
                positions.append({"isin": isin, "qty": qty, "cost": _num(p.get("averageBuyIn")), "name": p.get("name")})
    euro = [_num(c.get("amount")) for c in cash if c.get("currencyId") == "EUR"]
    if not euro or euro[0] is None:
        raise ValueError("Kein Euro-Guthaben in der Antwort")
    return positions, euro[0]


async def _events(api: Client, pages: int) -> list[dict]:
    """Umsätze des Verrechnungskontos, neueste zuerst. Fehlen sie, gelten Depot und Kurse trotzdem."""
    out, after = [], None
    for _ in range(pages):
        page = (await _collect(api, {await api.timeline_transactions(after): "page"}, 10)).get("page")
        if not isinstance(page, dict):
            break
        out += page.get("items") or []
        after = (page.get("cursors") or {}).get("after")
        if not after:
            break
    return out


async def _load(api: Client, extra: list[str], pages: int = 1) -> dict:
    try:
        subs = {await api.compact_portfolio(): "portfolio", await api.cash(): "cash"}
        first = await _collect(api, subs, 15)
        positions, cash = parse_portfolio(first.get("portfolio"), first.get("cash"))
        isins = list(dict.fromkeys([p["isin"] for p in positions] + extra))
        details = await _collect(api, {await api.instrument_details(i): i for i in isins}, 15)
        subs = {}
        for isin, d in details.items():
            if d.get("exchangeIds"):
                subs[await api.ticker(isin, exchange=d["exchangeIds"][0])] = isin
        ticks = await _collect(api, subs, 10)
        events = await _events(api, pages)
        plans = (await _collect(api, {await api.savings_plan_overview(): "plans"}, 10)).get("plans")
    finally:
        await api.close()
    quotes = {}
    for isin, t in ticks.items():
        price, prev = _num((t.get("last") or {}).get("price")), _num((t.get("pre") or {}).get("price"))
        factor = 0.01 if details[isin].get("typeId") == "bond" else 1
        if price:
            when = _num((t.get("last") or {}).get("time"))
            quotes[isin] = {"price": price * factor, "prev": prev * factor if prev else None,
                            "ts": int(when / 1000) if when else None}
    meta = {i: {"name": d.get("shortName"), "kind": KINDS.get(d.get("typeId"), "stock")} for i, d in details.items()}
    return {"positions": positions, "cash": cash, "quotes": quotes, "meta": meta, "events": events, "plans": plans}


def fetch(extra: list[str]) -> dict:
    """Blockierend, im Thread aufrufen."""
    saved = db.get_secret("tr_session")
    if not saved:
        raise SessionExpired
    api = Client(saved["phone"])
    api.import_cookies(saved["cookies"])
    try:
        api.settings()
    except requests.HTTPError as e:
        if e.response is not None and e.response.status_code in (401, 403):
            raise SessionExpired from None
        raise
    # Die Sitzung wird bei jeder Abfrage verlängert, darum sofort neu ablegen.
    if connected():
        db.put_secret("tr_session", {"phone": saved["phone"], "cookies": api.export_cookies()})
    # Beim ersten Mal die ganze Vergangenheit, danach nur die neuesten Seiten.
    known = db.one("SELECT 1 FROM tx WHERE id LIKE 'tr:live-%' LIMIT 1")
    return asyncio.run(_load(api, extra, 2 if known else 60))
