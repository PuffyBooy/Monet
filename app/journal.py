"""Protokoll für den Betreiber: wer sich wann angemeldet hat und was in der Verwaltung geändert wurde.

Hier stehen nie Beträge, IP-Adressen oder Geräte. Einträge verschwinden nach 90 Tagen oder mit dem Konto.
"""
import time

from . import db

KEEP_DAYS = 90
SHOWN = 300


def note(kind: str, user: int, detail: str = "") -> None:
    """user ist das Konto, um das es geht. Die Texte zu den Arten stehen in static/admin.js."""
    db.login.q("INSERT INTO events(at,user,kind,detail) VALUES(?,?,?,?)", int(time.time()), user, kind, detail)


def recent() -> list[dict]:
    return [dict(r) for r in db.login.q("SELECT at, user, kind, detail FROM events ORDER BY id DESC LIMIT ?", SHOWN)]


def tidy() -> None:
    db.login.q("DELETE FROM events WHERE at<?", int(time.time()) - KEEP_DAYS * 86400)
