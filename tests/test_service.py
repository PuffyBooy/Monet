"""Betrieb für andere: Registrierung mit Code, Zustimmung, Grenzen, Mitnehmen und Löschen der Daten."""
import json
import time
from pathlib import Path

import pytest

from app import auth, bank, config, db, importer, quotes, service, traderepublic
from test_users import PASSWORD, Device, passkeys  # noqa: F401


@pytest.fixture
def owner():
    device = Device("anna")
    device.set_up("geheim")
    return device


def publish(owner) -> list[int]:
    for kind in service.KINDS:
        owner("PUT", f"/service/documents/{kind}", {"de": f"Text {kind}"})
    return [d["id"] for d in owner("GET", "/state")["documents"]]


@pytest.fixture
def alpha(owner):
    """Eine Alpha mit Code. Liefert den Besitzer und eine Funktion, die jemanden registriert."""
    ids = publish(owner)
    code = owner("PUT", "/service", {"mode": "code"})["code"]

    def join(name: str, **choice) -> Device:
        device = Device(name)
        device.codes = device.set_up(code, "/register/begin", ids, **choice)
        return device
    return owner, join


def uid(device) -> int:
    return db.login.one("SELECT user FROM passkeys WHERE id=?", auth.bytes_to_base64url(device.passkey.encode()))["user"]


def test_closed_by_default(owner):
    ben = Device("ben")
    assert ben("GET", "/state")["mode"] == "closed"
    ben("POST", "/register/begin", {"code": ""}, 403)
    owner("PUT", "/service", {"mode": "open"}, 400)
    owner("PUT", "/service/documents/terms", {"de": "Betreiber: [Name]"}, 400)
    owner("PUT", "/service/documents/terms", {"de": " "}, 400)
    ben("PUT", "/service", {"mode": "open"}, 401)


def test_alpha_needs_code_and_consent(owner):
    ids = publish(owner)
    code, ben = owner("PUT", "/service", {"mode": "code"})["code"], Device("ben")
    ben("POST", "/register/begin", {"code": "falsch", "agreed": ids, "data": True}, 403)
    ben("POST", "/register/begin", {"code": code, "agreed": ids[1:], "data": True}, 400)
    ben("POST", "/register/begin", {"code": code, "agreed": ids}, 400)
    ben.set_up(code.upper()[:4] + "-" + code[4:], "/register/begin", ids)
    ben("GET", "/portfolio")
    assert {(c["kind"], bool(c["at"])) for c in service.consents(uid(ben))} == {("privacy", True), ("terms", True), ("data", True), ("automatic", True)}
    new = owner("POST", "/service/code")["code"]
    assert new != code
    Device("cem")("POST", "/register/begin", {"code": code, "agreed": ids, "data": True}, 403)
    owner("PUT", "/service", {"mode": "open"})
    Device("cem").set_up("", "/register/begin", ids)


def test_a_new_version_has_to_be_confirmed(alpha):
    owner, join = alpha
    ben = join("ben")
    assert ben("GET", "/state")["confirm"] == []
    owner("PUT", "/service/documents/privacy", {"de": "Text privacy"})
    assert ben("GET", "/state")["confirm"] == []
    owner("PUT", "/service/documents/privacy", {"de": "Neu", "en": "New"})
    [new] = ben("GET", "/state")["confirm"]
    ben("POST", "/consent", {"agreed": [], "data": True}, 400)
    ben("POST", "/consent", {"agreed": [new["id"]], "data": True})
    assert ben("GET", "/state")["confirm"] == [] and owner("GET", "/state")["confirm"] == []
    assert len({c["document"] for c in service.consents(uid(ben)) if c["kind"] == "privacy"}) == 2


def test_limits_on_accounts(alpha, monkeypatch):
    owner, join = alpha
    owner("PUT", "/service", {"limit": 1})
    join("ben")
    with pytest.raises(AssertionError, match="keine Plätze"):
        join("cem")
    owner("PUT", "/service", {"limit": 9})
    monkeypatch.setattr(service, "PER_DAY", 1)
    with pytest.raises(AssertionError, match="keine Plätze"):
        join("cem")
    assert owner("GET", "/service")["count"] == 1


def test_key_is_not_on_the_server_by_default(alpha):
    owner, join = alpha
    with pytest.raises(AssertionError, match="mindestens zwölf"):
        join("cem", automatic=False)
    ben = join("ben", password=PASSWORD)
    user = uid(ben)
    assert db.strict(user) and ben.codes["rescue"] and "automatic" not in {c["kind"] for c in service.consents(user)}
    ben.add("Rad")
    db.lock(user)
    with pytest.raises(db.Locked), db.as_user(user):
        db.get("language")
    assert ben.things() == ["Rad"]  # Das Gerät bringt den Schlüssel mit.
    ben("POST", "/logout")
    flow, answer = ben.sign_in(ben.codes["recovery"][0])
    assert answer == {"locked": True}
    ben("POST", "/login/unlock", {"flow": flow, "password": ben.codes["rescue"]})
    assert ben.things() == ["Rad"]


def test_owner_can_start_strict_too():
    anna = Device("anna")
    assert anna.set_up("geheim", password=PASSWORD)["rescue"]
    assert db.strict(db.OWNER) and anna.add("Rad")
    db.lock(db.OWNER)
    assert anna.things() == ["Rad"]


def test_bank_access_is_off_until_the_owner_allows_it(alpha, monkeypatch):
    owner, join = alpha
    monkeypatch.setattr(traderepublic, "connect", lambda phone, pin: {"state": "none"})
    monkeypatch.setattr(bank, "banks", lambda: ["George"])
    ivo, ben = Device("ivo"), join("ben")
    ids = [d["id"] for d in owner("GET", "/state")["documents"]]
    ivo.set_up(owner("POST", "/invites", {"name": "Ivo"})["url"].split("#")[1], agreed=ids)
    login = {"phone": "+43660123456", "pin": "1234"}
    for device in (ben, ivo):
        device("POST", "/tr/connect", login, 403)
        device("GET", "/bank/list", status=403)
        assert set(device("GET", "/state")["off"]) == {"tr", "bank"}
    owner("POST", "/tr/connect", login)
    assert owner("GET", "/bank/list") == ["George"] and owner("GET", "/state")["off"] == []
    ben("PUT", f"/users/{uid(ben)}/allow", {"features": ["bank"]}, 403)
    owner("PUT", f"/users/{uid(ivo)}/allow", {"features": ["bank"]})
    assert ivo("GET", "/bank/list") == ["George"] and ivo("GET", "/state")["off"] == ["tr"]
    assert {u["name"]: u["allow"] for u in owner("GET", "/users")["users"]}["Ivo"] == ["bank"]
    ben("GET", "/bank/list", status=403)
    owner("PUT", "/service", {"off": ["ai", "apps"]})
    ben("POST", "/tr/connect", login)
    ben("POST", "/ai", {"code": "x"}, 403)
    with db.as_user(uid(ben)):
        db.put_secret("ai_key", "x")
        assert not __import__("app.valuation", fromlist=["x"]).ready()


def test_export_can_be_read_by_another_installation(alpha):
    owner, join = alpha
    ben = join("ben")
    ben.add("Rad")
    ben.http.post("/api/import", files={"file": ("a.csv", b"Date,ISIN,Name,Shares,Price\n2026-01-02,DE0007164600,SAP,3,100\n")})
    ben("POST", "/tx", {"amount": 12.5, "name": "Kiosk", "category": "food", "day": quotes.vienna_day()})
    with db.as_user(uid(ben)):
        db.put_secret("ai_key", "SEHR-GEHEIM")
        db.put_secret("tr_session", {"phone": "1"})
        db.q("INSERT INTO accounts(id,name,kind,status) VALUES('b1','Bank','giro','live')")
    saved = ben("GET", "/export")
    assert "ai_key" not in json.dumps(saved) and "tr_session" not in json.dumps(saved) and saved["account"]["consents"]
    cem = join("cem")
    r = cem.http.post("/api/import", files={"file": ("a.json", json.dumps(saved))})
    assert r.status_code == 200, r.text
    again = cem("GET", "/export")
    accounts = {a[0]: a[4] for a in again["tables"]["accounts"]["rows"]}
    assert accounts["b1"] == "reauth" and sorted(accounts.values()).count("file") == 1
    for table in ("trades", "positions", "tx", "assets", "asset_values"):
        assert again["tables"][table] == saved["tables"][table]
    assert cem.http.post("/api/import", files={"file": ("a.json", json.dumps(saved))}).status_code == 400


@pytest.mark.parametrize("change", [
    lambda d: d["tables"]["assets"]["columns"].append("x); DROP TABLE tx; --"), lambda d: d["tables"]["assets"]["rows"][0].append(1),
    lambda d: d["tables"]["assets"]["rows"][0].__setitem__(4, "gestern"), lambda d: d["tables"]["assets"]["rows"][0].__setitem__(5, "viel"),
    lambda d: d["settings"].update(plugins=[{"id": "x"}]), lambda d: d.pop("settings"), lambda d: d.update(tables=[]),
])
def test_broken_export_changes_nothing(change):
    from app import transfer
    db.enter(db.OWNER)
    db.q("INSERT INTO assets(name,category,details,bought,price,created) VALUES('Rad','other','','2025-01-01',10,1)")
    data = transfer.export(db.OWNER)
    db.q("DELETE FROM assets")
    change(data)
    with pytest.raises(importer.ImportFailed):
        importer.run(json.dumps(data).encode())
    assert not db.q("SELECT 1 FROM assets")


def test_people_can_delete_their_account(alpha, monkeypatch):
    owner, join = alpha
    ben, ended = join("ben", password=PASSWORD), []
    user = uid(ben)
    ben.add("Rad")
    db.enter(user)
    db.put("bank_links", {"b1": {"session": "s"}})
    monkeypatch.setattr(bank, "_call", lambda method, path, *a, **k: ended.append((method, path)) or {})
    db.login.q("UPDATE sessions SET strong_at=0")
    ben("DELETE", "/account", status=403)
    db.login.q("UPDATE sessions SET strong_at=?", int(time.time()))
    ben("DELETE", "/account")
    assert ended == [("DELETE", "/sessions/s")] and not list(config.DATA_DIR.glob(f"user-{user}*"))
    for table in ("sessions", "passkeys", "recovery", "consents"):
        assert not db.login.q(f"SELECT 1 FROM {table} WHERE user=?", user)
    ben("GET", "/portfolio", status=401)
    owner("DELETE", "/account", status=400)


def test_only_empty_unused_accounts_disappear(alpha):
    owner, join = alpha
    people = {"leer": join("leer"), "voll": join("voll"), "leer streng": join("ls", password=PASSWORD), "voll streng": join("vs", password=PASSWORD), "aktiv": join("aktiv")}
    ids = {k: uid(d) for k, d in people.items()}
    people["voll"].add("Rad"), people["voll streng"].add("Rad")
    for name in ("leer", "voll", "leer streng", "voll streng"):
        people[name]("POST", "/logout")
    db.login.q("UPDATE users SET created=created-?", 8 * 86400)
    service.tidy()
    assert set(db.users()) == {db.OWNER, ids["voll"], ids["voll streng"], ids["aktiv"]}


def test_too_many_requests_from_one_address(owner, monkeypatch):
    monkeypatch.setattr(auth, "address", lambda request: request.headers["x-test"])
    codes = [owner.http.post("/api/login/begin", headers={"x-test": f"2001:db8::{n:x}"}).status_code for n in range(61)]
    assert codes == [200] * 60 + [429]
    assert owner.http.post("/api/login/begin", headers={"x-test": "2001:db8:1::1"}).status_code == 200


def test_size_limits(alpha, monkeypatch):
    owner, join = alpha

    def endless():
        for _ in range(60):
            yield b"x" * 100_000
    assert owner.http.post("/api/tx", content=endless(), headers={"content-type": "application/json"}).status_code == 413
    monkeypatch.setattr(db, "OPEN_PAGES", 80)
    ben = join("ben")
    for n in range(400):
        r = ben.http.post("/api/assets", json={"name": f"Ding {n}", "category": "other", "bought": "2025-05-02", "price": 1, "details": "x" * 600})
        if r.status_code != 200:
            break
    assert r.status_code == 507 and ben.things()


def test_an_import_cannot_ask_for_thousands_of_prices():
    db.enter(db.OWNER)
    rows = "\n".join(f"2026-01-02,DE{n:09d}{n % 10},X,1,1" for n in range(600))
    with pytest.raises(importer.ImportFailed, match="500"):
        importer.run(("Date,ISIN,Name,Shares,Price\n" + rows).encode())
    assert not db.q("SELECT 1 FROM instruments")


def test_same_price_is_asked_only_once(monkeypatch):
    asked = []
    answer = {"chart": {"result": [{"meta": {"regularMarketPrice": 1, "currency": "EUR"}, "indicators": {"quote": [{}]}}]}}
    monkeypatch.setattr(quotes, "_get", lambda path, **k: asked.append(path) or answer)
    assert quotes.chart("SAP.DE", "5d") == quotes.chart("SAP.DE", "5d") and len(asked) == 1
    quotes.chart("SAP.DE", "5y")
    assert len(asked) == 2


@pytest.mark.parametrize("kind", service.KINDS)
def test_drafts_cannot_be_published_unread(owner, kind):
    drafts = Path(service.__file__).parent / "static" / "drafts"
    texts = {lang: (drafts / f"{kind}-{lang}.txt").read_text("utf-8") for lang in ("de", "en")}
    owner("PUT", f"/service/documents/{kind}", texts, 400)
    assert len(texts["de"].split("\n\n")) == len(texts["en"].split("\n\n"))


def test_new_people_start_with_the_portfolio_only(alpha, monkeypatch):
    owner, join = alpha
    ben, cem = join("ben"), join("cem", password=PASSWORD)
    assert owner("GET", "/portfolio")["areas"] == ["daily", "things", "friends"]
    assert ben("GET", "/portfolio")["areas"] == cem("GET", "/portfolio")["areas"] == []
    ben("PUT", "/areas", {"on": ["things"]})
    ben("PUT", "/areas", {"on": ["x"]}, 422)
    assert ben("GET", "/portfolio")["areas"] == ["things"]
    # Ein neuer Login für ein bestehendes Konto ändert die Auswahl nicht.
    ids = [d["id"] for d in owner("GET", "/state")["documents"]]
    Device("ben2").set_up(owner("POST", "/invites", {"user": uid(ben)})["url"].split("#")[1], agreed=ids)
    with db.as_user(2):
        assert db.get("areas") == ["things"]
        importer.run("Datum;Betrag;Text\n01.02.2026;-5,00;Kiosk\n".encode(), balance=1)
        assert db.get("areas") == ["daily", "things"]


def test_ai_gets_nothing_from_a_hidden_area(monkeypatch):
    from app import areas, review, spending, valuation
    db.enter(db.OWNER)
    monkeypatch.setattr(valuation, "ready", lambda: True)
    monkeypatch.setattr(spending.anthropic, "Anthropic", lambda **k: pytest.fail("Anfrage an die KI"))
    monkeypatch.setattr(review, "start", lambda month: pytest.fail("Anfrage an die KI"))
    monkeypatch.setattr(review, "first_month", lambda: "2000-01")
    monkeypatch.setattr(quotes, "vienna_day", lambda *a: "2026-12-22")
    spending.add("cash", [{"id": "1", "day": "2026-11-02", "amount": -5, "name": "Unbekannt", "mcc": "1234"}])
    db.q("UPDATE tx SET account='b1', source='none'")
    areas.choose(["things"])
    assert spending.sort_unknown() == 0
    review.refresh()
