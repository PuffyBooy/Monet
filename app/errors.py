"""Sammelt Fehler und Warnungen der App für die Verwaltung.

Meldungen von Fehlern können Beträge oder Namen enthalten. Gespeichert werden darum nur der feste Text aus dem Code,
die Art des Fehlers und die Stelle, nie die eingesetzten Werte und nie, bei wem es passiert ist.
"""
import hashlib
import logging
import re
import sys
import time
import traceback
from collections import deque
from pathlib import Path

from . import config, db

KEEP_DAYS = 30
HERE = Path(__file__).resolve().parent
# Meldet Anfragen, die mit einem Fehler geendet haben. Bei fremden Loggern könnte der Text Werte enthalten, darum bekommt er hier einen festen.
REQUESTS = "uvicorn.error"


def _place(e: BaseException | None, record: logging.LogRecord) -> str:
    """Die letzte Stelle im eigenen Code oder in einem Code-Plugin."""
    extensions = config.EXTENSIONS_DIR.resolve()
    for frame in reversed(traceback.extract_tb(e.__traceback__) if e else []):
        path = Path(frame.filename).resolve()
        for folder in (HERE, extensions):
            if path.is_relative_to(folder):
                return f"{path.relative_to(folder)}:{frame.lineno}"
    return f"{record.filename}:{record.lineno}"


class Collector(logging.Handler):
    """Schreibt nicht selbst in die Datenbank, denn die kann gerade gesperrt sein, während etwas gemeldet wird."""

    def __init__(self):
        super().__init__(logging.WARNING)
        self.waiting: deque[tuple] = deque(maxlen=500)

    def emit(self, record: logging.LogRecord) -> None:
        try:
            e = (record.exc_info or sys.exc_info())[1]
            own = Path(record.pathname).resolve().is_relative_to(HERE)
            if record.levelno < logging.ERROR and not own:
                return
            if own:
                text = re.sub(r":(\s*%[sd])+$", "", record.msg).replace("%s", "…").replace("%d", "…")
            else:
                text = "Eine Anfrage ist fehlgeschlagen" if record.name == REQUESTS else record.name
            level = "error" if record.levelno >= logging.ERROR else "warning"
            self.waiting.append((level, text, type(e).__name__ if e else "", _place(e, record), int(record.created)))
        except Exception:
            self.handleError(record)


collector = Collector()


def watch() -> None:
    for name in (None, REQUESTS):
        logging.getLogger(name).addHandler(collector)


def flush() -> None:
    """Überträgt Gesammeltes in login.db. Gleiche Fehler zählen zusammen."""
    while collector.waiting:
        level, text, kind, place, at = collector.waiting.popleft()
        key = hashlib.sha256("\0".join((level, text, kind, place)).encode()).hexdigest()
        db.login.q("INSERT INTO errors VALUES(?,?,?,?,?,1,?,?) ON CONFLICT(id) DO UPDATE SET count=count+1, last=excluded.last",
                   key, level, text, kind, place, at, at)


def listing() -> list[dict]:
    flush()
    return [dict(r) for r in db.login.q("SELECT level, text, kind, place, count, first, last FROM errors ORDER BY level, last DESC LIMIT 100")]


def clear() -> None:
    collector.waiting.clear()
    db.login.q("DELETE FROM errors")


def tidy() -> None:
    db.login.q("DELETE FROM errors WHERE last<?", int(time.time()) - KEEP_DAYS * 86400)
