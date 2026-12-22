"""Anmeldung: Passkey plus Einmalcode, Einladungen, Sitzungen, Wiederherstellung."""
import base64
import hashlib
import hmac
import json
import secrets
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

from . import config, db

COOKIE = "__Host-monet"
FLOW_SECONDS = 300
INVITE_DAYS = 7
MAX_USERS = 10
MIN_PASSWORD = 12
_flows: dict[str, dict] = {}
_failures: dict[str, list[float]] = {}


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


# --- kurzlebige Vorgänge -------------------------------------------------

def new_flow(kind: str, **data) -> str:
    now = time.time()
    for k in [k for k, f in _flows.items() if f["until"] < now]:
        del _flows[k]
    if len(_flows) > 5000:
        raise HTTPException(429, "Zu viele Anfragen. Bitte kurz warten.")
    fid = secrets.token_urlsafe(24)
    _flows[fid] = {"kind": kind, "until": now + FLOW_SECONDS, **data}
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
            taken = db.login.one("SELECT (SELECT COUNT(*) FROM users) + (SELECT COUNT(*) FROM invites WHERE user IS NULL) n")["n"]
            if taken >= MAX_USERS:
                raise HTTPException(400, "Mehr Nutzer gehen in einer Installation nicht.")
        else:
            row = db.login.one("SELECT name FROM users WHERE id=? AND id<>?", user, db.OWNER)
            if not row:
                raise HTTPException(404, "Diesen Nutzer gibt es nicht mehr.")
            name = row["name"]
        db.login.q("INSERT INTO invites(hash,name,user,until) VALUES(?,?,?,?)", digest(token), name, user, now + INVITE_DAYS * 86400)
    return f"{config.ORIGIN}/#{token}"


def _invited(token: str):
    row = db.login.one("SELECT * FROM invites WHERE hash=? AND until>?", digest(token), int(time.time()))
    if not row:
        raise HTTPException(401, "Diese Einladung ist abgelaufen oder wurde schon verwendet.")
    return row


def setup_begin(code: str) -> dict:
    code, user, name, token = code.strip(), db.OWNER, "", None
    if is_set_up():
        row = _invited(code)
        user, name, token = row["user"], row["name"], code
    else:
        _limit("setup")
        if not config.SETUP_CODE or not hmac.compare_digest(code.encode(), config.SETUP_CODE.encode()):
            _fail("setup")
            raise HTTPException(401, "Der Einrichtungscode stimmt nicht.")
    known = db.login.one("SELECT handle FROM users WHERE id=?", user) if user else None
    handle = known["handle"] if known else secrets.token_urlsafe(16)
    options, challenge = _registration_options(handle, name)
    secret = pyotp.random_base32()
    uri = pyotp.TOTP(secret).provisioning_uri(name=f"{name} ({config.DOMAIN})" if name else config.DOMAIN, issuer_name="Monet")
    return {
        "flow": new_flow("setup", challenge=challenge, secret=secret, user=user, name=name, handle=handle, token=token),
        "options": options, "secret": secret,
        "qr": segno.make(uri).svg_data_uri(scale=5, border=2, dark="#111", light="#fff"),
    }


def setup_finish(fid: str, credential: dict, code: str, name: str, response: Response) -> dict:
    f = take_flow(fid, "setup")
    _limit(f"setup:{fid}")
    step = _totp_step(f["secret"], "".join(c for c in code if c.isdigit()))
    if not step:
        _fail(f"setup:{fid}")
        raise HTTPException(401, "Der Code aus der Authenticator-App stimmt nicht.")
    v = _verify_registration(credential, f["challenge"])
    user = f["user"]
    with db.login.tx():
        # Erst hier zählt es: Code und Einladung gelten genau einmal, auch bei zwei Versuchen gleichzeitig.
        if f["token"] is None:
            if is_set_up():
                raise HTTPException(409, "Die App ist schon eingerichtet.")
        else:
            db.login.q("DELETE FROM invites WHERE id=?", _invited(f["token"])["id"])
        if user is None:
            user = db.login.q("INSERT INTO users(name,handle,key,created) VALUES(?,?,?,?) RETURNING id", f["name"], f["handle"], db.new_key(), int(time.time()))[0]["id"]
        for table in ("passkeys", "sessions", *db.APP_TABLES):
            db.login.q(f"DELETE FROM {table} WHERE user=?", user)
        db.login.q("UPDATE users SET totp=?, totp_last=? WHERE id=?", db.encrypt(f["secret"]), step, user)
        _store_passkey(user, v, name)
        codes = new_recovery_codes(user)
    _flows.pop(fid, None)
    # Bei strenger Verschlüsselung fehlt hier das Datenpasswort, dann folgt die normale Anmeldung.
    if not db.strict(user):
        _start_session(user, response)
    return {"recovery": codes}


def people() -> dict:
    """Für den Besitzer: wer dabei ist und welche Einladungen offen sind. Beträge und Konten stehen hier nie."""
    return {
        "users": [dict(r) for r in db.login.q(
            "SELECT id, name, created, (SELECT MAX(seen) FROM sessions WHERE user=users.id) seen FROM users WHERE id<>? ORDER BY id", db.OWNER)],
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
    f["user"] = _verify_passkey(credential, challenge)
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
        raise HTTPException(401, "Das Datenpasswort stimmt nicht.")
    _flows.pop(fid, None)
    db.unlock(f["user"], key)
    _start_session(f["user"], response, key)
    return {"ok": True}


# --- Strenge Verschlüsselung ---------------------------------------------------

def _from_password(password: str, salt: str) -> Fernet:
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
    if len(password) < MIN_PASSWORD:
        raise HTTPException(400, "Das Datenpasswort braucht mindestens zwölf Zeichen.")
    old, new, rescue, lock = db.decrypt(db.login.one("SELECT key FROM users WHERE id=?", user)["key"]), secrets.token_hex(32), secrets.token_hex(16), {}
    for name, text in (("password", password), ("rescue", rescue)):
        salt = secrets.token_hex(16)
        lock[name] = {"salt": salt, "key": _from_password(text, salt).encrypt(new.encode()).decode()}

    def save():
        db.login.q("UPDATE users SET key=NULL, lock=? WHERE id=?", json.dumps(lock), user)
        _drop_others(sess)
        db.login.q("UPDATE sessions SET key=? WHERE hash=?", token_box(request.cookies[COOKIE]).encrypt(new.encode()).decode(), sess["hash"])
    db.change_key(user, old, new, save)
    return {"rescue": "-".join(rescue[i:i + 4] for i in range(0, 32, 4))}


def make_automatic(request: Request, sess) -> dict:
    user = sess["user"]
    if not db.strict(user):
        raise HTTPException(409, "Das ist schon eingestellt.")
    key, new = session_key(request, sess), secrets.token_hex(32)

    def save():
        db.login.q("UPDATE users SET key=?, lock=NULL WHERE id=?", db.encrypt(new), user)
        _drop_others(sess)
        db.login.q("UPDATE sessions SET key=NULL WHERE hash=?", sess["hash"])
    db.change_key(user, key, new, save)
    return {"rescue": None}


# --- Sitzungen ---------------------------------------------------------------

def _start_session(user: int, response: Response, key: str | None = None) -> None:
    token, now = secrets.token_urlsafe(32), int(time.time())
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
    db.enter(row["user"])
    return row


async def require_recent(request: Request):
    """Für heikle Schritte: Der Passkey muss in den letzten zehn Minuten bestätigt worden sein."""
    row = await require(request)
    if row["strong_at"] < time.time() - config.STEP_UP_SECONDS:
        raise HTTPException(403, "reauth")
    return row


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
