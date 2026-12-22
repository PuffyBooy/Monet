"""Betrieb für andere: Registrierung, Rechtstexte mit Zustimmung und Grenzen für Fremde.

Voreingestellt kommt man nur mit einer Einladung herein. Der Besitzer hinterlegt zuerst seine Texte und lässt danach alle
mit einem Code herein, zum Beispiel für eine Alpha, oder jeden. Plätze und Größe sind nur für Konten begrenzt, die sich selbst
registriert haben. Bankverbindung und Trade Republic sind für alle außer dem Besitzer aus, bis er sie jemandem freischaltet.
"""
import hmac
import json
import re
import secrets
import time

from fastapi import HTTPException

from . import db, journal

# Rechtstexte. Die in CONFIRM bestätigt jeder außer dem Besitzer, bei einer neuen Fassung noch einmal.
KINDS = ("privacy", "terms", "imprint")
CONFIRM = ("terms", "privacy")
# Zustimmung dazu, dass die App Kontodaten abruft und speichert. Sie gilt für die Fassung des Datenschutztexts.
DATA = "data"
# Zustimmung dazu, dass der Schlüssel am Server liegt und die App von selbst aktualisiert.
AUTOMATIC = "automatic"
FEATURES = ("tr", "bank", "ai", "apps")
MAX_OPEN = 500
MODES = ("closed", "code", "open")
DEFAULT = {"mode": "closed", "code": "", "limit": 20, "off": ["tr", "bank"]}
PER_DAY = 30
EMPTY_DAYS = 7
PLACEHOLDER = re.compile(r"\[[^\[\]\n]{2,}\]")
OFF = "Diese Anbindung bietet der Betreiber hier nicht an."


def settings() -> dict:
    row = db.login.one("SELECT value FROM settings WHERE key='service'")
    return DEFAULT | (json.loads(row["value"]) if row else {})


def _count(where: str = "", *args) -> int:
    return db.login.one(f"SELECT COUNT(*) n FROM users WHERE open=1 {where}", *args)["n"]


def configure(change: dict) -> dict:
    new = settings() | change
    if new["mode"] != "closed" and set(KINDS) - documents().keys():
        raise HTTPException(400, "Hinterlege zuerst alle drei Texte.")
    if not new["code"] or change.get("code") == "":
        new["code"] = secrets.token_hex(6)
    db.login.q("INSERT INTO settings VALUES('service',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", json.dumps(new))
    return overview()


def overview() -> dict:
    """Für den Besitzer."""
    return settings() | {"count": _count(), "documents": documents(), "max": MAX_OPEN}


# --- Registrierung ----------------------------------------------------------------

def check_open(code: str) -> None:
    now = settings()
    if now["mode"] == "closed":
        raise HTTPException(403, "Hier kommst du nur mit einer Einladung herein.")
    if now["mode"] == "code" and not hmac.compare_digest(tidy_code(code).encode(), now["code"].encode()):
        raise HTTPException(403, "Dieser Registrierungscode stimmt nicht.")
    if _count() >= now["limit"] or _count("AND created>?", int(time.time()) - 86400) >= PER_DAY:
        raise HTTPException(403, "Gerade sind keine Plätze frei. Versuch es später noch einmal.")


def tidy_code(code: str) -> str:
    return "".join(c for c in code if c.isalnum()).lower()


def registered(user: int) -> bool:
    """Hat sich selbst registriert und wurde nicht vom Besitzer eingeladen."""
    row = db.login.one("SELECT open FROM users WHERE id=?", user)
    return bool(row and row["open"])


def off(user: int) -> list[str]:
    """Anbindungen, die es für diesen Nutzer nicht gibt. Für den Besitzer geht immer alles."""
    if user == db.OWNER:
        return []
    row = db.login.one("SELECT allow FROM users WHERE id=?", user)
    allowed = row["allow"].split(",") if row else []
    return [f for f in settings()["off"] if f not in allowed]


def allow(user: int, features: list[str]) -> None:
    db.login.q("UPDATE users SET allow=? WHERE id=? AND id<>?", ",".join(sorted(set(features))), user, db.OWNER)


def allowed(feature: str) -> bool:
    """Für den Nutzer, der gerade gewählt ist."""
    return feature not in off(db.current())


def blocked(user: int) -> bool:
    row = db.login.one("SELECT blocked FROM users WHERE id=?", user)
    return bool(row and row["blocked"])


def block(user: int, on: bool) -> None:
    """Gesperrte kommen nicht mehr hinein, auch nicht mit verbundenen Apps. Ihre Daten bleiben."""
    if user == db.OWNER:
        raise HTTPException(400, "Der Besitzer kann nicht gesperrt werden.")
    with db.login.tx():
        if not db.login.q("UPDATE users SET blocked=? WHERE id=? RETURNING id", int(on), user):
            raise HTTPException(404, "Diesen Nutzer gibt es nicht mehr.")
        if on:
            for table in ("sessions", "invites"):
                db.login.q(f"DELETE FROM {table} WHERE user=?", user)
        journal.note("blocked" if on else "unblocked", user)
    if on:
        db.lock(user)


def active(user: int) -> bool:
    """Gesperrte und selbst Registrierte, die nicht mehr angemeldet sind, werden im Hintergrund nicht aktualisiert."""
    if blocked(user):
        return False
    return not registered(user) or db.login.one("SELECT 1 FROM sessions WHERE user=? UNION SELECT 1 FROM apps WHERE user=?", user, user) is not None


def tidy() -> None:
    """Leere Konten, die seit Tagen niemand benutzt, geben ihren Platz wieder frei."""
    for row in db.login.q("SELECT id FROM users WHERE open=1 AND blocked=0 AND created<?", int(time.time()) - EMPTY_DAYS * 86400):
        if not active(row["id"]) and db.is_empty(row["id"]):
            db.remove_user(row["id"])
            journal.note("expired", db.OWNER, str(row["id"]))


# --- Rechtstexte und Zustimmung --------------------------------------------------------

def documents() -> dict[str, dict]:
    """Je Text die gültige Fassung. Alte Fassungen bleiben, damit klar ist, wem jemand zugestimmt hat."""
    return {r["kind"]: dict(r) for r in db.login.q("SELECT * FROM documents WHERE id IN (SELECT MAX(id) FROM documents GROUP BY kind)")}


def outline() -> list[dict]:
    """Welche Texte es gibt, ohne ihren Inhalt."""
    return [{"kind": k, "id": d["id"], "created": d["created"]} for k, d in documents().items()]


def publish(kind: str, de: str, en: str) -> dict:
    de, en = de.strip(), en.strip()
    if kind not in KINDS:
        raise HTTPException(404, "Diesen Text gibt es nicht.")
    if not de and not en:
        raise HTTPException(400, "Der Text ist leer.")
    if PLACEHOLDER.search(de + "\n" + en):
        raise HTTPException(400, "Im Text stehen noch Platzhalter in eckigen Klammern.")
    old = documents().get(kind)
    if not old or (old["de"], old["en"]) != (de, en):
        db.login.q("INSERT INTO documents(kind,de,en,created) VALUES(?,?,?,?)", kind, de, en, int(time.time()))
    return overview()


def pending(user: int) -> list[dict]:
    """Texte, die dieser Nutzer noch bestätigen muss."""
    if user == db.OWNER:
        return []
    done = {(r["kind"], r["document"]) for r in db.login.q("SELECT kind, document FROM consents WHERE user=?", user)}
    return [{"kind": k, "id": d["id"]} for k, d in documents().items() if k in CONFIRM and (k, d["id"]) not in done]


def check_agreed(agreed: list[int], data: bool, needed: list[dict] | None = None) -> list[tuple[str, int]]:
    """Liefert, was zu speichern ist. Es zählen nur die Fassungen, die der Nutzer wirklich gesehen hat."""
    now = documents()
    needed = [{"kind": k, "id": now[k]["id"]} for k in CONFIRM if k in now] if needed is None else needed
    if {d["id"] for d in needed} - set(agreed) or (needed and not data):
        raise HTTPException(400, "Bitte zuerst allen Punkten zustimmen.")
    out = [(d["kind"], d["id"]) for d in needed]
    return out + [(DATA, document) for kind, document in out if kind == "privacy"]


def record(user: int, agreed: list[tuple[str, int]]) -> None:
    db.login.executemany("INSERT OR IGNORE INTO consents VALUES(?,?,?,?)", [(user, kind, document, int(time.time())) for kind, document in agreed])


def record_automatic(user: int) -> None:
    if user != db.OWNER and (text := documents().get("privacy")):
        record(user, [(AUTOMATIC, text["id"])])


def consents(user: int) -> list[dict]:
    return [dict(r) for r in db.login.q("SELECT c.kind, c.document, c.at, d.created version FROM consents c JOIN documents d ON d.id=c.document WHERE user=? ORDER BY at", user)]

