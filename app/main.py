"""Web-Schnittstelle und Zeitplan."""
import asyncio
import contextlib
import logging
import re
import time
from datetime import date
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import assets, auth, bank, config, dates, db, engine, goals, logos, importer, quotes, review, spending, texts, traderepublic, valuation, xray

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("app")
STATIC = Path(__file__).parent / "static"
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; "
       "connect-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


def _extras() -> None:
    for step in (spending.sort_unknown, xray.refresh, logos.refresh, dates.refresh, valuation.refresh, review.refresh):
        step()


def _update(user: int) -> None:
    with db.as_user(user):
        engine.sync()
        bank.refresh()
        _extras()


# Bei strenger Verschlüsselung läuft im Hintergrund nichts, darum kommt alles beim Öffnen der App dran.
_opened = db.PerUser(dict)


def _update_on_open() -> None:
    last = _opened()
    if last.get("ts", 0) > time.time() - config.SYNC_MINUTES * 60:
        return
    last["ts"] = time.time()
    _extras()
    db.backup_user()


async def _lock_loop():
    while True:
        await asyncio.sleep(60)
        try:
            await asyncio.to_thread(db.lock_idle)
        except Exception:
            log.exception("Sperren fehlgeschlagen")


async def _loop():
    while True:
        # Ein Fehler bei einem Nutzer hält die anderen nicht auf.
        for job, args in [*((_update, (user,)) for user in db.users() if not db.strict(user)), (db.backup, ())]:
            try:
                await asyncio.to_thread(job, *args)
            except Exception:
                log.exception("Abgleich fehlgeschlagen")
        await asyncio.sleep(config.SYNC_MINUTES * 60)


@contextlib.asynccontextmanager
async def lifespan(_: FastAPI):
    db.init()
    tasks = [asyncio.create_task(_loop()), asyncio.create_task(_lock_loop())]
    yield
    for task in tasks:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def guard(request: Request, call_next):
    # Schreibende Anfragen müssen von der eigenen Seite kommen.
    if request.method not in ("GET", "HEAD") and request.headers.get("origin") != config.ORIGIN:
        response = JSONResponse({"detail": "Anfrage abgelehnt."}, 403)
    elif int(request.headers.get("content-length") or 0) > 5_000_000:
        response = JSONResponse({"detail": "Die Datei ist zu groß."}, 413)
    else:
        response = await call_next(request)
    h = response.headers
    h["Content-Security-Policy"] = CSP
    h["X-Content-Type-Options"] = "nosniff"
    h["Referrer-Policy"] = "no-referrer"
    h["X-Robots-Tag"] = "noindex, nofollow"
    h["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    h["Cache-Control"] = "no-store" if request.url.path.startswith("/api/") else "no-cache"
    return response


class Invite(BaseModel):
    name: str = Field("", max_length=40)
    user: int | None = None


class Password(BaseModel):
    flow: str = Field(max_length=100)
    password: str = Field(max_length=200)


class Privacy(BaseModel):
    strict: bool
    password: str = Field("", max_length=200)


class Text(BaseModel):
    code: str = Field(max_length=200)


class Passkey(BaseModel):
    flow: str = Field(max_length=100)
    credential: dict
    name: str = Field("Passkey", max_length=60)
    code: str = Field("", max_length=40)


class Code(BaseModel):
    flow: str = Field(max_length=100)
    code: str = Field(max_length=40)


class Connect(BaseModel):
    phone: str = Field(max_length=30)
    pin: str = Field(max_length=12)


class Asset(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    category: str
    details: str = Field("", max_length=600)
    bought: date
    price: float = Field(gt=0, lt=1e8)


class Category(BaseModel):
    category: str
    everywhere: bool = False


class Cash(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    amount: float = Field(gt=-1e7, lt=1e7)
    category: str
    day: date


class Budget(BaseModel):
    limit: float | None = Field(None, gt=0, lt=1e7)


class CashValue(BaseModel):
    value: float | None = Field(None, ge=0, lt=1e7)


class BankApp(BaseModel):
    id: str = Field(min_length=10, max_length=100)
    pem: str = Field(max_length=10000)


class BankName(BaseModel):
    name: str = Field(max_length=200)


class BankFinish(BaseModel):
    code: str = Field(max_length=2000)
    state: str = Field(max_length=200)


class Goal(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    target: float = Field(gt=0, lt=1e8)
    source: str
    saved: float = Field(0, ge=0, lt=1e8)
    monthly: float = Field(0, ge=0, lt=1e6)
    rate: float = Field(0, ge=0, le=15)
    due: date | None = None


class Switch(BaseModel):
    on: bool


class Language(BaseModel):
    lang: Literal[*texts.LANGUAGES]


class Value(BaseModel):
    value: float = Field(ge=0, lt=1e8)


# --- Anmeldung -------------------------------------------------------------------

@app.get("/api/state")
def state(request: Request):
    sess = auth.session(request)
    if not sess:
        return {"setup": auth.is_set_up(), "authed": False, "lang": None}
    with db.as_user(sess["user"]):
        return {"setup": True, "authed": True, "lang": db.get("language"), "welcome": db.get("welcome", False)}


@app.put("/api/language")
def set_language(body: Language, _=Depends(auth.require)):
    db.put("language", body.lang)
    return {"ok": True}


@app.put("/api/welcome")
def welcome(_=Depends(auth.require)):
    """Die geführte Einrichtung der eigenen Zugänge ist abgeschlossen."""
    db.put("welcome", True)
    return {"ok": True}


@app.post("/api/setup/begin")
def setup_begin(body: Text):
    return auth.setup_begin(body.code)


@app.post("/api/setup/finish")
def setup_finish(body: Passkey, response: Response):
    return auth.setup_finish(body.flow, body.credential, body.code, body.name, response)


@app.post("/api/login/begin")
def login_begin():
    return auth.login_begin()


@app.post("/api/login/passkey")
def login_passkey(body: Passkey):
    return auth.login_passkey(body.flow, body.credential)


@app.post("/api/login/code")
def login_code(body: Code, response: Response):
    return auth.login_code(body.flow, body.code, response)


@app.post("/api/login/unlock")
def login_unlock(body: Password, response: Response):
    return auth.login_unlock(body.flow, body.password, response)


@app.get("/api/privacy")
def privacy(sess=Depends(auth.require)):
    return {"strict": db.strict(sess["user"])}


@app.put("/api/privacy")
def set_privacy(body: Privacy, request: Request, sess=Depends(auth.require_recent)):
    return auth.make_strict(request, sess, body.password) if body.strict else auth.make_automatic(request, sess)


@app.post("/api/logout")
def logout(response: Response, sess=Depends(auth.require)):
    db.lock(sess["user"])
    db.login.q("DELETE FROM sessions WHERE hash=?", sess["hash"])
    response.delete_cookie(auth.COOKIE, path="/", secure=True, httponly=True, samesite="strict")
    return {"ok": True}


@app.post("/api/logout/others")
def logout_others(sess=Depends(auth.require)):
    db.login.q("DELETE FROM sessions WHERE user=? AND hash<>?", sess["user"], sess["hash"])
    return {"ok": True}


@app.post("/api/reauth/begin")
def reauth_begin(_=Depends(auth.require)):
    return auth.reauth_begin()


@app.post("/api/reauth/finish")
def reauth_finish(body: Passkey, sess=Depends(auth.require)):
    return auth.reauth_finish(body.flow, body.credential, sess)


@app.get("/api/passkeys")
def passkeys(sess=Depends(auth.require)):
    return [dict(r) for r in db.login.q("SELECT id,name,created FROM passkeys WHERE user=? ORDER BY created", sess["user"])]


@app.post("/api/passkeys/begin")
def passkey_begin(sess=Depends(auth.require_recent)):
    return auth.add_begin(sess["user"])


@app.post("/api/passkeys/finish")
def passkey_finish(body: Passkey, sess=Depends(auth.require_recent)):
    return auth.add_finish(sess["user"], body.flow, body.credential, body.name)


@app.delete("/api/passkeys/{pid}")
def passkey_delete(pid: str, sess=Depends(auth.require_recent)):
    return auth.remove_passkey(sess["user"], pid)


@app.post("/api/recovery")
def recovery(sess=Depends(auth.require_recent)):
    return {"recovery": auth.new_recovery_codes(sess["user"])}


# --- Nutzer, nur für den Besitzer --------------------------------------------------

@app.get("/api/users")
def users(sess=Depends(auth.require)):
    return {"owner": True} | auth.people() if sess["user"] == db.OWNER else {"owner": False}


@app.post("/api/invites")
def invite(body: Invite, _=Depends(auth.require_owner_recent)):
    if body.user is None and not body.name.strip():
        raise HTTPException(400, "Bitte einen Namen eingeben.")
    return {"url": auth.invite(body.name.strip(), body.user), "days": auth.INVITE_DAYS}


@app.delete("/api/invites/{invite_id}")
def invite_delete(invite_id: int, _=Depends(auth.require_owner)):
    db.login.q("DELETE FROM invites WHERE id=?", invite_id)
    return {"ok": True}


@app.delete("/api/users/{user_id}")
def user_delete(user_id: int, _=Depends(auth.require_owner_recent)):
    if user_id == db.OWNER:
        raise HTTPException(400, "Der Besitzer kann nicht gelöscht werden.")
    db.remove_user(user_id)
    return {"ok": True}


# --- Daten -----------------------------------------------------------------------

@app.get("/api/portfolio")
def portfolio(_=Depends(auth.require)):
    return engine.portfolio()


@app.get("/api/history")
def history(span: str = "3M", scope: str = "all", _=Depends(auth.require)):
    if span not in engine.RANGES:
        raise HTTPException(400, "Unbekannter Zeitraum.")
    return engine.history(span, scope == "all")


@app.get("/api/history/{isin}")
def price_history(isin: str, span: str = "1J", _=Depends(auth.require)):
    if span not in engine.RANGES:
        raise HTTPException(400, "Unbekannter Zeitraum.")
    return engine.price_history(isin, span)


@app.get("/api/xray")
def xray_view(_=Depends(auth.require)):
    return xray.analyse(engine.portfolio())


def _visitor(request: Request) -> dict:
    """Caddy hängt die echte Adresse als letzte an, alles davor könnte erfunden sein."""
    ip = request.headers.get("x-forwarded-for", "").split(",")[-1].strip() or request.client.host
    return {"Psu-Ip-Address": ip, "Psu-User-Agent": request.headers.get("user-agent", "")[:300]}


@app.post("/api/refresh")
def refresh(request: Request, sess=Depends(auth.require)):
    engine.sync(config.OPEN_REFRESH_SECONDS, wait=True)
    bank.refresh(_visitor(request))
    if db.strict(sess["user"]):
        db.spawn(_update_on_open)
    return engine.portfolio()


@app.post("/api/import")
def import_file(file: UploadFile = File(), _=Depends(auth.require)):
    try:
        message = importer.run(file.file.read())
    except importer.ImportFailed as e:
        raise HTTPException(400, str(e)) from None
    engine.sync(wait=True)
    dates.refresh()
    xray.refresh()
    return {"message": message}


# --- Rückblicke, Kalender, Sparziele ------------------------------------------------

@app.get("/api/day")
def day_view(date: date | None = None, _=Depends(auth.require)):
    return review.day(date.isoformat() if date else None)


@app.get("/api/calendar")
def calendar_view(_=Depends(auth.require)):
    return dates.calendar()


def _closed_month(month: str) -> str:
    if not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", month) or not (review.first_month() or "9999") <= month <= review.last_month():
        raise HTTPException(404, "Für diesen Monat gibt es keinen Rückblick.")
    return month


@app.get("/api/review")
def review_latest(_=Depends(auth.require)):
    month = review.last_month()
    return review.month(month) if (review.first_month() or "9999") <= month else {"month": None}


@app.get("/api/review/{month}")
def review_view(month: str, _=Depends(auth.require)):
    return review.month(_closed_month(month))


@app.post("/api/review/{month}")
def review_write(month: str, _=Depends(auth.require)):
    try:
        review.start(_closed_month(month))
    except valuation.Unavailable as e:
        raise HTTPException(400, str(e)) from None
    return {"ok": True}


@app.put("/api/review")
def review_auto(body: Switch, _=Depends(auth.require)):
    db.put("review_auto", body.on)
    return {"ok": True}


@app.get("/api/goals")
def goal_list(_=Depends(auth.require)):
    return {"goals": goals.listing(engine.value_now()["value"]), "sources": goals.SOURCES, "rate": engine.saving_rate()}


def _save_goal(goal_id: int | None, body: Goal) -> dict:
    if body.source not in goals.SOURCES:
        raise HTTPException(400, "Unbekannte Quelle.")
    if body.due and body.due.isoformat() <= quotes.vienna_day():
        raise HTTPException(400, "Das Wunschdatum muss in der Zukunft liegen.")
    goals.save(goal_id, body.name.strip(), body.target, body.source, body.saved, body.monthly, body.rate, body.due.isoformat() if body.due else None)
    return {"ok": True}


@app.post("/api/goals")
def goal_add(body: Goal, _=Depends(auth.require)):
    return _save_goal(None, body)


@app.put("/api/goals/{goal_id}")
def goal_edit(goal_id: int, body: Goal, _=Depends(auth.require)):
    return _save_goal(goal_id, body)


@app.delete("/api/goals/{goal_id}")
def goal_delete(goal_id: int, _=Depends(auth.require)):
    goals.remove(goal_id)
    return {"ok": True}


# --- Alltag ----------------------------------------------------------------------

@app.get("/api/spending")
def spending_view(period: str = "month", offset: int = 0, _=Depends(auth.require)):
    if period not in ("week", "month") or not 0 <= offset <= 600:
        raise HTTPException(400, "Unbekannter Zeitraum.")
    return spending.summary(period, offset)


def _category(name: str) -> str:
    if name not in spending.CATEGORIES:
        raise HTTPException(400, "Unbekannte Kategorie.")
    return name


@app.put("/api/tx/{tid}")
def tx_category(tid: str, body: Category, _=Depends(auth.require)):
    spending.set_category(tid, _category(body.category), body.everywhere)
    return {"ok": True}


@app.post("/api/tx")
def tx_add(body: Cash, _=Depends(auth.require)):
    if spending.cash_value() is None:
        spending.set_cash(0)
    spending.add("cash", [{"id": spending.manual_id(), "day": body.day.isoformat(), "amount": body.amount, "name": body.name.strip(), "category": _category(body.category)}])
    return {"ok": True}


@app.delete("/api/tx/{tid}")
def tx_delete(tid: str, _=Depends(auth.require)):
    db.q("DELETE FROM tx WHERE id=? AND account='cash'", tid)
    return {"ok": True}


@app.put("/api/budgets/{category}")
def budget(category: str, body: Budget, _=Depends(auth.require)):
    if _category(category) not in spending.SPENDING:
        raise HTTPException(400, "Dafür gibt es kein Budget.")
    budgets = db.get("budgets", {})
    budgets.pop(category, None)
    db.put("budgets", budgets | ({category: body.limit} if body.limit else {}))
    return {"ok": True}


@app.delete("/api/recurring/{key:path}")
def recurring_hide(key: str, _=Depends(auth.require)):
    db.put("not_recurring", sorted({*db.get("not_recurring", []), key}))
    return {"ok": True}


@app.put("/api/cash")
def cash(body: CashValue, _=Depends(auth.require)):
    spending.set_cash(body.value)
    return {"ok": True}


def _bank(action):
    try:
        return action()
    except bank.BankError as e:
        raise HTTPException(400, str(e)) from None
    except (KeyError, ValueError, TypeError):
        raise HTTPException(502, "Der Kontodienst hat unerwartet geantwortet.") from None


@app.get("/api/bank")
def bank_state(_=Depends(auth.require)):
    links = db.get("bank_links", {})
    return {"ready": db.get("bank_app") is not None, "redirect": bank.redirect_url(),
            "accounts": [a | {"until": links.get(a["id"], {}).get("until")} for a in spending.wallet() if a["id"] != "cash"]}


@app.post("/api/bank/app")
def bank_app(body: BankApp, _=Depends(auth.require_recent)):
    _bank(lambda: bank.save_app(body.id.strip(), body.pem.strip() + "\n"))
    return {"ok": True}


@app.get("/api/bank/list")
def bank_list(_=Depends(auth.require)):
    return _bank(bank.banks)


@app.post("/api/bank/connect")
def bank_connect(body: BankName, _=Depends(auth.require_recent)):
    return {"url": _bank(lambda: bank.connect(body.name))}


@app.post("/api/bank/finish")
def bank_finish(body: BankFinish, _=Depends(auth.require)):
    return {"accounts": _bank(lambda: bank.finish(body.code, body.state))}


@app.delete("/api/bank/{aid}")
def bank_remove(aid: str, _=Depends(auth.require)):
    bank.remove(aid)
    return {"ok": True}


# --- Sachwerte -------------------------------------------------------------------

def _asset(asset_id: int) -> dict:
    found = assets.detail(asset_id)
    if not found:
        raise HTTPException(404, "Diesen Sachwert gibt es nicht mehr.")
    return found


def _save_asset(asset_id: int | None, body: Asset) -> dict:
    if body.category not in assets.CATEGORIES:
        raise HTTPException(400, "Unbekannte Art.")
    if body.bought.isoformat() > quotes.vienna_day():
        raise HTTPException(400, "Das Kaufdatum liegt in der Zukunft.")
    return {"id": assets.save(asset_id, body.name.strip(), body.category, body.details.strip(), body.bought.isoformat(), body.price)}


@app.post("/api/assets")
def asset_add(body: Asset, _=Depends(auth.require)):
    return _save_asset(None, body)


@app.get("/api/assets/{asset_id}")
def asset_view(asset_id: int, _=Depends(auth.require)):
    return _asset(asset_id) | valuation.status(asset_id) | {"ai": valuation.ready()}


@app.put("/api/assets/{asset_id}")
def asset_edit(asset_id: int, body: Asset, _=Depends(auth.require)):
    _asset(asset_id)
    return _save_asset(asset_id, body)


@app.delete("/api/assets/{asset_id}")
def asset_delete(asset_id: int, _=Depends(auth.require)):
    assets.remove(asset_id)
    return {"ok": True}


@app.post("/api/assets/{asset_id}/value")
def asset_value(asset_id: int, body: Value, _=Depends(auth.require)):
    _asset(asset_id)
    assets.set_value(asset_id, body.value, "manual")
    return {"ok": True}


@app.post("/api/assets/{asset_id}/estimate")
def asset_estimate(asset_id: int, _=Depends(auth.require)):
    _asset(asset_id)
    try:
        valuation.start(asset_id)
    except valuation.Unavailable as e:
        raise HTTPException(400, str(e)) from None
    return {"ok": True}


@app.get("/api/ai")
def ai_state(_=Depends(auth.require)):
    return {"ready": valuation.ready(), "review": review.automatic()}


@app.post("/api/ai")
def ai_key(body: Text, _=Depends(auth.require_recent)):
    try:
        valuation.save_key(body.code.strip())
    except valuation.Unavailable as e:
        raise HTTPException(400, str(e)) from None
    return {"ok": True}


@app.delete("/api/ai")
def ai_remove(_=Depends(auth.require)):
    db.delete("ai_key")
    return {"ok": True}


@app.post("/api/tr/connect")
def tr_connect(body: Connect, _=Depends(auth.require_recent)):
    phone = re.sub(r"[\s/()-]", "", body.phone)
    if phone.startswith("00"):
        phone = "+" + phone[2:]
    if not re.fullmatch(r"\+\d{8,15}", phone):
        raise HTTPException(400, "Bitte die Nummer mit Ländervorwahl eingeben, zum Beispiel +43.")
    if not re.fullmatch(r"\d{4}", body.pin):
        raise HTTPException(400, "Die PIN hat vier Ziffern.")
    return _tr(lambda: traderepublic.connect(phone, body.pin))


@app.post("/api/tr/code")
def tr_code(body: Text, _=Depends(auth.require)):
    return _tr(lambda: traderepublic.submit_code(body.code.strip()))


@app.get("/api/tr/status")
def tr_status(_=Depends(auth.require)):
    return traderepublic.pending()


@app.post("/api/tr/disconnect")
def tr_disconnect(_=Depends(auth.require)):
    traderepublic.disconnect()
    db.q("UPDATE accounts SET status='file', message=NULL WHERE id='tr'")
    return {"ok": True}


def _tr(action):
    try:
        return action()
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    except Exception as e:
        log.warning("TR-Verbindung: %s", type(e).__name__)
        raise HTTPException(502, "Trade Republic ist gerade nicht erreichbar.") from None


@app.get("/healthz")
def health():
    db.login.one("SELECT 1")
    return {"ok": True}


@app.get("/")
@app.get("/bank")
def index():
    return FileResponse(STATIC / "index.html")


app.mount("/", StaticFiles(directory=STATIC), name="static")
