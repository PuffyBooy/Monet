"""Anmeldung für andere Apps wie Claude: OAuth 2.1 mit PKCE, wie es die MCP-Spezifikation vorschreibt.

Eine App bekommt nie Passkey, Code oder Datenpasswort. Der Nutzer meldet sich hier in Monet an, wählt, was die App darf,
und die App erhält eigene Schlüssel, die nur für /mcp gelten. In login.db stehen davon nur Prüfsummen.
"""
import base64
import hashlib
import hmac
import secrets
import time
from urllib.parse import urlencode, urlsplit

from cryptography.fernet import InvalidToken
from fastapi import HTTPException, Request
from pydantic import BaseModel, Field

from . import auth, config, db, service

RESOURCE = "/mcp"
ACCESS_SECONDS = 3600
REFRESH_DAYS = 90
# So lange gilt ein schon verwendeter Schlüssel weiter, falls die Antwort unterwegs verloren ging.
GRACE_SECONDS = 60
LOOPBACK = ("localhost", "127.0.0.1", "::1")


class OAuthError(Exception):
    """Fehler für die App, nicht für den Menschen. Die Codes gibt der Standard vor."""


class Ask(BaseModel):
    """Womit die App den Nutzer hierher schickt."""
    client_id: str = Field(max_length=4000)
    redirect_uri: str = Field(max_length=2000)
    response_type: str = Field("", max_length=20)
    code_challenge: str = Field("", max_length=128)
    code_challenge_method: str = Field("", max_length=10)
    scope: str = Field("", max_length=500)
    state: str = Field("", max_length=4000)
    resource: str = Field("", max_length=500)


class Allow(Ask):
    write: bool


def resource() -> str:
    return config.ORIGIN + RESOURCE


def resource_metadata() -> dict:
    return {"resource": resource(), "authorization_servers": [config.ORIGIN], "scopes_supported": ["read", "write"],
            "bearer_methods_supported": ["header"], "resource_name": "Monet"}


def server_metadata() -> dict:
    return {"issuer": config.ORIGIN, "authorization_endpoint": f"{config.ORIGIN}/connect", "token_endpoint": f"{config.ORIGIN}/oauth/token",
            "registration_endpoint": f"{config.ORIGIN}/oauth/register", "scopes_supported": ["read", "write"],
            "response_types_supported": ["code"], "grant_types_supported": ["authorization_code", "refresh_token"],
            "token_endpoint_auth_methods_supported": ["none"], "code_challenge_methods_supported": ["S256"],
            "authorization_response_iss_parameter_supported": True}


# --- Apps ------------------------------------------------------------------------

def _address(uri) -> tuple | None:
    """Zerlegt eine Rückkehradresse. Erlaubt sind https und Programme auf dem eigenen Gerät."""
    try:
        u = urlsplit(uri)
        port = u.port
    except (ValueError, TypeError, AttributeError):
        return None
    local = u.hostname in LOOPBACK
    if not u.hostname or u.username or u.fragment or not (u.scheme == "https" or (u.scheme == "http" and local)) or any(c <= " " or c == "\\" for c in uri):
        return None
    # Programme am eigenen Gerät nehmen jedes Mal einen anderen Port.
    return u.scheme, u.hostname, None if local else port, u.path, u.query


def register(body) -> dict:
    """Die Kennung enthält die Angaben der App selbst, versiegelt mit dem App-Schlüssel. So muss hier nichts gespeichert werden."""
    uris = body.get("redirect_uris") if isinstance(body, dict) else None
    if not isinstance(uris, list) or not 1 <= len(uris) <= 5 or not all(isinstance(u, str) and len(u) <= 300 and _address(u) for u in uris):
        raise OAuthError("invalid_redirect_uri")
    name = "".join(c for c in str(body.get("client_name") or "") if c.isprintable()).strip()[:60] or urlsplit(uris[0]).hostname
    return {"client_id": db.encrypt({"app": name, "uris": uris}), "client_id_issued_at": int(time.time()), "client_name": name, "redirect_uris": uris,
            "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"], "token_endpoint_auth_method": "none"}


def check(ask: Ask) -> dict:
    """Prüft die Anfrage, bevor der Nutzer gefragt wird. Bei einem Fehler geht es nie zurück zur App, die Adresse könnte falsch sein."""
    try:
        app = db.decrypt(ask.client_id)
    except InvalidToken:
        app = None
    if not isinstance(app, dict) or "app" not in app:
        raise HTTPException(400, "Diese App ist hier nicht bekannt. Bitte die Verbindung dort neu starten.")
    target = _address(ask.redirect_uri)
    if not target or target not in [_address(u) for u in app["uris"]]:
        raise HTTPException(400, "Die Rückkehradresse passt nicht zu dieser App.")
    if ask.response_type != "code" or ask.code_challenge_method != "S256" or len(ask.code_challenge) < 43:
        raise HTTPException(400, "Diese App unterstützt die sichere Anmeldung nicht.")
    if ask.resource and ask.resource.rstrip("/").lower() != resource().lower():
        raise HTTPException(400, "Diese App wollte sich mit einer anderen Adresse verbinden.")
    wanted = ask.scope.split()
    return {"name": app["app"], "host": target[1], "local": target[1] in LOOPBACK, "write": not wanted or "write" in wanted}


def _back(ask: Ask, **answer) -> dict:
    answer |= {"iss": config.ORIGIN} | ({"state": ask.state} if ask.state else {})
    return {"url": ask.redirect_uri + ("&" if urlsplit(ask.redirect_uri).query else "?") + urlencode(answer)}


def deny(ask: Ask) -> dict:
    check(ask)
    return _back(ask, error="access_denied")


def allow(ask: Allow, request: Request, sess) -> dict:
    app = check(ask)
    code = auth.new_flow("app", user=sess["user"], ask=ask, name=app["name"], host=app["host"], write=ask.write and app["write"],
                         key=auth.session_key(request, sess))
    return _back(ask, code=code)


def listing(user: int) -> list[dict]:
    return [dict(r) for r in db.login.q("SELECT id, name, host, write, created, seen FROM apps WHERE user=? ORDER BY created", user)]


def remove(user: int, app_id: int) -> None:
    with db.login.tx():
        db.login.q("DELETE FROM app_tokens WHERE app=? AND user=?", app_id, user)
        db.login.q("DELETE FROM apps WHERE id=? AND user=?", app_id, user)


# --- Schlüssel ---------------------------------------------------------------------

def token(form: dict) -> dict:
    match form.get("grant_type"):
        case "authorization_code":
            return _from_code(form)
        case "refresh_token":
            return _from_refresh(form)
    raise OAuthError("unsupported_grant_type")


def _from_code(form: dict) -> dict:
    try:
        f = auth.take_flow(form.get("code", ""), "app")
    except HTTPException:
        raise OAuthError("invalid_grant") from None
    # Der Code gilt genau einmal, auch wenn danach etwas nicht stimmt.
    auth.end_flow(form["code"])
    ask = f["ask"]
    proof = base64.urlsafe_b64encode(hashlib.sha256(form.get("code_verifier", "").encode()).digest()).rstrip(b"=").decode()
    if not hmac.compare_digest(proof.encode(), ask.code_challenge.encode()) or form.get("client_id") != ask.client_id or form.get("redirect_uri", ask.redirect_uri) != ask.redirect_uri:
        raise OAuthError("invalid_grant")
    now = int(time.time())
    with db.login.tx():
        row = db.login.one("SELECT key FROM users WHERE id=?", f["user"])
        # Wurde inzwischen die Verschlüsselung gewechselt, passt der mitgebrachte Schlüssel nicht mehr.
        if not row or (row["key"] is None) != (f["key"] is not None):
            raise OAuthError("invalid_grant")
        app = db.login.q("INSERT INTO apps(user,client,name,host,write,created,seen) VALUES(?,?,?,?,?,?,?) RETURNING *",
                         f["user"], auth.digest(ask.client_id), f["name"], f["host"], f["write"], now, now)[0]
        return _issue(app, f["key"])


def _from_refresh(form: dict) -> dict:
    text, now, stolen = form.get("refresh_token", ""), int(time.time()), None
    with db.login.tx():
        old = db.login.one("SELECT * FROM app_tokens WHERE hash=? AND kind='refresh' AND until>?", auth.digest(text), now)
        app = old and db.login.one("SELECT * FROM apps WHERE id=? AND client=?", old["app"], auth.digest(form.get("client_id", "")))
        if app and old["used"] and old["used"] < now - GRACE_SECONDS:
            stolen = app
        elif app:
            db.login.q("UPDATE app_tokens SET used=COALESCE(used,?), until=? WHERE hash=?", now, now + 30 * 86400, old["hash"])
            return _issue(app, _open(old, text))
    if stolen:
        # Ein längst eingetauschter Schlüssel taucht wieder auf: Er ist vermutlich in falschen Händen, also ist Schluss.
        remove(stolen["user"], stolen["id"])
    raise OAuthError("invalid_grant")


def _issue(app, key: str | None) -> dict:
    now, out = int(time.time()), {}
    for kind, seconds in (("access", ACCESS_SECONDS), ("refresh", REFRESH_DAYS * 86400)):
        out[f"{kind}_token"] = text = secrets.token_urlsafe(32)
        db.login.q("INSERT INTO app_tokens VALUES(?,?,?,?,?,NULL,?)", auth.digest(text), app["id"], app["user"], kind, now + seconds,
                   auth.token_box(text).encrypt(key.encode()).decode() if key else None)
    db.login.q("DELETE FROM app_tokens WHERE until<?", now)
    db.login.q("DELETE FROM apps WHERE id NOT IN (SELECT app FROM app_tokens)")
    return out | {"token_type": "Bearer", "expires_in": ACCESS_SECONDS, "scope": "read write" if app["write"] else "read"}


def _open(row, text: str) -> str | None:
    return auth.token_box(text).decrypt(row["key"].encode()).decode() if row["key"] else None


def bearer(header: str):
    """Die App zu einem Schlüssel aus der Kopfzeile Authorization, sonst None."""
    kind, _, text = header.partition(" ")
    now = int(time.time())
    row = db.login.one("SELECT * FROM app_tokens WHERE hash=? AND kind='access' AND until>?", auth.digest(text.strip()), now) if kind.lower() == "bearer" else None
    app = row and db.login.one("SELECT * FROM apps WHERE id=?", row["app"])
    if not app or service.blocked(app["user"]) or "apps" in service.off(app["user"]):
        return None
    if row["key"]:
        db.unlock(app["user"], _open(row, text.strip()))
    if app["seen"] < now - 60:
        db.login.q("UPDATE apps SET seen=? WHERE id=?", now, app["id"])
    return app
