"""Verwaltung: Übersicht, Sperren, Protokoll und gesammelte Fehler. Finanzdaten anderer kommen nie vor."""
import ast
import json
import logging
import re
import time
from pathlib import Path

import pytest

from app import auth, config, db, errors, journal, oauth, service, texts
from test_service import alpha, owner, uid  # noqa: F401
from test_users import PASSWORD, Device, passkeys, two  # noqa: F401


@pytest.fixture(autouse=True)
def quiet():
    errors.collector.waiting.clear()
    yield
    errors.collector.waiting.clear()


def kinds(user: int) -> list[str]:
    return [e["kind"] for e in journal.recent() if e["user"] == user]


def test_only_the_owner_gets_in(two):
    anna, ben = two
    assert anna("GET", "/state")["owner"] and not ben("GET", "/state")["owner"]
    for method, path, body in (("GET", "/admin", None), ("DELETE", "/admin/errors", None), ("PUT", "/users/2/blocked", {"on": True}), ("GET", "/service", None)):
        ben(method, path, body, 403)


def test_risky_steps_need_the_passkey_again(two):
    anna, _ = two
    db.login.q("UPDATE sessions SET strong_at=0")
    for method, path, body in (("PUT", "/users/2/blocked", {"on": True}), ("DELETE", "/users/2", None), ("PUT", "/users/2/allow", {"features": ["bank"]}),
                               ("POST", "/service/code", None), ("PUT", "/service", {"mode": "closed"})):
        assert anna(method, path, body, 403)["detail"] == "reauth"
    assert not service.blocked(2)


def test_overview_never_contains_financial_data(two):
    anna, ben = two
    ben.add("Bens geheime Uhr")
    db.backup()
    seen = anna("GET", "/admin")
    assert "geheime" not in json.dumps(seen) and set(seen["sizes"]) == {"1", "2"} and seen["sizes"]["2"] > 0
    assert seen["backup"]["days"] == 1 and seen["backup"]["at"] > time.time() - 60 and seen["space"]["backup"] > 0


def test_no_backup_yet(two):
    assert two[0]("GET", "/admin")["backup"] == {"at": None, "own": None, "days": 0}


def test_locked_data_of_the_owner_is_not_shown_as_backed_up():
    anna = Device("anna")
    anna.set_up("geheim", password=PASSWORD)
    db.lock(db.OWNER)
    db.backup()
    seen = anna("GET", "/admin")["backup"]
    assert seen["at"] and seen["own"] is None


def test_blocking_signs_out_and_keeps_the_data(two):
    anna, ben = two
    ben.add("Bens Uhr")
    anna("POST", "/invites", {"user": 2})
    anna("PUT", "/users/2/blocked", {"on": True})
    ben("GET", "/portfolio", None, 401)
    assert not service.active(2) and not anna("GET", "/users")["invites"]
    anna("POST", "/invites", {"user": 2}, 400)
    flow = ben("POST", "/login/begin")["flow"]
    assert "gesperrt" in ben("POST", "/login/passkey", {"flow": flow, "credential": ben.credential()}, 403)["detail"]
    ben("POST", "/login/code", {"flow": flow, "code": "123456"}, 401)
    anna("PUT", "/users/2/blocked", {"on": False})
    ben.sign_in(ben.codes[0])
    assert ben.things() == ["Bens Uhr"]


def test_blocked_in_the_middle_of_signing_in(two):
    anna, ben = two
    flow = ben("POST", "/login/begin")["flow"]
    ben("POST", "/login/passkey", {"flow": flow, "credential": ben.credential()})
    anna("PUT", "/users/2/blocked", {"on": True})
    ben("POST", "/login/code", {"flow": flow, "code": ben.codes[0]}, 403)
    assert not db.login.one("SELECT 1 FROM sessions WHERE user=2") and "login" not in kinds(2)


def test_blocking_closes_strictly_encrypted_data(alpha):
    owner, join = alpha
    ben = join("ben", password=PASSWORD)
    user = uid(ben)
    ben.add("Uhr")
    owner("PUT", f"/users/{user}/blocked", {"on": True})
    with db.as_user(user), pytest.raises(db.Locked):
        db.q("SELECT 1")


def test_blocking_cuts_off_connected_apps(two):
    anna, ben = two
    now = int(time.time())
    db.login.q("INSERT INTO apps(id,user,client,name,host,write,created,seen) VALUES(1,2,'c','App','h',0,?,?)", now, now)
    db.login.q("INSERT INTO app_tokens VALUES(?,1,2,'access',?,NULL,NULL)", auth.digest("abc"), now + 900)
    assert oauth.bearer("Bearer abc")
    anna("PUT", "/users/2/blocked", {"on": True})
    assert oauth.bearer("Bearer abc") is None
    anna("PUT", "/users/2/blocked", {"on": False})
    assert oauth.bearer("Bearer abc")


def test_the_owner_and_strangers_cannot_be_blocked(owner):
    owner("PUT", "/users/1/blocked", {"on": True}, 400)
    owner("PUT", "/users/99/blocked", {"on": True}, 404)
    owner("PUT", "/users/99/allow", {"features": ["bank"]}, 404)
    owner("DELETE", "/users/99")
    assert not service.blocked(1) and kinds(1) == ["renewed"]


def test_empty_blocked_accounts_stay(alpha):
    owner, join = alpha
    user = uid(join("ben"))
    owner("PUT", f"/users/{user}/blocked", {"on": True})
    db.login.q("UPDATE users SET created=0 WHERE id=?", user)
    service.tidy()
    assert user in db.users()


def test_log_of_sign_ins_and_changes(two):
    anna, ben = two
    ben("POST", "/logout")
    flow = ben("POST", "/login/begin")["flow"]
    ben("POST", "/login/passkey", {"flow": flow, "credential": ben.credential()})
    ben("POST", "/login/code", {"flow": flow, "code": "falsch"}, 401)
    ben("POST", "/login/code", {"flow": flow, "code": ben.codes[0]})
    assert kinds(2) == ["login", "failed", "joined"]
    anna("PUT", "/users/2/allow", {"features": ["tr", "bank"]})
    assert anna("GET", "/admin")["log"][0] | {"at": 0} == {"at": 0, "user": 2, "kind": "allowed", "detail": "bank,tr"}
    anna("DELETE", "/users/2")
    log = anna("GET", "/admin")["log"]
    assert log[0]["kind"] == "deleted" and log[0]["detail"] == "2" and not kinds(2)


def test_old_entries_disappear(owner):
    db.login.q("UPDATE events SET at=?", int(time.time()) - journal.KEEP_DAYS * 86400 - 1)
    journal.note("code", 1)
    journal.tidy()
    assert kinds(1) == ["code"]


def test_every_kind_has_a_text():
    page = (Path(texts.__file__).parent / "static" / "admin.js").read_text("utf-8")
    shown = set(re.findall(r"(\w+): d?(?:\(\))? => ", page.split("const EVENTS")[1].split("const SIGN_INS")[0]))
    used = set()
    for file in Path(texts.__file__).parent.glob("*.py"):
        for call in re.findall(r"journal\.note\((.*?), (?:user|db|body|f\[|sess)", file.read_text("utf-8")):
            used |= set(re.findall(r'"(\w+)"', call))
    assert used == shown


# --- Fehler ------------------------------------------------------------------------

@pytest.fixture
def watched():
    errors.watch()
    yield
    for name in (None, errors.REQUESTS):
        logging.getLogger(name).removeHandler(errors.collector)


def test_errors_are_counted_without_values(owner, watched):
    from app import work
    db.enter(1)

    def broken():
        raise ValueError("Miete 1.234,56 an Max Muster")
    for _ in range(3):
        work.start("bank", broken)
    logging.getLogger("fremd").error("Betrag 99 von Max")
    logging.getLogger("fremd").warning("egal")
    seen = owner("GET", "/admin")["errors"]
    assert {(e["text"], e["kind"], e["count"]) for e in seen} == {("Arbeit im Hintergrund fehlgeschlagen", "ValueError", 3), ("fremd", "", 1)}
    assert "Max" not in json.dumps(seen) and next(e for e in seen if e["kind"])["place"].startswith("work.py:")
    owner("DELETE", "/admin/errors")
    assert not owner("GET", "/admin")["errors"]


def test_failed_requests_are_collected(watched):
    try:
        raise KeyError("Kontostand 500")
    except KeyError:
        logging.getLogger(errors.REQUESTS).error("Exception in ASGI application\n", exc_info=True)
    assert [(e["text"], e["kind"], e["level"]) for e in errors.listing()] == [("Eine Anfrage ist fehlgeschlagen", "KeyError", "error")]


def test_log_messages_are_fixed_and_translated():
    """In der Verwaltung steht der Text aus dem Code. Mit eingesetzten Werten könnten dort Daten landen."""
    english, app = texts.english(), Path(errors.__file__).parent
    for file in app.glob("*.py"):
        for node in ast.walk(ast.parse(file.read_text("utf-8"))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ("warning", "error", "exception") and getattr(node.func.value, "id", "") == "log":
                text = node.args[0]
                assert isinstance(text, ast.Constant), f"{file.name}:{node.lineno}"
                record = logging.LogRecord("x", logging.ERROR, str(file), node.lineno, text.value, (), None)
                errors.collector.emit(record)
                assert errors.collector.waiting.pop()[1] in english, f"{file.name}: {text.value}"


def test_version_is_shown(owner, monkeypatch):
    monkeypatch.setattr(config, "VERSION", "2026-12-22 abc1234")
    assert owner("GET", "/admin")["version"] == "2026-12-22 abc1234"
