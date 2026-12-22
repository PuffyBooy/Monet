"""Anmeldung: Passkey plus Einmalcode, Sitzungen, Wiederherstellung."""
import hashlib
import hmac
import json
import secrets
import time

import pyotp
import segno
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
_flows: dict[str, dict] = {}
_failures: dict[str, list[float]] = {}


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


# --- kurzlebige Vorgänge -------------------------------------------------

def _new_flow(kind: str, **data) -> str:
    now = time.time()
    for k in [k for k, f in _flows.items() if f["until"] < now]:
        del _flows[k]
    if len(_flows) > 5000:
        raise HTTPException(429, "Zu viele Anfragen. Bitte kurz warten.")
    fid = secrets.token_urlsafe(24)
    _flows[fid] = {"kind": kind, "until": now + FLOW_SECONDS, **data}
    return fid


def _flow(fid: str, kind: str) -> dict:
    f = _flows.get(fid)
    if not f or f["kind"] != kind or f["until"] < time.time():
        raise HTTPException(400, "Der Vorgang ist abgelaufen. Bitte neu starten.")
    return f


def _limit(name: str, maximum: int = 8, window: int = 900) -> None:
    now = time.time()
    _failures[name] = [t for t in _failures.get(name, []) if t > now - window]
    if len(_failures[name]) >= maximum:
        raise HTTPException(429, "Zu viele Fehlversuche. Bitte 15 Minuten warten.")


def _fail(name: str) -> None:
    _failures.setdefault(name, []).append(time.time())


# --- Passkeys --------------------------------------------------------------

def is_set_up() -> bool:
    return bool(db.get("ready"))


def _registration_options() -> tuple[dict, bytes]:
    opts = generate_registration_options(
        rp_id=config.DOMAIN, rp_name="Monet", user_name="Monet", user_id=b"owner",
        exclude_credentials=[
            PublicKeyCredentialDescriptor(id=base64url_to_bytes(r["id"])) for r in db.q("SELECT id FROM passkeys")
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


def _store_passkey(v, name: str) -> None:
    db.q("INSERT INTO passkeys VALUES(?,?,?,?,?)", bytes_to_base64url(v.credential_id),
         v.credential_public_key, v.sign_count, (name or "Passkey").strip()[:40], int(time.time()))


def _authentication_options() -> tuple[dict, bytes]:
    opts = generate_authentication_options(
        rp_id=config.DOMAIN, user_verification=UserVerificationRequirement.REQUIRED
    )
    return json.loads(options_to_json(opts)), opts.challenge


def _verify_passkey(credential: dict, challenge: bytes) -> None:
    row = db.one("SELECT * FROM passkeys WHERE id=?", str(credential.get("id", "")))
    try:
        if not row:
            raise ValueError("unbekannt")
        v = verify_authentication_response(
            credential=credential, expected_challenge=challenge, expected_rp_id=config.DOMAIN,
            expected_origin=config.ORIGIN, credential_public_key=row["public_key"],
            credential_current_sign_count=row["sign_count"], require_user_verification=True,
        )
    except Exception:
        raise HTTPException(401, "Dieser Passkey wurde nicht erkannt.") from None
    db.q("UPDATE passkeys SET sign_count=? WHERE id=?", v.new_sign_count, row["id"])


# --- Einmalcode --------------------------------------------------------------

def _totp_step(secret: str, code: str) -> int | None:
    """Zeitfenster, zu dem der Code passt. Eins davor und danach ist erlaubt."""
    totp, now = pyotp.TOTP(secret), int(time.time()) // 30
    for step in (now, now - 1, now + 1):
        if hmac.compare_digest(totp.at(step * 30), code):
            return step
    return None


def _check_second_factor(code: str) -> None:
    _limit("code")
    clean = "".join(c for c in code if c.isalnum()).lower()
    if clean.isdigit() and len(clean) == 6:
        step = _totp_step(db.get_secret("totp"), clean)
        if step and step > db.get("totp_last", 0):
            db.put("totp_last", step)
            return
    elif clean and db.q("DELETE FROM recovery WHERE hash=? RETURNING hash", _hash(clean)):
        return
    _fail("code")
    raise HTTPException(401, "Der Code stimmt nicht oder wurde schon verwendet.")


def new_recovery_codes() -> list[str]:
    codes = [secrets.token_hex(8) for _ in range(8)]
    with db.tx():
        db.q("DELETE FROM recovery")
        for c in codes:
            db.q("INSERT INTO recovery VALUES(?)", _hash(c))
    return ["-".join(c[i:i + 4] for i in range(0, 16, 4)) for c in codes]


# --- Ersteinrichtung ---------------------------------------------------------

def setup_begin(code: str) -> dict:
    if is_set_up():
        raise HTTPException(409, "Die App ist schon eingerichtet.")
    _limit("setup")
    if not config.SETUP_CODE or not hmac.compare_digest(code.strip().encode(), config.SETUP_CODE.encode()):
        _fail("setup")
        raise HTTPException(401, "Der Einrichtungscode stimmt nicht.")
    options, challenge = _registration_options()
    secret = pyotp.random_base32()
    uri = pyotp.TOTP(secret).provisioning_uri(name=config.DOMAIN, issuer_name="Monet")
    return {
        "flow": _new_flow("setup", challenge=challenge, secret=secret),
        "options": options, "secret": secret,
        "qr": segno.make(uri).svg_data_uri(scale=5, border=2, dark="#111", light="#fff"),
    }


def setup_finish(fid: str, credential: dict, code: str, name: str, response: Response) -> dict:
    f = _flow(fid, "setup")
    if is_set_up():
        raise HTTPException(409, "Die App ist schon eingerichtet.")
    _limit("setup")
    step = _totp_step(f["secret"], "".join(c for c in code if c.isdigit()))
    if not step:
        _fail("setup")
        raise HTTPException(401, "Der Code aus der Authenticator-App stimmt nicht.")
    v = _verify_registration(credential, f["challenge"])
    with db.tx():
        db.q("DELETE FROM passkeys")
        _store_passkey(v, name)
        db.put_secret("totp", f["secret"])
        db.put("totp_last", step)
        codes = new_recovery_codes()
        db.put("ready", True)
    _flows.pop(fid, None)
    _start_session(response)
    return {"recovery": codes}


# --- Anmelden --------------------------------------------------------------

def login_begin() -> dict:
    options, challenge = _authentication_options()
    return {"flow": _new_flow("login", challenge=challenge), "options": options}


def login_passkey(fid: str, credential: dict) -> dict:
    f = _flow(fid, "login")
    challenge = f.pop("challenge", None)
    if not challenge:
        raise HTTPException(400, "Der Vorgang ist abgelaufen. Bitte neu starten.")
    _verify_passkey(credential, challenge)
    f["passkey"] = True
    return {"ok": True}


def login_code(fid: str, code: str, response: Response) -> dict:
    f = _flow(fid, "login")
    if not f.get("passkey"):
        raise HTTPException(401, "Zuerst den Passkey bestätigen.")
    _check_second_factor(code)
    _flows.pop(fid, None)
    _start_session(response)
    return {"ok": True}


# --- Sitzungen ---------------------------------------------------------------

def _start_session(response: Response) -> None:
    token, now = secrets.token_urlsafe(32), int(time.time())
    db.q("INSERT INTO sessions VALUES(?,?,?,?)", _hash(token), now, now, now)
    response.set_cookie(COOKIE, token, max_age=config.SESSION_MAX_DAYS * 86400,
                        httponly=True, secure=True, samesite="strict", path="/")


def session(request: Request):
    token, now = request.cookies.get(COOKIE), int(time.time())
    if not token:
        return None
    db.q("DELETE FROM sessions WHERE created<? OR seen<?",
         now - config.SESSION_MAX_DAYS * 86400, now - config.SESSION_IDLE_DAYS * 86400)
    row = db.one("SELECT * FROM sessions WHERE hash=?", _hash(token))
    if row and row["seen"] < now - 60:
        db.q("UPDATE sessions SET seen=? WHERE hash=?", now, row["hash"])
    return row


def require(request: Request):
    row = session(request)
    if not row:
        raise HTTPException(401, "Bitte anmelden.")
    return row


def require_recent(request: Request):
    """Für heikle Schritte: Der Passkey muss in den letzten zehn Minuten bestätigt worden sein."""
    row = require(request)
    if row["strong_at"] < time.time() - config.STEP_UP_SECONDS:
        raise HTTPException(403, "reauth")
    return row


def reauth_begin() -> dict:
    options, challenge = _authentication_options()
    return {"flow": _new_flow("reauth", challenge=challenge), "options": options}


def reauth_finish(fid: str, credential: dict, sess) -> dict:
    f = _flow(fid, "reauth")
    _flows.pop(fid)
    _verify_passkey(credential, f["challenge"])
    db.q("UPDATE sessions SET strong_at=? WHERE hash=?", int(time.time()), sess["hash"])
    return {"ok": True}


def add_begin() -> dict:
    options, challenge = _registration_options()
    return {"flow": _new_flow("add", challenge=challenge), "options": options}


def add_finish(fid: str, credential: dict, name: str) -> dict:
    f = _flow(fid, "add")
    _flows.pop(fid)
    _store_passkey(_verify_registration(credential, f["challenge"]), name)
    return {"ok": True}


def remove_passkey(pid: str) -> dict:
    with db.tx():
        if db.one("SELECT COUNT(*) n FROM passkeys")["n"] < 2:
            raise HTTPException(400, "Der letzte Passkey kann nicht gelöscht werden.")
        db.q("DELETE FROM passkeys WHERE id=?", pid)
    return {"ok": True}
