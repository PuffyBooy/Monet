"""Mehrere Nutzer: Einladung, Anmeldung, getrennte Daten, Verschlüsselung."""
import json
import sqlite3
import time
from pathlib import Path
from types import SimpleNamespace

import pyotp
import pytest
from fastapi.testclient import TestClient

from app import auth, config, db, engine, main, review, service, traderepublic, valuation

PASSWORD = "ein langes Datenpasswort"


@pytest.fixture(autouse=True)
def passkeys(monkeypatch):
    """Statt echter Passkeys zählt nur ihre Nummer. Echte prüft der Browsertest."""
    db.enter(None)
    monkeypatch.setattr(auth, "_verify_registration", lambda c, challenge: SimpleNamespace(credential_id=c["id"].encode(), credential_public_key=b"x", sign_count=0))
    monkeypatch.setattr(auth, "verify_authentication_response", lambda **k: SimpleNamespace(new_sign_count=1))
    monkeypatch.setattr(main, "_loop", lambda: __import__("asyncio").sleep(0))


class Device:
    """Ein Browser mit einem Passkey und einer Authenticator-App."""

    def __init__(self, passkey: str):
        self.http = TestClient(main.app, base_url=config.ORIGIN, headers={"origin": config.ORIGIN})
        self.passkey, self.secret = passkey, None

    def __call__(self, method: str, path: str, body=None, status: int = 200):
        r = self.http.request(method, "/api" + path, json=body)
        assert r.status_code == status, r.text
        return r.json()

    def credential(self):
        return {"id": auth.bytes_to_base64url(self.passkey.encode())}

    def set_up(self, code: str, path: str = "/setup/begin", agreed=(), **choice) -> dict:
        begun = self("POST", path, {"code": code, "agreed": list(agreed), "data": bool(agreed)})
        self.secret = begun["secret"]
        return self("POST", "/setup/finish", {"flow": begun["flow"], "credential": {"id": self.passkey}, "code": pyotp.TOTP(self.secret).now()} | (choice or {"automatic": True}))

    def sign_in(self, code: str) -> str:
        flow = self("POST", "/login/begin")["flow"]
        self("POST", "/login/passkey", {"flow": flow, "credential": self.credential()})
        return flow, self("POST", "/login/code", {"flow": flow, "code": code})

    def add(self, name: str) -> int:
        return self("POST", "/assets", {"name": name, "category": "other", "bought": "2025-05-02", "price": 100})["id"]

    def things(self) -> list[str]:
        return [a["name"] for a in self("GET", "/portfolio")["assets"]]


@pytest.fixture
def two():
    anna, ben = Device("anna"), Device("ben")
    anna.set_up("geheim")
    link = anna("POST", "/invites", {"name": "Ben"})["url"]
    ben.codes = ben.set_up(link.split("#")[1])["recovery"]
    return anna, ben


def test_everyone_sees_only_their_own_data(two):
    anna, ben = two
    a, b = anna.add("Annas Rad"), ben.add("Bens Uhr")
    assert a == b  # Gleiche Nummer, trotzdem verschiedene Dinge.
    assert anna.things() == ["Annas Rad"] and ben.things() == ["Bens Uhr"]
    ben("DELETE", f"/assets/{b}")
    assert anna.things() == ["Annas Rad"] and ben.things() == []
    anna("PUT", "/language", {"lang": "en"})
    assert ben("GET", "/state")["lang"] is None
    with db.as_user(db.OWNER):
        db.put_secret("ai_key", "x")
        db.put_secret("bank_app", {"id": "x", "pem": "x"})
    assert anna("GET", "/ai")["ready"] and not ben("GET", "/ai")["ready"]
    assert anna("GET", "/bank")["ready"] and not ben("GET", "/bank")["ready"]


def test_every_data_route_needs_a_user():
    stranger = Device("x")
    open_routes = {"/api/state", "/api/setup/begin", "/api/setup/finish", "/api/login/begin", "/api/login/passkey", "/api/login/code", "/api/login/unlock",
                   "/api/register/begin", "/api/documents/{kind}"}
    for route in main.app.routes:
        if route.path.startswith("/api/") and route.path not in open_routes:
            for method in route.methods - {"HEAD"}:
                r = stranger.http.request(method, route.path.replace("{", "").replace("}", ""))
                assert r.status_code == 401, (method, route.path)
    with pytest.raises(RuntimeError):
        db.get("language")


def test_memory_is_separate_too(two):
    with db.as_user(1):
        valuation._running().add(1)
        review._failed()["2026-11"] = "Fehler"
        traderepublic._logins()["now"] = {"state": "code", "message": None, "until": time.time() + 60}
    with db.as_user(2):
        assert valuation.status(1) == {"running": False, "error": None} and not review._failed()
        assert traderepublic.pending() == {"state": "none"} and engine._lock() is not None
    seen = []
    with db.as_user(2):
        db.spawn(lambda: seen.append(db.current()))
    time.sleep(.1)
    assert seen == [2]


def test_passkeys_sessions_and_codes_belong_to_one_user(two):
    anna, ben = two
    assert len(anna("GET", "/passkeys")) == len(ben("GET", "/passkeys")) == 1
    pid = auth.bytes_to_base64url(b"anna")
    ben("DELETE", f"/passkeys/{pid}", status=400)
    # Mit Annas Passkey kann Ben seine Sitzung nicht bestätigen.
    flow = ben("POST", "/reauth/begin")["flow"]
    ben("POST", "/reauth/finish", {"flow": flow, "credential": anna.credential()}, status=401)
    # Bens Wiederherstellungscode hilft bei Annas Anmeldung nicht.
    flow = anna("POST", "/login/begin")["flow"]
    anna("POST", "/login/passkey", {"flow": flow, "credential": anna.credential()})
    anna("POST", "/login/code", {"flow": flow, "code": ben.codes[0]}, status=401)
    ben("POST", "/logout/others")
    assert anna("GET", "/state")["authed"]
    # Zu viele falsche Codes sperren nur diesen einen Nutzer.
    auth._failures["code:1"] = [time.time()] * 8
    phone = Device("ben")
    assert phone.sign_in(ben.codes[1])[1] == {"locked": False}


def test_invitations(two, monkeypatch):
    anna, ben = two
    ben("POST", "/invites", {"name": "Eve"}, status=403)
    ben("DELETE", "/users/1", status=403)
    assert ben("GET", "/users") == {"owner": False}
    anna("DELETE", "/users/1", status=400)
    token = anna("POST", "/invites", {"name": "Eve"})["url"].split("#")[1]
    eve, late = Device("eve"), Device("late")
    second = late("POST", "/setup/begin", {"code": token})
    eve.set_up(token)
    late("POST", "/setup/begin", {"code": token}, status=401)
    late("POST", "/setup/finish", {"flow": second["flow"], "credential": {"id": "late"}, "code": pyotp.TOTP(second["secret"]).now(), "automatic": True}, status=401)
    late("POST", "/setup/begin", {"code": "geheim"}, status=401)
    token = anna("POST", "/invites", {"name": "Spät"})["url"].split("#")[1]
    db.login.q("UPDATE invites SET until=1")
    late("POST", "/setup/begin", {"code": token}, status=401)
    assert [u["name"] for u in anna("GET", "/users")["users"]] == ["Ben", "Eve"]


def test_new_sign_in_keeps_the_data(two):
    anna, ben = two
    ben.add("Bens Uhr")
    token = anna("POST", "/invites", {"user": 2})["url"].split("#")[1]
    new = Device("ben neu")
    new.set_up(token)
    assert new.things() == ["Bens Uhr"]
    ben("GET", "/portfolio", status=401)
    assert anna("GET", "/users")["invites"] == []


def test_deleted_user_is_gone(two, tmp_path):
    anna, ben = two
    ben.add("Bens Uhr")
    assert (tmp_path / "user-2.db").exists()
    db.backup()
    anna("DELETE", "/users/2")
    ben("GET", "/portfolio", status=401)
    assert not list(tmp_path.rglob("*user-2*"))
    with db.as_user(2), pytest.raises(RuntimeError):
        db.get("x")
    assert not list(tmp_path.glob("user-2*"))
    token = anna("POST", "/invites", {"name": "Neu"})["url"].split("#")[1]
    new = Device("neu")
    new.set_up(token)
    assert db.users() == [1, 3] and new.things() == []


# --- Verschlüsselung ---------------------------------------------------------------

def _bytes(folder) -> bytes:
    return b"".join(f.read_bytes() for f in folder.rglob("*.db*"))


def test_files_are_encrypted(two, tmp_path):
    anna, ben = two
    anna.add("GEHEIMESRAD")
    ben.add("GEHEIMEUHR")
    db.backup()
    assert len(list((tmp_path / "backup").glob("*.db"))) == 3
    content = _bytes(tmp_path)
    assert b"GEHEIMESRAD" not in content and b"GEHEIMEUHR" not in content and b"SQLite format" not in content


def test_strict_needs_the_password(two, tmp_path):
    anna, ben = two
    ben.add("Bens Uhr")
    phone = Device("ben")
    phone.sign_in(ben.codes[0])
    db.backup()
    old_key = db.decrypt(db.login.one("SELECT key FROM users WHERE id=2")["key"])
    ben("PUT", "/privacy", {"strict": True, "password": "kurz"}, status=400)
    rescue = ben("PUT", "/privacy", {"strict": True, "password": PASSWORD})["rescue"]
    assert ben.things() == ["Bens Uhr"] and anna.things() == []
    phone("GET", "/portfolio", status=401)
    assert not list((tmp_path / "backup").glob("*user-2.db"))

    # Ohne Gerät kommt auch der Server nicht mehr an die Daten, weder mit dem alten noch mit dem App-Schlüssel.
    db.lock(2)
    with db.as_user(2), pytest.raises(db.Locked):
        db.get("x")
    with pytest.raises(db.sqlite3.DatabaseError):
        db.Store(tmp_path / "user-2.db", db.SCHEMA, old_key)
    db.backup()
    assert ben.things() == ["Bens Uhr"]

    # Nach dem Leerlauf vergisst der Server den Schlüssel.
    db._stores[2].used -= db.IDLE_SECONDS + 1
    db.lock_idle()
    assert 2 not in db._stores and 1 in db._stores

    for word, code in ((PASSWORD, ben.codes[1]), (rescue.upper(), ben.codes[2])):
        phone.http.cookies.clear()
        flow, answer = phone.sign_in(code)
        assert answer == {"locked": True} and not phone("GET", "/state")["authed"]
        phone("POST", "/login/unlock", {"flow": flow, "password": "falsches Passwort"}, status=401)
        phone("POST", "/login/unlock", {"flow": flow, "password": word})
        assert phone.things() == ["Bens Uhr"]
    phone("POST", "/logout")
    assert 2 not in db._stores

    ben("PUT", "/privacy", {"strict": False})
    db.close()
    db.init()
    with db.as_user(2):
        assert db.one("SELECT name FROM assets")["name"] == "Bens Uhr"


def test_restart_while_the_owner_is_locked(tmp_path):
    """Der Server kennt den Schlüssel nach einem Neustart nicht und muss trotzdem starten."""
    anna = Device("anna")
    codes = anna.set_up("geheim", automatic=False, password=PASSWORD)["recovery"]
    anna.add("Annas Uhr")
    assert db.strict(db.OWNER)
    db.close()
    before = (tmp_path / "monet.db").read_bytes()
    with TestClient(main.app, base_url=config.ORIGIN) as http:
        assert http.get("/healthz").json() == {"ok": True}
        assert http.get("/api/state").json()["authed"] is False
        db.backup()
        service.tidy()
        assert db.OWNER not in db._stores and (tmp_path / "monet.db").read_bytes() == before
        # Das angemeldete Gerät bringt den Schlüssel mit, ein anderes braucht das Passwort.
        assert anna.things() == ["Annas Uhr"]
        db.lock(db.OWNER)
        phone = Device("anna")
        flow, answer = phone.sign_in(codes[0])
        assert answer == {"locked": True}
        phone("POST", "/login/unlock", {"flow": flow, "password": PASSWORD})
        assert phone.things() == ["Annas Uhr"]


def test_unlock_only_after_both_factors(two):
    anna, ben = two
    ben("PUT", "/privacy", {"strict": True, "password": PASSWORD})
    phone = Device("ben")
    flow = phone("POST", "/login/begin")["flow"]
    phone("POST", "/login/unlock", {"flow": flow, "password": PASSWORD}, status=401)
    phone("POST", "/login/passkey", {"flow": flow, "credential": phone.credential()})
    phone("POST", "/login/unlock", {"flow": flow, "password": PASSWORD}, status=401)
    # Auch ein neuer Login vom Besitzer öffnet die Daten nicht.
    token = anna("POST", "/invites", {"user": 2})["url"].split("#")[1]
    new = Device("ben neu")
    new.set_up(token)
    assert not new("GET", "/state")["authed"]


def test_interrupted_key_change_is_finished(two, monkeypatch):
    _, ben = two
    ben.add("Bens Uhr")
    take = db._take_copy
    monkeypatch.setattr(db, "_take_copy", lambda path: (_ for _ in ()).throw(OSError("Strom weg")))
    with pytest.raises(OSError):
        ben("PUT", "/privacy", {"strict": True, "password": PASSWORD})
    monkeypatch.setattr(db, "_take_copy", take)
    assert ben.things() == ["Bens Uhr"]


def test_old_installation_is_taken_over(tmp_path):
    db.close()
    for f in tmp_path.glob("login.db*"):
        f.unlink()
    (tmp_path / "monet.db").unlink(missing_ok=True)
    (tmp_path / "backup").mkdir(exist_ok=True)
    for path in (tmp_path / "monet.db", tmp_path / "backup" / "2026-12-20.db"):
        old = sqlite3.connect(path)
        old.executescript("""CREATE TABLE kv(key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE passkeys(id TEXT PRIMARY KEY, public_key BLOB NOT NULL, sign_count INTEGER NOT NULL, name TEXT NOT NULL, created INTEGER NOT NULL);
            CREATE TABLE recovery(hash TEXT PRIMARY KEY);
            CREATE TABLE sessions(hash TEXT PRIMARY KEY, created INTEGER NOT NULL, seen INTEGER NOT NULL, strong_at INTEGER NOT NULL);
            INSERT INTO kv VALUES('language','"en"'),('ready','true'),('budgets','{"food":350}');""")
        old.execute("INSERT INTO kv VALUES('totp',?)", (f'"{db.encrypt("ABC")}"',))
        old.execute("INSERT INTO passkeys VALUES('YW5uYQ',X'00',0,'iPhone',1)")
        old.execute("INSERT INTO recovery VALUES('h')")
        old.commit()
        old.close()
    db.init()
    assert auth.is_set_up() and db.login.one("SELECT COUNT(*) n FROM recovery WHERE user=1")["n"] == 1
    assert db.decrypt(db.login.one("SELECT totp FROM users")["totp"]) == "ABC"
    with db.as_user(db.OWNER):
        assert db.get("language") == "en" and db.get("budgets") == {"food": 350} and db.get("totp") is None and db.get("welcome")
    assert b"SQLite format" not in _bytes(tmp_path)


def test_everyone_picks_their_own_plugins(two):
    anna, ben = two
    anna("POST", "/plugins", json.loads((Path(__file__).parent.parent / "plugins" / "sunrise.json").read_text("utf-8")))
    assert anna("GET", "/plugins")["theme"] == "sunrise" and anna("GET", "/plugins/extras")["theme"]
    assert ben("GET", "/plugins")["installed"] == [] and ben("GET", "/plugins/extras") == {"theme": None, "tiles": []}
    anna("DELETE", "/plugins/sunrise")
    assert anna("GET", "/plugins")["installed"] == []
