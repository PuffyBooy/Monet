"""Web-Schnittstelle und Zeitplan."""
import asyncio
import contextlib
import logging
import re
import time
from datetime import date
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.routing import Route

from . import actions, admin, analysis, areas, assets, auth, bank, config, connector, cutout, dates, db, depot, engine, errors, extensions, friends, goals, journal, logos, importer, oauth, plugins, quotes, review, service, spending, statement, texts, traderepublic, transfer, valuation, work, xray

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("app")
STATIC = Path(__file__).parent / "static"
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; "
       "connect-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")

APP_PATHS = (oauth.RESOURCE, "/oauth/register", "/oauth/token")


def _extras() -> None:
    for step in (spending.sort_unknown, xray.refresh, logos.refresh, dates.refresh, valuation.refresh, review.refresh, extensions.update, friends.publish):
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
            await asyncio.to_thread(errors.flush)
        except Exception:
            log.exception("Sperren fehlgeschlagen")


async def _loop():
    few = asyncio.Semaphore(4)

    async def run(job, *args):
        # Ein Fehler bei einem Nutzer hält die anderen nicht auf.
        async with few:
            try:
                await asyncio.to_thread(job, *args)
            except Exception:
                log.exception("Abgleich fehlgeschlagen")

    while True:
        await asyncio.gather(*(run(_update, user) for user in db.users() if not db.strict(user) and service.active(user)))
        for job in (service.tidy, journal.tidy, errors.tidy, db.backup):
            await run(job)
        await asyncio.sleep(config.SYNC_MINUTES * 60)


@contextlib.asynccontextmanager
async def lifespan(_: FastAPI):
    errors.watch()
    db.init()
    extensions.init()
    tasks = [asyncio.create_task(_loop()), asyncio.create_task(_lock_loop())]
    async with connector.endpoint.running():
        yield
    for task in tasks:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
    errors.flush()


MAX_BODY = 5_000_000


class BodyLimit:
    """Zählt mit, denn die Länge in der Kopfzeile kann fehlen."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        size = 0

        async def counted():
            nonlocal size
            message = await receive()
            size += len(message.get("body", b""))
            if size > MAX_BODY:
                raise HTTPException(413, "Die Datei ist zu groß.")
            return message
        await self.app(scope, counted if scope["type"] == "http" else receive, send)


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(BodyLimit)


@app.middleware("http")
async def guard(request: Request, call_next):
    # Schreibende Anfragen müssen von der eigenen Seite kommen. Verbundene Apps kommen von außen, aber ohne Cookie und mit eigenem Schlüssel.
    if request.method not in ("GET", "HEAD") and request.url.path not in APP_PATHS and request.headers.get("origin") != config.ORIGIN:
        response = JSONResponse({"detail": "Anfrage abgelehnt."}, 403)
    elif int(request.headers.get("content-length") or 0) > MAX_BODY:
        response = JSONResponse({"detail": "Die Datei ist zu groß."}, 413)
    else:
        response = await call_next(request)
    h = response.headers
    h["Content-Security-Policy"] = CSP
    h["X-Content-Type-Options"] = "nosniff"
    h["Referrer-Policy"] = "no-referrer"
    h["X-Robots-Tag"] = "noindex, nofollow"
    h["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    h["Cache-Control"] = "no-store" if request.url.path.startswith("/api/") or request.url.path in APP_PATHS else "no-cache"
    return response


class Invite(BaseModel):
    name: str = Field("", max_length=40)
    user: int | None = None


class Password(BaseModel):
    flow: str = Field(max_length=100)
    password: str = Field(max_length=200)


class PluginLink(BaseModel):
    url: str = Field(max_length=500)


class PluginChoice(BaseModel):
    id: str | None = Field(None, max_length=40)


class Privacy(BaseModel):
    strict: bool
    password: str = Field("", max_length=200)


class Register(BaseModel):
    code: str = Field("", max_length=200)
    agreed: list[int] = Field([], max_length=10)
    data: bool = False


class Setup(BaseModel):
    flow: str = Field(max_length=100)
    credential: dict
    name: str = Field("Passkey", max_length=60)
    code: str = Field("", max_length=40)
    password: str = Field("", max_length=200)
    automatic: bool = False


class Service(BaseModel):
    mode: Literal[*service.MODES] | None = None
    limit: int | None = Field(None, ge=0, le=service.MAX_OPEN)
    off: list[Literal[*service.FEATURES]] | None = None


class DepotName(BaseModel):
    name: str = Field(max_length=60)


class Holding(BaseModel):
    qty: float = Field(gt=0, lt=1e9, allow_inf_nan=False)
    cost: float | None = Field(None, gt=0, lt=1e9, allow_inf_nan=False)
    name: str = Field("", max_length=80)
    day: date | None = Field(None, ge=date(1970, 1, 1))


class Switch(BaseModel):
    on: bool


class Areas(BaseModel):
    on: list[Literal[*areas.ALL]] = Field(max_length=len(areas.ALL))


Show = Annotated[list[Literal[*friends.SHOW]], Field(max_length=len(friends.SHOW))]


class Me(BaseModel):
    name: str = Field(max_length=24)
    picture: Literal[*friends.FIGURES]


class Share(BaseModel):
    show: Show


class FriendLink(BaseModel):
    code: str = Field(max_length=100)
    show: Show = []


class Allow(BaseModel):
    features: list[Literal[*service.FEATURES]] = Field(max_length=len(service.FEATURES))


class Document(BaseModel):
    de: str = Field("", max_length=60_000)
    en: str = Field("", max_length=60_000)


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


class Category(BaseModel):
    category: str
    everywhere: bool = False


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


class Switch(BaseModel):
    on: bool


class Language(BaseModel):
    lang: Literal[*texts.LANGUAGES]


class Question(BaseModel):
    text: str = Field(min_length=2, max_length=1000)
    thread: int | None = None


class Value(BaseModel):
    value: float = Field(ge=0, lt=1e8)


# --- Anmeldung -------------------------------------------------------------------

@app.get("/api/state")
def state(request: Request):
    sess = auth.session(request)
    if not sess:
        return {"setup": auth.is_set_up(), "authed": False, "lang": None, "mode": service.settings()["mode"], "documents": service.outline()}
    with db.as_user(sess["user"]):
        return {"setup": True, "authed": True, "lang": db.get("language"), "welcome": db.get("welcome", False), "off": service.off(sess["user"]), "owner": sess["user"] == db.OWNER,
                "documents": service.outline(), "confirm": service.pending(sess["user"])}


@app.put("/api/language")
def set_language(body: Language, _=Depends(auth.require)):
    db.put("language", body.lang)
    return {"ok": True}


@app.put("/api/welcome")
def welcome(_=Depends(auth.require)):
    """Die geführte Einrichtung der eigenen Zugänge ist abgeschlossen."""
    db.put("welcome", True)
    return {"ok": True}


@app.put("/api/areas")
def set_areas(body: Areas, _=Depends(auth.require)):
    areas.choose(body.on)
    friends.publish()  # Ohne den Bereich verschwinden auch die Werte bei den Freunden.
    return {"ok": True}


@app.post("/api/setup/begin")
def setup_begin(body: Register, request: Request):
    auth.slow_down("setup", auth.address(request), 20, 900)
    return auth.setup_begin(body.code, body.agreed, body.data)


@app.post("/api/register/begin")
def register_begin(body: Register, request: Request):
    auth.slow_down("setup", auth.address(request), 20, 900)
    return auth.register_begin(body.code, body.agreed, body.data)


@app.post("/api/setup/finish")
def setup_finish(body: Setup, response: Response):
    return auth.setup_finish(body.flow, body.credential, body.code, body.name, body.password, body.automatic, response)


@app.post("/api/login/begin")
def login_begin(request: Request):
    auth.slow_down("login", auth.address(request), 60, 900)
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
    url = auth.invite(body.name.strip(), body.user)
    journal.note("link", body.user) if body.user else journal.note("invited", db.OWNER)
    return {"url": url, "days": auth.INVITE_DAYS}


@app.delete("/api/invites/{invite_id}")
def invite_delete(invite_id: int, _=Depends(auth.require_owner)):
    db.login.q("DELETE FROM invites WHERE id=?", invite_id)
    return {"ok": True}


@app.put("/api/users/{user_id}/allow")
def user_allow(user_id: int, body: Allow, _=Depends(auth.require_owner_recent)):
    """Schaltet einzelne Anbindungen für einen Nutzer frei, die für alle anderen aus sind."""
    if user_id not in db.users():
        raise HTTPException(404, "Diesen Nutzer gibt es nicht mehr.")
    service.allow(user_id, body.features)
    journal.note("allowed", user_id, ",".join(sorted(set(body.features))))
    return {"ok": True}


@app.put("/api/users/{user_id}/blocked")
def user_block(user_id: int, body: Switch, _=Depends(auth.require_owner_recent)):
    service.block(user_id, body.on)
    return {"ok": True}


@app.delete("/api/users/{user_id}")
def user_delete(user_id: int, _=Depends(auth.require_owner_recent)):
    if user_id == db.OWNER:
        raise HTTPException(400, "Der Besitzer kann nicht gelöscht werden.")
    if user_id in db.users():
        db.remove_user(user_id)
        journal.note("deleted", db.OWNER, str(user_id))
    return {"ok": True}


# --- Betrieb für andere ---------------------------------------------------------------

@app.get("/api/service")
def service_view(_=Depends(auth.require_owner)):
    return service.overview()


@app.put("/api/service")
def service_change(body: Service, _=Depends(auth.require_owner_recent)):
    new = service.configure(body.model_dump(exclude_none=True))
    if body.mode:
        journal.note("mode", db.OWNER, body.mode)
    return new


@app.post("/api/service/code")
def service_code(_=Depends(auth.require_owner_recent)):
    """Ein neuer Registrierungscode, der alte gilt nicht mehr."""
    new = service.configure({"code": ""})
    journal.note("code", db.OWNER)
    return new


@app.put("/api/service/documents/{kind}")
def document_save(kind: str, body: Document, _=Depends(auth.require_owner_recent)):
    new = service.publish(kind, body.de, body.en)
    journal.note("text", db.OWNER, kind)
    return new


@app.get("/api/documents/{kind}")
def document(kind: str):
    """Ohne Anmeldung lesbar, denn man liest ihn vor der Registrierung."""
    if found := service.documents().get(kind):
        return found
    raise HTTPException(404, "Diesen Text gibt es nicht.")


@app.post("/api/consent")
def consent(body: Register, sess=Depends(auth.require)):
    service.record(sess["user"], service.check_agreed(body.agreed, body.data, service.pending(sess["user"])))
    return {"ok": True}


# --- Verwaltung, nur für den Besitzer --------------------------------------------------

@app.get("/api/admin")
def admin_view(_=Depends(auth.require_owner)):
    return admin.overview()


@app.delete("/api/admin/errors")
def admin_clear(_=Depends(auth.require_owner)):
    errors.clear()
    return {"ok": True}


# --- Eigenes Konto ------------------------------------------------------------------

@app.get("/api/export")
def export(sess=Depends(auth.require_recent)):
    return transfer.export(sess["user"])


@app.delete("/api/account")
def account_delete(response: Response, sess=Depends(auth.require_recent)):
    if sess["user"] == db.OWNER:
        raise HTTPException(400, "Der Besitzer kann nicht gelöscht werden.")
    bank.leave()
    db.remove_user(sess["user"])
    journal.note("left", db.OWNER, str(sess["user"]))
    response.delete_cookie(auth.COOKIE, path="/", secure=True, httponly=True, samesite="strict")
    return {"ok": True}


# --- Verbundene Apps ----------------------------------------------------------------

@app.get("/api/apps")
def apps(sess=Depends(auth.require)):
    return {"url": oauth.resource(), "apps": oauth.listing(sess["user"])}


@app.post("/api/apps/check")
def app_check(body: oauth.Ask, sess=Depends(auth.needs("apps"))):
    return oauth.check(body) | {"strict": db.strict(sess["user"])}


@app.post("/api/apps/deny")
def app_deny(body: oauth.Ask, _=Depends(auth.require)):
    return oauth.deny(body)


@app.post("/api/apps/allow")
def app_allow(body: oauth.Allow, request: Request, sess=Depends(auth.needs("apps", recent=True))):
    return oauth.allow(body, request, sess)


@app.delete("/api/apps/{app_id}")
def app_remove(app_id: int, sess=Depends(auth.require)):
    oauth.remove(sess["user"], app_id)
    return {"ok": True}


@app.get("/.well-known/oauth-protected-resource")
@app.get("/.well-known/oauth-protected-resource/mcp")
def resource_metadata():
    return oauth.resource_metadata()


@app.get("/.well-known/oauth-authorization-server")
def server_metadata():
    return oauth.server_metadata()


@app.exception_handler(oauth.OAuthError)
def oauth_error(_: Request, e: oauth.OAuthError):
    return JSONResponse({"error": str(e)}, 400)


@app.post("/oauth/register", status_code=201)
def app_register(body: dict):
    return oauth.register(body)


@app.post("/oauth/token")
async def app_token(request: Request):
    form = {k: v for k, v in (await request.form()).items() if isinstance(v, str)}
    return await asyncio.to_thread(oauth.token, form)


app.router.routes.append(Route(oauth.RESOURCE, endpoint=connector.endpoint))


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
    return {"Psu-Ip-Address": auth.address(request), "Psu-User-Agent": request.headers.get("user-agent", "")[:300]}


@app.post("/api/refresh")
def refresh(request: Request, sess=Depends(auth.require)):
    engine.sync(config.OPEN_REFRESH_SECONDS, wait=True)
    visitor = _visitor(request)
    if bank.due(visitor):
        work.start("bank", bank.refresh, visitor)
    if db.strict(sess["user"]):
        db.spawn(_update_on_open)
    return {"running": work.running()}


@app.post("/api/import")
def import_file(file: UploadFile = File(), name: str = Form("", max_length=60), balance: str = Form("", max_length=20), sess=Depends(auth.require)):
    auth.slow_down("import", str(sess["user"]), 30, 3600)
    try:
        message = importer.run(file.file.read(), name, statement.balance(balance))
    except (importer.ImportFailed, statement.Unreadable) as e:
        raise HTTPException(400, str(e)) from None
    work.start("prices", _load_prices)
    return {"message": message, "running": work.running()}


def _load_prices() -> None:
    """Kurse, Dividenden und Fondsinhalte für neue Titel. Das dauert, darum wartet niemand darauf."""
    engine.sync(wait=True)
    dates.refresh()
    xray.refresh()


@app.get("/api/work")
def work_running(_=Depends(auth.require)):
    """Was gerade im Hintergrund läuft."""
    return {"running": work.running()}


# --- Depots ohne Verbindung --------------------------------------------------------

def _depot(action):
    try:
        return action()
    except (depot.Refused, importer.ImportFailed) as e:
        raise HTTPException(400, str(e)) from None


@app.post("/api/depots")
def depot_create(body: DepotName, _=Depends(auth.require)):
    return {"id": _depot(lambda: depot.create(body.name))}


@app.get("/api/depots/{aid}")
def depot_view(aid: str, _=Depends(auth.require)):
    return _depot(lambda: depot.view(aid))


@app.delete("/api/depots/{aid}")
def depot_remove(aid: str, _=Depends(auth.require)):
    _depot(lambda: depot.remove(aid))
    return {"ok": True}


@app.get("/api/titles/{isin}")
def title_view(isin: str, sess=Depends(auth.require)):
    auth.slow_down("title", str(sess["user"]), 60, 60)
    return _depot(lambda: depot.look_up(isin.upper()))


@app.put("/api/depots/{aid}/{isin}")
def depot_save(aid: str, isin: str, body: Holding, _=Depends(auth.require)):
    if body.day and body.day.isoformat() > quotes.vienna_day():
        raise HTTPException(400, "Der Kauftag liegt in der Zukunft.")
    _depot(lambda: depot.save(aid, isin.upper(), body.qty, body.cost, body.name, body.day))
    work.start("prices", _load_prices)
    return {"ok": True}


@app.delete("/api/depots/{aid}/{isin}")
def depot_drop(aid: str, isin: str, _=Depends(auth.require)):
    _depot(lambda: depot.drop(aid, isin.upper()))
    return {"ok": True}


# --- Freunde -----------------------------------------------------------------------

@app.get("/api/friends")
def friends_view(_=Depends(auth.require)):
    return friends.overview()


@app.put("/api/friends/me")
def friends_me(body: Me, sess=Depends(auth.require)):
    friends.set_profile(sess["user"], body.name, body.picture)
    return {"ok": True}


@app.post("/api/friends/link")
def friends_link(body: Share, sess=Depends(auth.require)):
    return friends.invite(sess["user"], body.show)


@app.post("/api/friends/look")
def friends_look(body: FriendLink, sess=Depends(auth.require)):
    return friends.look(sess["user"], body.code)


@app.post("/api/friends/accept")
def friends_accept(body: FriendLink, sess=Depends(auth.require)):
    friends.accept(sess["user"], body.code, body.show)
    return {"ok": True}


@app.put("/api/friends/{friend}")
def friends_share(friend: int, body: Share, sess=Depends(auth.require)):
    friends.share(sess["user"], friend, body.show)
    return {"ok": True}


@app.delete("/api/friends/{friend}")
def friends_remove(friend: int, sess=Depends(auth.require)):
    friends.remove(sess["user"], friend)
    return {"ok": True}


# --- Rückblicke, Kalender, Sparziele ------------------------------------------------

@app.get("/api/day")
def day_view(date: date | None = None, _=Depends(auth.require)):
    return review.day(date.isoformat() if date else None)


@app.get("/api/week")
def week_view(date: date | None = None, _=Depends(auth.require)):
    return review.week(date.isoformat() if date else None)


@app.get("/api/calendar")
def calendar_view(_=Depends(auth.require)):
    return dates.calendar()


@app.get("/api/review")
def review_latest(_=Depends(auth.require)):
    month = review.last_month()
    return review.month(month) if (review.first_month() or "9999") <= month else {"month": None}


@app.get("/api/review/{month}")
def review_view(month: str, _=Depends(auth.require)):
    return review.month(actions.closed_month(month))


@app.post("/api/review/{month}")
def review_write(month: str, _=Depends(auth.require)):
    try:
        review.start(actions.closed_month(month))
    except valuation.Unavailable as e:
        raise HTTPException(400, str(e)) from None
    return {"ok": True}


@app.put("/api/review")
def review_auto(body: Switch, _=Depends(auth.require)):
    db.put("review_auto", body.on)
    return {"ok": True}


def _analysis(action):
    try:
        return action()
    except valuation.Unavailable as e:
        raise HTTPException(400, str(e)) from None


@app.get("/api/analysis")
def analysis_list(_=Depends(auth.require)):
    return analysis.listing()


@app.post("/api/analysis")
def analysis_ask(body: Question, _=Depends(auth.needs("ai"))):
    return {"id": _analysis(lambda: analysis.start(body.text.strip(), body.thread))}


@app.get("/api/analysis/{thread}")
def analysis_view(thread: int, _=Depends(auth.require)):
    if not (found := analysis.view(thread)):
        raise HTTPException(404, "Diese Analyse gibt es nicht mehr.")
    return found


@app.delete("/api/analysis/{thread}")
def analysis_remove(thread: int, _=Depends(auth.require)):
    _analysis(lambda: analysis.remove(thread))
    return {"ok": True}


@app.get("/api/goals")
def goal_list(_=Depends(auth.require)):
    return goals.view(engine.value_now()["value"]) | {"sources": goals.SOURCES, "rate": engine.saving_rate(), "can_cut": cutout.ready()}


@app.post("/api/goals")
def goal_add(body: actions.Goal, _=Depends(auth.require)):
    return {"id": actions.save_goal(None, body)}


@app.put("/api/goals/{goal_id}")
def goal_edit(goal_id: int, body: actions.Goal, _=Depends(auth.require)):
    actions.save_goal(goal_id, body)
    return {"ok": True}


@app.delete("/api/goals/{goal_id}")
def goal_delete(goal_id: int, _=Depends(auth.require)):
    goals.remove(goal_id)
    return {"ok": True}


@app.get("/api/goals/{goal_id}/photo")
def goal_photo(goal_id: int, _=Depends(auth.require)):
    if not (image := goals.photo(goal_id)):
        raise HTTPException(404, "Dieses Foto gibt es nicht mehr.")
    return {"image": image}


@app.post("/api/goals/{goal_id}/photo")
def goal_photo_add(goal_id: int, file: UploadFile = File(), whole: Annotated[bool, Form()] = False, sess=Depends(auth.require)):
    """Freigestellt, wenn das geht. Eine Reise oder eine Wohnung hat keinen einzelnen Gegenstand, dort bleibt das ganze Foto."""
    auth.slow_down("photo", str(sess["user"]), 30, 3600)
    actions.goal(goal_id)
    photo, cut = file.file.read(), not whole and cutout.ready()
    try:
        try:
            picture = cutout.cut(photo) if cut else cutout.keep(photo)
        except cutout.Nothing:
            picture, cut = cutout.keep(photo), False
    except cutout.Unavailable as e:
        raise HTTPException(400, str(e)) from None
    actions.goal(goal_id)
    return goals.set_photo(goal_id, picture, cut)


@app.delete("/api/goals/{goal_id}/photo")
def goal_photo_delete(goal_id: int, _=Depends(auth.require)):
    goals.remove_photo(goal_id)
    return {"ok": True}


# --- Plugins ---------------------------------------------------------------------

def _plugin(action):
    try:
        return action()
    except plugins.Invalid as e:
        raise HTTPException(400, str(e)) from None


@app.get("/api/plugins")
def plugin_list(sess=Depends(auth.require)):
    return {"code": extensions.listing(sess["user"] == db.OWNER), "installed": plugins.installed(), "theme": db.get("theme"), "repo": config.PLUGINS_REPO}


@app.get("/api/plugins/extras")
def plugin_extras(_=Depends(auth.require)):
    """Was die Übersicht von den Plugins braucht."""
    return {"theme": plugins.theme(), "tiles": plugins.tiles() + extensions.tiles()}


@app.get("/api/plugins/all")
def plugin_directory(_=Depends(auth.require)):
    return _plugin(plugins.listing)


@app.post("/api/plugins/check")
def plugin_check(body: dict, _=Depends(auth.require)):
    return _plugin(lambda: plugins.check(body))


@app.post("/api/plugins/link")
def plugin_link(body: PluginLink, _=Depends(auth.require)):
    return _plugin(lambda: plugins.from_link(body.url))


@app.post("/api/plugins")
def plugin_install(body: dict, _=Depends(auth.require)):
    return _plugin(lambda: plugins.install(body))


@app.put("/api/plugins/theme")
def plugin_theme(body: PluginChoice, _=Depends(auth.require)):
    plugins.use_theme(body.id)
    return {"ok": True}


@app.delete("/api/plugins/{plugin_id}")
def plugin_remove(plugin_id: str, _=Depends(auth.require)):
    plugins.remove(plugin_id)
    return {"ok": True}


@app.put("/api/extensions/{extension}")
def extension_switch(extension: str, body: Switch, _=Depends(auth.require)):
    try:
        extensions.switch(extension, body.on)
    except KeyError:
        raise HTTPException(404, "Dieses Plugin gibt es hier nicht.") from None
    return {"ok": True}


@app.get("/api/extensions/{extension}/page.js")
def extension_page(extension: str, _=Depends(auth.require)):
    found = extensions.find(extension)
    if not found or not found.page:
        raise HTTPException(404, "Dieses Plugin gibt es hier nicht.")
    return FileResponse(found.folder / "page.js", media_type="text/javascript")


@app.post("/api/extensions/{extension}/{action}")
def extension_answer(extension: str, action: str, body: dict, _=Depends(auth.require)):
    try:
        return extensions.answer(extension, action, body)
    except KeyError:
        raise HTTPException(404, "Dieses Plugin gibt es hier nicht.") from None
    except ValueError as e:
        raise HTTPException(400, str(e)) from None


# --- Alltag ----------------------------------------------------------------------

@app.get("/api/spending")
def spending_view(period: str = "month", offset: int = 0, _=Depends(auth.require)):
    if period not in ("week", "month") or not 0 <= offset <= 600:
        raise HTTPException(400, "Unbekannter Zeitraum.")
    return spending.summary(period, offset)


@app.put("/api/tx/{tid}")
def tx_category(tid: str, body: Category, _=Depends(auth.require)):
    spending.set_category(tid, actions.category(body.category), body.everywhere)
    return {"ok": True}


@app.post("/api/tx")
def tx_add(body: actions.Cash, _=Depends(auth.require)):
    actions.add_cash(body)
    return {"ok": True}


@app.delete("/api/tx/{tid}")
def tx_delete(tid: str, _=Depends(auth.require)):
    actions.remove_cash(tid)
    return {"ok": True}


@app.put("/api/budgets/{category}")
def budget(category: str, body: Budget, _=Depends(auth.require)):
    actions.set_budget(category, body.limit)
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
def bank_app(body: BankApp, _=Depends(auth.needs("bank", recent=True))):
    _bank(lambda: bank.save_app(body.id.strip(), body.pem.strip() + "\n"))
    return {"ok": True}


@app.get("/api/bank/list")
def bank_list(_=Depends(auth.needs("bank"))):
    return _bank(bank.banks)


@app.post("/api/bank/connect")
def bank_connect(body: BankName, _=Depends(auth.needs("bank", recent=True))):
    return {"url": _bank(lambda: bank.connect(body.name))}


@app.post("/api/bank/finish")
def bank_finish(body: BankFinish, request: Request, _=Depends(auth.needs("bank"))):
    accounts = _bank(lambda: bank.finish(body.code, body.state))
    work.start("bank", bank.refresh, _visitor(request))
    return {"accounts": accounts}


@app.delete("/api/bank/{aid}")
def bank_remove(aid: str, _=Depends(auth.require)):
    bank.remove(aid)
    return {"ok": True}


# --- Sachwerte -------------------------------------------------------------------

@app.post("/api/assets")
def asset_add(body: actions.Asset, _=Depends(auth.require)):
    return {"id": actions.save_asset(None, body)}


@app.get("/api/assets/{asset_id}")
def asset_view(asset_id: int, _=Depends(auth.require)):
    return actions.asset(asset_id) | valuation.status(asset_id) | {"ai": valuation.ready()}


@app.put("/api/assets/{asset_id}")
def asset_edit(asset_id: int, body: actions.Asset, _=Depends(auth.require)):
    return {"id": actions.save_asset(asset_id, body)}


@app.delete("/api/assets/{asset_id}")
def asset_delete(asset_id: int, _=Depends(auth.require)):
    assets.remove(asset_id)
    return {"ok": True}


@app.post("/api/assets/{asset_id}/value")
def asset_value(asset_id: int, body: Value, _=Depends(auth.require)):
    actions.asset(asset_id)
    assets.set_value(asset_id, body.value, "manual")
    return {"ok": True}


class Note(BaseModel):
    note: str = Field("", max_length=400)


@app.post("/api/assets/{asset_id}/estimate")
def asset_estimate(asset_id: int, body: Note, _=Depends(auth.require)):
    actions.asset(asset_id)
    try:
        valuation.start(asset_id, note=" ".join(body.note.split()))
    except valuation.Unavailable as e:
        raise HTTPException(400, str(e)) from None
    return {"ok": True}


@app.get("/api/assets/{asset_id}/photo")
def asset_photo(asset_id: int, _=Depends(auth.require)):
    actions.asset(asset_id)
    if not (image := assets.photo(asset_id)):
        raise HTTPException(404, "Dieses Foto gibt es nicht mehr.")
    return {"image": image}


@app.post("/api/assets/{asset_id}/photo")
def asset_photo_add(asset_id: int, file: UploadFile = File(), sess=Depends(auth.require)):
    auth.slow_down("photo", str(sess["user"]), 30, 3600)
    actions.asset(asset_id)
    try:
        cut = cutout.cut(file.file.read())
    except cutout.Unavailable as e:
        raise HTTPException(400, str(e)) from None
    actions.asset(asset_id)
    return assets.set_photo(asset_id, cut)


@app.delete("/api/assets/{asset_id}/photo")
def asset_photo_delete(asset_id: int, _=Depends(auth.require)):
    assets.remove_photo(asset_id)
    return {"ok": True}


@app.get("/api/ai")
def ai_state(_=Depends(auth.require)):
    return {"ready": valuation.ready(), "review": review.automatic()}


@app.post("/api/ai")
def ai_key(body: Text, _=Depends(auth.needs("ai", recent=True))):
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
def tr_connect(body: Connect, sess=Depends(auth.needs("tr", recent=True))):
    auth.slow_down("tr", str(sess["user"]), 10, 86400)
    phone = re.sub(r"[\s/()-]", "", body.phone)
    if phone.startswith("00"):
        phone = "+" + phone[2:]
    if not re.fullmatch(r"\+\d{8,15}", phone):
        raise HTTPException(400, "Bitte die Nummer mit Ländervorwahl eingeben, zum Beispiel +43.")
    if not re.fullmatch(r"\d{4}", body.pin):
        raise HTTPException(400, "Die PIN hat vier Ziffern.")
    return _tr(lambda: traderepublic.connect(phone, body.pin))


@app.post("/api/tr/code")
def tr_code(body: Text, _=Depends(auth.needs("tr"))):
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


@app.exception_handler(db.sqlite3.OperationalError)
def full(_: Request, e: db.sqlite3.OperationalError):
    if "full" not in str(e):
        raise e
    return JSONResponse({"detail": "Dein Speicherplatz ist voll."}, 507)


@app.get("/healthz")
def health():
    db.login.one("SELECT 1")
    return {"ok": True}


@app.get("/")
@app.get("/bank")
@app.get("/connect")
@app.get("/register")
@app.get("/friends")
@app.get("/privacy")
@app.get("/terms")
@app.get("/imprint")
@app.get("/admin")
def index():
    return FileResponse(STATIC / "index.html")


app.mount("/", StaticFiles(directory=STATIC), name="static")
