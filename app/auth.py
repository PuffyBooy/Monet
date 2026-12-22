"""Anmeldung: Passkey plus Einmalcode, Einladungen, Registrierung, Sitzungen, Wiederherstellung."""
import base64
import contextlib
import hashlib
import hmac
import ipaddress
import json
import secrets
import threading
import time

import pyotp
import segno
from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException, Request, Response
from webauthn import (
    base64url_to_bytes,
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers import bytes_to_base64url
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from . import areas, config, db, journal, service

COOKIE = "__Host-monet"
FLOW_SECONDS = 300
# Beim Einrichten braucht man Zeit, um ein Passwort zu wählen und eine App zu installieren.
SETUP_SECONDS = 1200
INVITE_DAYS = 7
MAX_USERS = 10
MIN_PASSWORD = 12
_flows: dict[str, dict] = {}
_failures: dict[str, list[float]] = {}
_heavy = threading.Semaphore(2)


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


# --- kurzlebige Vorgänge -------------------------------------------------

def new_flow(kind: str, seconds: int = FLOW_SECONDS, **data) -> str:
    now = time.time()
    for k in [k for k, f in _flows.items() if f["until"] < now]:
        del _flows[k]
    if len(_flows) > 5000:
        raise HTTPException(429, "Zu viele Anfragen. Bitte kurz warten.")
    fid = secrets.token_urlsafe(24)
    _flows[fid] = {"kind": kind, "until": now + seconds, **data}
    return fid


def take_flow(fid: str, kind: str) -> dict:
    f = _flows.get(fid)
    if not f or f["kind"] != kind or f["until"] < time.time():
        raise HTTPException(400, "Der Vorgang ist abgelaufen. Bitte neu starten.")
    return f


def end_flow(fid: str) -> None:
    _flows.pop(fid, None)


def _limit(name: str, maximum: int = 8, window: int = 900) -> None:
    now = time.time()
    _failures[name] = [t for t in _failures.get(name, []) if t > now - window]
    if len(_failures[name]) >= maximum:
        raise HTTPException(429, "Zu viele Fehlversuche. Bitte 15 Minuten warten.")


def address(request: Request) -> str:
    """Caddy hängt die echte Adresse als letzte an, alles davor könnte erfunden sein."""
    return request.headers.get("x-forwarded-for", "").split(",")[-1].strip() or request.client.host


def slow_down(name: str, who: str, maximum: int, window: int) -> None:
    """Zählt jede Anfrage. Bei IPv6 gilt der ganze Anschluss als einer, weil dort jeder sehr viele Adressen hat."""
    if ":" in who:
        with contextlib.suppress(ValueError):
            who = str(ipaddress.ip_network(f"{who}/64", strict=False))
    now, key = time.time(), f"{name}:{who}"
    if len(_failures) > 20_000:
        for k in [k for k, times in list(_failures.items()) if not times or times[-1] < now - 86400]:
            _failures.pop(k, None)
    recent = [t for t in _failures.get(key, []) if t > now - window]
    if len(recent) >= maximum:
        raise HTTPException(429, "Zu viele Anfragen. Bitte kurz warten.")
    _failures[key] = [*recent, now]


def _fail(name: str) -> None:
    _failures.setdefault(name, []).append(time.time())


# --- Passkeys --------------------------------------------------------------

def is_set_up() -> bool:
    """Der Besitzer hat eine Anmeldung. Alle anderen kommen danach über eine Einladung dazu."""
    return db.login.one("SELECT 1 FROM passkeys WHERE user=?", db.OWNER) is not None


def _registration_options(handle: str, name: str, user: int | None = None) -> tuple[dict, bytes]:
    opts = generate_registration_options(
        rp_id=config.DOMAIN, rp_name="Monet", user_name=name or "Monet", user_id=handle.encode(),
        exclude_credentials=[
            PublicKeyCredentialDescriptor(id=base64url_to_bytes(r["id"])) for r in db.login.q("SELECT id FROM passkeys WHERE user=?", user)
        ],
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.REQUIRED, user_verification=UserVerificationRequirement.REQUIRED
        ),
    )
    return json.loads(options_to_json(opts)), opts.challenge


def _verify_registration(credential: dict, challenge: bytes):
    try:
        return verify_registration_response(
            credential=credential, expected_challenge=challenge, expected_rp_id=config.DOMAIN,
            expected_origin=config.ORIGIN, require_user_verification=True,
        )
    except Exception:
        raise HTTPException(400, "Der Passkey konnte nicht geprüft werden.") from None


def _store_passkey(user: int, v, name: str) -> None:
    db.login.q("INSERT INTO passkeys VALUES(?,?,?,?,?,?)", bytes_to_base64url(v.credential_id), user,
               v.credential_public_key, v.sign_count, (name or "Passkey").strip()[:40], int(time.time()))


def _authentication_options() -> tuple[dict, bytes]:
    opts = generate_authentication_options(
        rp_id=config.DOMAIN, user_verification=UserVerificationRequirement.REQUIRED
    )
    return json.loads(options_to_json(opts)), opts.challenge


def _verify_passkey(credential: dict, challenge: bytes, user: int | None = None) -> int:
    """Liefert den Nutzer, dem der Passkey gehört. Ist user angegeben, gilt nur ein Passkey von ihm."""
    row = db.login.one("SELECT * FROM passkeys WHERE id=?", str(credential.get("id", "")))
    try:
        if not row or user not in (None, row["user"]):
            raise ValueError("unbekannt")
        v = verify_authentication_response(
            credential=credential, expected_challenge=challenge, expected_rp_id=config.DOMAIN,
            expected_origin=config.ORIGIN, credential_public_key=row["public_key"],
            credential_current_sign_count=row["sign_count"], require_user_verification=True,
        )
    except Exception:
        raise HTTPException(401, "Dieser Passkey wurde nicht erkannt.") from None
    db.login.q("UPDATE passkeys SET sign_count=? WHERE id=?", v.new_sign_count, row["id"])
    return row["user"]


# --- Einmalcode --------------------------------------------------------------

def _totp_step(secret: str, code: str) -> int | None:
    """Zeitfenster, zu dem der Code passt. Eins davor und danach ist erlaubt."""
    totp, now = pyotp.TOTP(secret), int(time.time()) // 30
    for step in (now, now - 1, now + 1):
        if hmac.compare_digest(totp.at(step * 30), code):
            return step
    return None


def _check_second_factor(user: int, code: str) -> None:
    _limit(f"code:{user}")
    clean = "".join(c for c in code if c.isalnum()).lower()
    if clean.isdigit() and len(clean) == 6:
        step = _totp_step(db.decrypt(db.login.one("SELECT totp FROM users WHERE id=?", user)["totp"]), clean)
        if step and db.login.q("UPDATE users SET totp_last=? WHERE id=? AND totp_last<? RETURNING id", step, user, step):
            return
    elif clean and db.login.q("DELETE FROM recovery WHERE hash=? AND user=? RETURNING hash", digest(clean), user):
        return
    _fail(f"code:{user}")
    journal.note("failed", user)
    raise HTTPException(401, "Der Code stimmt nicht oder wurde schon verwendet.")


def new_recovery_codes(user: int) -> list[str]:
    codes = [secrets.token_hex(8) for _ in range(8)]
    with db.login.tx():
        db.login.q("DELETE FROM recovery WHERE user=?", user)
        for c in codes:
            db.login.q("INSERT INTO recovery VALUES(?,?)", digest(c), user)
    return ["-".join(c[i:i + 4] for i in range(0, 16, 4)) for c in codes]


# --- Einrichten: der Besitzer mit dem Einrichtungscode, alle anderen mit einer Einladung ----------

def invite(name: str, user: int | None = None) -> str:
    """Link für einen neuen Nutzer oder, mit user, für eine neue Anmeldung eines bestehenden."""
    token, now = secrets.token_urlsafe(32), int(time.time())
    with db.login.tx():
        db.login.q("DELETE FROM invites WHERE until<? OR user=?", now, user)
        if user is None:
            taken = db.login.one("SELECT (SELECT COUNT(*) FROM users WHERE open=0) + (SELECT COUNT(*) FROM invites WHERE user IS NULL) n")["n"]
            if taken >= MAX_USERS:
                raise HTTPException(400, "Mehr Nutzer gehen in einer Installation nicht.")
        else:
            row = db.login.one("SELECT name FROM users WHERE id=? AND id<>?", user, db.OWNER)
            if not row:
                raise HTTPException(404, "Diesen Nutzer gibt es nicht mehr.")
            if service.blocked(user):
                raise HTTPException(400, "Entsperre das Konto zuerst.")
            name = row["name"]
        db.login.q("INSERT INTO invites(hash,name,user,until) VALUES(?,?,?,?)", digest(token), name, user, now + INVITE_DAYS * 86400)
    return f"{config.ORIGIN}/#{token}"


def _invited(token: str):
    row = db.login.one("SELECT * FROM invites WHERE hash=? AND until>?", digest(token), int(time.time()))
    if not row:
        raise HTTPException(401, "Diese Einladung ist abgelaufen oder wurde schon verwendet.")
    return row


def setup_begin(code: str, agreed: list[int], data: bool) -> dict:
    code, user, name, token, consent = code.strip(), db.OWNER, "", None, []
    if is_set_up():
        row = _invited(code)
        user, name, token = row["user"], row["name"], code
        consent = service.check_agreed(agreed, data, service.pending(user) if user else None)
    else:
        _limit("setup")
        if not config.SETUP_CODE or not hmac.compare_digest(code.encode(), config.SETUP_CODE.encode()):
            _fail("setup")
            raise HTTPException(401, "Der Einrichtungscode stimmt nicht.")
    return _begin(user, name, consent, token=token)


def register_begin(code: str, agreed: list[int], data: bool) -> dict:
    """Jemand registriert sich selbst, ohne Einladung."""
    service.check_open(code)
    return _begin(None, "", service.check_agreed(agreed, data), code=code)


def _chooses(user: int | None) -> bool:
    """Neue Nutzer und der Besitzer beim ersten Mal wählen, wer den Schlüssel hat. Danach geht das in den Einstellungen."""
    if user is None:
        return True
    if user != db.OWNER or db.strict(user):
        return False
    with db.as_user(user):
        return not db.get("welcome", False)


def _begin(user: int | None, name: str, consent: list, **proof) -> dict:
    known = db.login.one("SELECT handle FROM users WHERE id=?", user) if user else None
    handle = known["handle"] if known else secrets.token_urlsafe(16)
    options, challenge = _registration_options(handle, name)
    secret = pyotp.random_base32()
    uri = pyotp.TOTP(secret).provisioning_uri(name=f"{name} ({config.DOMAIN})" if name else config.DOMAIN, issuer_name="Monet")
    return {
        "flow": new_flow("setup", SETUP_SECONDS, challenge=challenge, secret=secret, user=user, name=name, handle=handle, consent=consent,
                         choose=_chooses(user), **proof),
        "choose": _chooses(user),
        "options": options, "secret": secret,
        "qr": segno.make(uri).svg_data_uri(scale=5, border=2, dark="#111", light="#fff"),
    }


def setup_finish(fid: str, credential: dict, code: str, name: str, password: str, automatic: bool, response: Response) -> dict:
    f = take_flow(fid, "setup")
    if f["choose"] and not automatic:
        _check_password(password)
    _limit(f"setup:{fid}")
    step = _totp_step(f["secret"], "".join(c for c in code if c.isdigit()))
    if not step:
        _fail(f"setup:{fid}")
        raise HTTPException(401, "Der Code aus der Authenticator-App stimmt nicht.")
    v = _verify_registration(credential, f["challenge"])
    user, key, rescue = f["user"], None, None
    if f["choose"] and not automatic:
        key, rescue, lock = _new_lock(password)
    with db.login.tx():
        # Erst hier zählt es: Code und Einladung gelten genau einmal, auch bei zwei Versuchen gleichzeitig.
        if "code" in f:
            service.check_open(f["code"])
        elif f["token"] is None:
            if is_set_up():
                raise HTTPException(409, "Die App ist schon eingerichtet.")
        else:
            db.login.q("DELETE FROM invites WHERE id=?", _invited(f["token"])["id"])
        new = user is None
        if new:
            user = db.login.q("INSERT INTO users(name,handle,key,lock,created,open) VALUES(?,?,?,?,?,?) RETURNING id", f["name"], f["handle"],
                              None if key else db.new_key(), lock if key else None, int(time.time()), "code" in f)[0]["id"]
        for table in ("passkeys", "sessions", *db.APP_TABLES):
            db.login.q(f"DELETE FROM {table} WHERE user=?", user)
        db.login.q("UPDATE users SET totp=?, totp_last=? WHERE id=?", db.encrypt(f["secret"]), step, user)
        _store_passkey(user, v, name)
        codes = new_recovery_codes(user)
        service.record(user, f["consent"])
        if f["choose"] and automatic:
            service.record_automatic(user)
        journal.note("joined" if new else "renewed", user)
    _flows.pop(fid, None)
    if key and user == db.OWNER:
        old = db.decrypt(db.login.one("SELECT key FROM users WHERE id=?", user)["key"])
        db.change_key(user, old, key, lambda: db.login.q("UPDATE users SET key=NULL, lock=? WHERE id=?", lock, user))
    elif key:
        db.unlock(user, key)
    if new:
        with db.as_user(user):
            areas.choose([])
    # Bei strenger Verschlüsselung fehlt hier das Datenpasswort, dann folgt die normale Anmeldung.
    if key or not db.strict(user):
        _start_session(user, response, key)
    return {"recovery": codes, "rescue": rescue}


def people() -> dict:
    """Für den Besitzer: wer dabei ist und welche Einladungen offen sind. Beträge und Konten stehen hier nie."""
    return {
        "users": [dict(r) | {"allow": [f for f in r["allow"].split(",") if f]} for r in db.login.q(
            "SELECT id, name, created, open, allow, blocked, (SELECT MAX(seen) FROM sessions WHERE user=users.id) seen FROM users WHERE id<>? ORDER BY id", db.OWNER)],
        "invites": [dict(r) for r in db.login.q("SELECT id, name, user, until FROM invites WHERE until>? ORDER BY id", int(time.time()))],
    }


# --- Anmelden --------------------------------------------------------------

def login_begin() -> dict:
    options, challenge = _authentication_options()
    return {"flow": new_flow("login", challenge=challenge), "options": options}


def login_passkey(fid: str, credential: dict) -> dict:
    f = take_flow(fid, "login")
    challenge = f.pop("challenge", None)
    if not challenge:
        raise HTTPException(400, "Der Vorgang ist abgelaufen. Bitte neu starten.")
    user = _verify_passkey(credential, challenge)
    _refuse_blocked(user)
    f["user"] = user
    return {"ok": True}


def login_code(fid: str, code: str, response: Response) -> dict:
    f = take_flow(fid, "login")
    if not f.get("user"):
        raise HTTPException(401, "Zuerst den Passkey bestätigen.")
    if not f.get("code"):
        _check_second_factor(f["user"], code)
        f["code"] = True
    if db.strict(f["user"]):
        return {"locked": True}
    _flows.pop(fid, None)
    _start_session(f["user"], response)
    journal.note("login", f["user"])
    return {"locked": False}


def login_unlock(fid: str, password: str, response: Response) -> dict:
    """Letzter Schritt bei strenger Verschlüsselung: Datenpasswort oder Rettungsschlüssel."""
    f = take_flow(fid, "login")
    if not f.get("code"):
        raise HTTPException(401, "Zuerst den Passkey bestätigen.")
    _limit(f"password:{f['user']}")
    key = _open_lock(f["user"], password)
    if not key:
        _fail(f"password:{f['user']}")
        journal.note("failed", f["user"])
        raise HTTPException(401, "Das Datenpasswort stimmt nicht.")
    _flows.pop(fid, None)
    db.unlock(f["user"], key)
    _start_session(f["user"], response, key)
    journal.note("login", f["user"])
    return {"ok": True}


# --- Strenge Verschlüsselung ---------------------------------------------------

def _from_password(password: str, salt: str) -> Fernet:
    # Jede Rechnung braucht 64 MB, darum nie viele gleichzeitig.
    with _heavy:
        raw = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**16, r=8, p=1, maxmem=2**27, dklen=32)
    return Fernet(base64.urlsafe_b64encode(raw))


def token_box(token: str) -> Fernet:
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(b"data:" + token.encode()).digest()))


def _rescue(text: str) -> str:
    return "".join(c for c in text if c.isalnum()).lower()


def _open_lock(user: int, password: str) -> str | None:
    lock = json.loads(db.login.one("SELECT lock FROM users WHERE id=?", user)["lock"])
    for text, part in ((password, lock["password"]), (_rescue(password), lock["rescue"])):
        try:
            return _from_password(text, part["salt"]).decrypt(part["key"].encode()).decode()
        except InvalidToken:
            pass
    return None


def _check_password(password: str) -> None:
    if len(password) < MIN_PASSWORD:
        raise HTTPException(400, "Das Datenpasswort braucht mindestens zwölf Zeichen.")


def _new_lock(password: str) -> tuple[str, str, str]:
    """Neuer Datenschlüssel, der Rettungsschlüssel dazu und beides verpackt für login.db."""
    new, rescue, lock = secrets.token_hex(32), secrets.token_hex(16), {}
    for name, text in (("password", password), ("rescue", rescue)):
        salt = secrets.token_hex(16)
        lock[name] = {"salt": salt, "key": _from_password(text, salt).encrypt(new.encode()).decode()}
    return new, "-".join(rescue[i:i + 4] for i in range(0, 32, 4)), json.dumps(lock)


def session_key(request: Request, sess) -> str | None:
    """Der Datenschlüssel, den dieses Gerät bei strenger Verschlüsselung mitbringt."""
    return token_box(request.cookies[COOKIE]).decrypt(sess["key"].encode()).decode() if sess["key"] else None


def _drop_others(sess) -> None:
    """Nach einem Schlüsselwechsel bleibt nur dieses Gerät. Andere und verbundene Apps haben den alten Schlüssel."""
    db.login.q("DELETE FROM sessions WHERE user=? AND hash<>?", sess["user"], sess["hash"])
    for table in db.APP_TABLES:
        db.login.q(f"DELETE FROM {table} WHERE user=?", sess["user"])


def make_strict(request: Request, sess, password: str) -> dict:
    """Ab jetzt liegt der Schlüssel nur noch verpackt am Server. Andere Geräte müssen sich neu anmelden."""
    user = sess["user"]
    if db.strict(user):
        raise HTTPException(409, "Das ist schon eingestellt.")
    _check_password(password)
    old = db.decrypt(db.login.one("SELECT key FROM users WHERE id=?", user)["key"])
    new, rescue, lock = _new_lock(password)

    def save():
        db.login.q("UPDATE users SET key=NULL, lock=? WHERE id=?", lock, user)
        _drop_others(sess)
        db.login.q("UPDATE sessions SET key=? WHERE hash=?", token_box(request.cookies[COOKIE]).encrypt(new.encode()).decode(), sess["hash"])
    db.change_key(user, old, new, save)
    return {"rescue": rescue}


def make_automatic(request: Request, sess) -> dict:
    user = sess["user"]
    if not db.strict(user):
        raise HTTPException(409, "Das ist schon eingestellt.")
    key, new = session_key(request, sess), secrets.token_hex(32)

    def save():
        db.login.q("UPDATE users SET key=?, lock=NULL WHERE id=?", db.encrypt(new), user)
        service.record_automatic(user)
        _drop_others(sess)
        db.login.q("UPDATE sessions SET key=NULL WHERE hash=?", sess["hash"])
    db.change_key(user, key, new, save)
    return {"rescue": None}


# --- Sitzungen ---------------------------------------------------------------

def _refuse_blocked(user: int) -> None:
    if service.blocked(user):
        raise HTTPException(403, "Dieses Konto ist gesperrt. Wende dich an den Betreiber.")


def _start_session(user: int, response: Response, key: str | None = None) -> None:
    token, now = secrets.token_urlsafe(32), int(time.time())
    with db.login.tx():
        # Gesperrt werden kann auch mitten in der Anmeldung.
        _refuse_blocked(user)
        db.login.q("INSERT INTO sessions VALUES(?,?,?,?,?,?)", digest(token), user, now, now, now,
                   token_box(token).encrypt(key.encode()).decode() if key else None)
    response.set_cookie(COOKIE, token, max_age=config.SESSION_MAX_DAYS * 86400,
                        httponly=True, secure=True, samesite="strict", path="/")


def session(request: Request):
    token, now = request.cookies.get(COOKIE), int(time.time())
    if not token:
        return None
    db.login.q("DELETE FROM sessions WHERE created<? OR seen<?",
               now - config.SESSION_MAX_DAYS * 86400, now - config.SESSION_IDLE_DAYS * 86400)
    row = db.login.one("SELECT * FROM sessions WHERE hash=?", digest(token))
    if row and row["key"]:
        db.unlock(row["user"], token_box(token).decrypt(row["key"].encode()).decode())
    if row and row["seen"] < now - 60:
        db.login.q("UPDATE sessions SET seen=? WHERE hash=?", now, row["hash"])
    return row


async def require(request: Request):
    """Prüft die Anmeldung und wählt den Nutzer für alle Datenzugriffe dieser Anfrage.

    Muss async sein: Nur dann gilt die Wahl auch in der Funktion, die die Anfrage beantwortet.
    """
    row = session(request)
    if not row:
        raise HTTPException(401, "Bitte anmelden.")
    slow_down("user", str(row["user"]), 600, 60)
    db.enter(row["user"])
    return row


async def require_recent(request: Request):
    """Für heikle Schritte: Der Passkey muss in den letzten zehn Minuten bestätigt worden sein."""
    row = await require(request)
    if row["strong_at"] < time.time() - config.STEP_UP_SECONDS:
        raise HTTPException(403, "reauth")
    return row


def needs(feature: str, recent: bool = False):
    """Für Anbindungen, die der Betreiber für Fremde abschalten kann."""
    async def check(request: Request):
        row = await (require_recent if recent else require)(request)
        if not service.allowed(feature):
            raise HTTPException(403, service.OFF)
        return row
    return check


def _only_owner(row):
    if row["user"] != db.OWNER:
        raise HTTPException(403, "Das kann nur der Besitzer der App.")
    return row


async def require_owner(request: Request):
    return _only_owner(await require(request))


async def require_owner_recent(request: Request):
    return _only_owner(await require_recent(request))


def reauth_begin() -> dict:
    options, challenge = _authentication_options()
    return {"flow": new_flow("reauth", challenge=challenge), "options": options}


def reauth_finish(fid: str, credential: dict, sess) -> dict:
    f = take_flow(fid, "reauth")
    _flows.pop(fid)
    _verify_passkey(credential, f["challenge"], sess["user"])
    db.login.q("UPDATE sessions SET strong_at=? WHERE hash=?", int(time.time()), sess["hash"])
    return {"ok": True}


def add_begin(user: int) -> dict:
    row = db.login.one("SELECT handle, name FROM users WHERE id=?", user)
    options, challenge = _registration_options(row["handle"], row["name"], user)
    return {"flow": new_flow("add", challenge=challenge, user=user), "options": options}


def add_finish(user: int, fid: str, credential: dict, name: str) -> dict:
    f = take_flow(fid, "add")
    if f["user"] != user:
        raise HTTPException(400, "Der Vorgang ist abgelaufen. Bitte neu starten.")
    _flows.pop(fid)
    _store_passkey(user, _verify_registration(credential, f["challenge"]), name)
    return {"ok": True}


def remove_passkey(user: int, pid: str) -> dict:
    with db.login.tx():
        if db.login.one("SELECT COUNT(*) n FROM passkeys WHERE user=?", user)["n"] < 2:
            raise HTTPException(400, "Der letzte Passkey kann nicht gelöscht werden.")
        db.login.q("DELETE FROM passkeys WHERE id=? AND user=?", pid, user)
    return {"ok": True}
