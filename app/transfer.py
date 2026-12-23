"""Eigene Daten herunterladen und in einer anderen, noch leeren App wieder einlesen."""
import json
import math
import time
from datetime import date

from . import db, friends, goals, plugins, service
from .importer import MAX_INSTRUMENTS, ImportFailed

# Kurse und Fondsinhalte fehlen, die lädt jede App selbst.
TABLES = ("accounts", "instruments", "positions", "trades", "cash_days", "account_days", "snapshots", "held", "assets", "asset_values", "asset_photos", "tx",
          "goals", "goal_saved", "goal_photos", "reviews", "analyses", "rules")
# Zugänge zu Banken, Trade Republic und KI stehen hier absichtlich nicht.
SETTINGS = {"language": str, "areas": list, "budgets": dict, "cash": dict, "not_recurring": list, "plans": list, "plugins": list, "start": dict, "theme": str, "review_auto": bool}
DAYS = ("day", "bought", "due")
JSON = {("assets", "estimate"): None, ("reviews", "data"): None, ("analyses", "data"): None, ("goals", "steps"): goals.check_steps, ("goals", "parts"): goals.check_parts}


def export(user: int) -> dict:
    me = db.login.one("SELECT name, created FROM users WHERE id=?", user)
    tables = {}
    for table in TABLES:
        columns = [c["name"] for c in db.q(f"PRAGMA table_info({table})")]
        tables[table] = {"columns": columns, "rows": [list(r) for r in db.q(f"SELECT * FROM {table}")]}
    return {"monet_export": 1, "created": int(time.time()),
            "account": {"name": me["name"], "since": me["created"], "consents": service.consents(user),
                        "passkeys": [dict(r) for r in db.login.q("SELECT name, created FROM passkeys WHERE user=?", user)],
                        **friends.export(user)},
            "settings": {k: v for k in SETTINGS if (v := db.get(k)) is not None}, "tables": tables}


def _value(table: str, column, value):
    if value is None:
        if column["notnull"] or column["pk"]:
            raise ValueError
        return None
    if column["type"] == "TEXT":
        if not isinstance(value, str):
            raise ValueError
        if column["name"] in DAYS:
            date.fromisoformat(value)
        if (table, column["name"]) in JSON:
            found, check = json.loads(value), JSON[table, column["name"]]
            if check:
                check(found)
        return value
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value) or (column["type"] == "INTEGER" and not isinstance(value, int)):
        raise ValueError
    return value


def _start(value: dict) -> dict:
    """Bestand vom ersten Tag je Depot, siehe engine.note_start()."""
    number = lambda v: isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v)  # noqa: E731
    for entry in value.values():
        date.fromisoformat(entry["day"])
        if not number(entry["cash"]) or not all(number(qty) and (cost is None or number(cost)) for qty, cost in entry["titles"].values()):
            raise ValueError
    return value


def restore(data: dict) -> str:
    """Nur in eine leere App, damit nichts überschrieben oder vermischt wird."""
    if any(db.one(f"SELECT 1 FROM {t} LIMIT 1") for t in ("accounts", "tx", "assets", "goals")):
        raise ImportFailed("Diese Datei lässt sich nur in ein leeres Konto einlesen.")
    try:
        with db.tx():
            for table in TABLES:
                part = data["tables"].get(table, {"columns": [], "rows": []})
                known = {c["name"]: c for c in db.q(f"PRAGMA table_info({table})")}
                columns = [known[c] for c in part["columns"]]
                rows = [tuple(_value(table, c, v) for c, v in zip(columns, row, strict=True)) for row in part["rows"]]
                if table == "instruments" and len(rows) > MAX_INSTRUMENTS:
                    raise ValueError
                if rows:
                    db.q(f"DELETE FROM {table}")
                    db.executemany(f"INSERT INTO {table}({','.join(c['name'] for c in columns)}) VALUES({','.join('?' * len(columns))})", rows)
            for key, kind in SETTINGS.items():
                if (value := data["settings"].get(key)) is not None:
                    if not isinstance(value, kind):
                        raise ValueError
                    if key == "start":
                        _start(value)
                    db.put(key, [plugins.check(p) for p in value][:plugins.MAX_INSTALLED] if key == "plugins" else value)
            db.q("UPDATE accounts SET status='reauth', message='Bitte neu verbinden.' WHERE status<>'file'")
    except (KeyError, TypeError, ValueError, AttributeError, RecursionError, db.sqlite3.Error):
        raise ImportFailed("Diese Datei ist beschädigt.") from None
    return "Deine Daten sind eingelesen. Banken und KI verbindest du neu."
