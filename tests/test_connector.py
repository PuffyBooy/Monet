"""Connector: Verbinden, Rechte, getrennte Daten und das Protokoll mit einem echten MCP-Client."""
import base64
import hashlib
import json
import time
from urllib.parse import parse_qs, urlsplit

import anyio
import httpx2
import pytest
from mcp.client import Client
from mcp.client.streamable_http import streamable_http_client

from app import config, connector, db, main, oauth
from test_users import PASSWORD, passkeys, two  # noqa: F401

BACK = "https://claude.ai/api/mcp/auth_callback"
VERIFIER = "v" * 50
CHALLENGE = base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).rstrip(b"=").decode()


def register(device, *uris, name="Claude"):
    return device.http.post("/oauth/register", json={"client_name": name, "redirect_uris": uris or [BACK]}, headers={"origin": ""})


def ask(client: str, **changes) -> dict:
    return {"client_id": client, "redirect_uri": BACK, "response_type": "code", "code_challenge": CHALLENGE, "code_challenge_method": "S256",
            "state": "s&1", "scope": "read write", "resource": oauth.resource()} | changes


def token(device, status=200, **form):
    r = device.http.post("/oauth/token", data=form, headers={"origin": ""})
    assert r.status_code == status, r.text
    return r.json()


def exchange(device, client: str, url: str, status=200, **changes):
    code = parse_qs(urlsplit(url).query)["code"][0]
    return token(device, status, **{"grant_type": "authorization_code", "code": code, "client_id": client, "redirect_uri": BACK, "code_verifier": VERIFIER} | changes)


def connect(device, write=True) -> dict:
    client = register(device).json()["client_id"]
    url = device("POST", "/apps/allow", ask(client) | {"write": write})["url"]
    return exchange(device, client, url) | {"client": client}


def user_of(answer: dict):
    return oauth.bearer("Bearer " + answer["access_token"])


def run(app, tool, /, **arguments):
    text, failed = connector.call(app, tool, arguments)
    assert not failed, text
    return json.loads(text)


def test_connecting_the_way_claude_does(two):
    anna, _ = two
    server = anna.http.get("/.well-known/oauth-authorization-server").json()
    assert anna.http.get("/.well-known/oauth-protected-resource/mcp").json()["resource"] == config.ORIGIN + "/mcp"
    assert server["code_challenge_methods_supported"] == ["S256"] and server["issuer"] == config.ORIGIN
    client = register(anna).json()["client_id"]
    assert anna("POST", "/apps/check", ask(client)) == {"name": "Claude", "host": "claude.ai", "local": False, "write": True, "strict": False}
    url = anna("POST", "/apps/allow", ask(client) | {"write": False})["url"]
    query = parse_qs(urlsplit(url).query)
    assert url.startswith(BACK + "?") and query["state"] == ["s&1"] and query["iss"] == [config.ORIGIN]
    answer = exchange(anna, client, url)
    assert answer["scope"] == "read" and answer["token_type"] == "Bearer"
    assert exchange(anna, client, url, 400) == {"error": "invalid_grant"}  # Der Code gilt nur einmal.
    assert [a["name"] for a in anna("GET", "/apps")["apps"]] == ["Claude"]
    assert "access_denied" in anna("POST", "/apps/deny", ask(client))["url"]


def test_wrong_requests_never_lead_back_to_the_app(two):
    anna, _ = two
    client = register(anna).json()["client_id"]
    for change in ({"client_id": "x"}, {"client_id": db.encrypt("x")}, {"redirect_uri": "https://böse.example/"}, {"redirect_uri": BACK + "/x"}, {"code_challenge_method": "plain"},
                   {"code_challenge": ""}, {"response_type": "token"}, {"resource": "https://andere.example/mcp"}):
        anna("POST", "/apps/check", ask(client, **change), 400)
        anna("POST", "/apps/allow", ask(client, **change) | {"write": True}, 400)
    for uri in ("javascript:alert(1)", "http://claude.ai/x", "https://a@b.example/", "data:text/html,x", "https://x.example/#a", "", "//x.example"):
        assert register(anna, uri).status_code == 400, uri


def test_programs_on_the_own_device_may_change_the_port(two):
    anna, _ = two
    client = register(anna, "http://localhost/callback").json()["client_id"]
    assert anna("POST", "/apps/check", ask(client, redirect_uri="http://localhost:3118/callback"))["local"]
    anna("POST", "/apps/check", ask(client, redirect_uri="http://localhost:3118/other"), 400)
    anna("POST", "/apps/check", ask(client, redirect_uri="http://127.0.0.1:3118/callback"), 400)


def test_code_needs_the_right_app_and_proof(two):
    anna, _ = two
    client, other = register(anna).json()["client_id"], register(anna, name="Andere").json()["client_id"]
    for wrong in ({"code_verifier": "x" * 50}, {"client_id": other}, {"redirect_uri": BACK + "x"}):
        url = anna("POST", "/apps/allow", ask(client) | {"write": True})["url"]
        exchange(anna, client, url, 400, **wrong)
        exchange(anna, client, url, 400)
    assert anna("GET", "/apps")["apps"] == []


def test_refresh_rotates_and_reuse_ends_the_connection(two, monkeypatch):
    anna, _ = two
    first = connect(anna)
    again = {"grant_type": "refresh_token", "client_id": first["client"]}
    token(anna, 400, **again | {"client_id": "x"}, refresh_token=first["refresh_token"])
    second = token(anna, **again, refresh_token=first["refresh_token"])
    token(anna, **again, refresh_token=first["refresh_token"])  # Antwort verloren, kurz danach noch einmal.
    assert user_of(second)["user"] == db.OWNER and oauth.bearer("Bearer " + second["refresh_token"]) is None
    db.login.q("UPDATE app_tokens SET used=used-3600 WHERE used IS NOT NULL")
    token(anna, 400, **again, refresh_token=first["refresh_token"])
    assert user_of(second) is None and anna("GET", "/apps")["apps"] == []


def test_access_ends(two):
    anna, _ = two
    first, second = connect(anna), connect(anna)
    db.login.q("UPDATE app_tokens SET until=? WHERE kind='access' AND app=1", int(time.time()) - 1)
    assert user_of(first) is None and user_of(second)
    anna("DELETE", "/apps/2")
    assert user_of(second) is None
    token(anna, 400, grant_type="refresh_token", client_id=second["client"], refresh_token=second["refresh_token"])
    anna.http.cookies.clear()
    assert anna.http.get("/api/portfolio", headers={"authorization": "Bearer " + connect(two[1])["access_token"]}).status_code == 401


def test_apps_only_reach_their_own_user(two):
    anna, ben = two
    anna.add("Annas Rad")
    ben.add("Bens Uhr")
    a, b = user_of(connect(anna)), user_of(connect(ben))
    assert [x["name"] for x in run(a, "belongings")["belongings"]] == ["Annas Rad"]
    assert [x["name"] for x in run(b, "belongings")["belongings"]] == ["Bens Uhr"]
    ben("DELETE", f"/apps/{a['id']}")
    assert len(anna("GET", "/apps")["apps"]) == 1
    anna("DELETE", f"/users/{b['user']}")
    assert db.login.one("SELECT COUNT(*) n FROM apps")["n"] == 1


def test_read_only_apps_cannot_write(two):
    anna, _ = two
    app = user_of(connect(anna, write=False))
    for name, t in connector.TOOLS.items():
        if t["write"]:
            assert connector.call(app, name, {})[1]
    assert run(app, "savings_goals")["goals"] == []


def test_writing(two):
    anna, _ = two
    app = user_of(connect(anna))
    paid = run(app, "add_cash_payment", name="Kaffee", amount=-3.2, category="eat")["id"]
    found = run(app, "transactions", search="kaff")
    assert found["count"] == 1 and found["sum"] == -3.2 and found["transactions"][0]["id"] == paid
    run(app, "set_category", id=paid, category="fun")
    assert run(app, "transactions", category="fun")["count"] == 1 and run(app, "transactions", start="2099-01-01")["count"] == 0
    run(app, "set_budget", category="fun", limit=50)
    assert run(app, "spending_summary")["categories"][0]["budget"] == 50
    run(app, "delete_cash_payment", id=paid)
    assert connector.call(app, "delete_cash_payment", {"id": paid}) == ("Diese Barzahlung gibt es nicht.", True)
    run(app, "save_savings_goal", name="Rad", target=900, source="own", saved=100)
    goal = run(app, "savings_goals")["goals"][0]
    run(app, "save_savings_goal", id=goal["id"], name="Rennrad", target=1200, source="pick", steps=[{"amount": 1500}], parts=[{"account": "cash"}])
    assert run(app, "savings_goals")["goals"][0]["steps"] == [{"name": "", "amount": 1500}]
    assert connector.call(app, "save_savings_goal", {"name": "X", "target": 1, "source": "pick", "parts": [{"account": "weg"}]}) == ("Eines dieser Konten gibt es nicht.", True)
    assert run(app, "savings_goals")["goals"][0]["name"] == "Rennrad"
    run(app, "delete_savings_goal", id=goal["id"])
    thing = run(app, "save_belonging", name="Uhr", category="watch", bought="2025-01-01", price=300)["id"]
    run(app, "set_belonging_value", id=thing, value=250)
    assert run(app, "belongings")["belongings"][0]["value"] == 250
    run(app, "delete_belonging", id=thing)
    for name, wrong in (("add_cash_payment", {"name": "x", "amount": 1, "category": "nix"}), ("set_belonging_value", {"id": 99, "value": 1}), ("transactions", {"limit": 9999}),
                        ("overview", {"extra": 1}), ("save_belonging", {"name": "x", "category": "watch", "bought": "2099-01-01", "price": 1}), ("nix", {})):
        assert connector.call(app, name, wrong)[1], name


def test_every_tool_answers_without_data(two):
    app = user_of(connect(two[0]))
    for name in ("overview", "positions", "history", "spending_summary", "transactions", "x_ray", "belongings", "savings_goals", "calendar", "daily_recap"):
        run(app, name)
    assert connector.call(app, "monthly_recap", {})[1]


def test_strict_encryption_opens_with_the_apps_own_key(two):
    _, ben = two
    lost = connect(ben)
    ben.add("Bens Uhr")
    ben("PUT", "/privacy", {"strict": True, "password": PASSWORD})
    assert user_of(lost) is None  # Mit dem alten Schlüssel wäre nichts mehr zu lesen.
    answer = connect(ben)
    db.lock(2)
    with pytest.raises(db.Locked), db.as_user(2):
        db.one("SELECT 1")
    answer = token(ben, grant_type="refresh_token", client_id=answer["client"], refresh_token=answer["refresh_token"])
    assert run(user_of(answer), "belongings")["belongings"][0]["name"] == "Bens Uhr"
    stored = "".join(str(tuple(r)) for t in db.APP_TABLES for r in db.login.q(f"SELECT * FROM {t}"))
    assert answer["access_token"] not in stored and answer["refresh_token"] not in stored


@pytest.mark.parametrize("mode", ["legacy", "auto"])
def test_a_real_client(two, mode):
    anna, _ = two
    key = connect(anna, write=False)["access_token"]
    anna.add("Annas Rad")

    async def talk():
        async with connector.endpoint.running():
            http = httpx2.AsyncClient(transport=httpx2.ASGITransport(main.app), base_url=config.ORIGIN, headers={"authorization": "Bearer " + key})
            async with http, Client(streamable_http_client(oauth.resource(), http_client=http), mode=mode) as client:
                tools = (await client.list_tools()).tools
                assert {t.name for t in tools} == {n for n, t in connector.TOOLS.items() if not t["write"]} and all(t.annotations.read_only_hint for t in tools)
                answer = await client.call_tool("belongings", {})
                assert "Annas Rad" in answer.content[0].text and not answer.is_error
                assert (await client.call_tool("set_budget", {"category": "fun", "limit": 5})).is_error
    anyio.run(talk)


def test_door(two):
    anna, _ = two
    key = {"authorization": "Bearer " + connect(anna)["access_token"]}
    r = anna.http.post("/mcp", json={})
    assert r.status_code == 401 and "oauth-protected-resource/mcp" in r.headers["www-authenticate"]
    assert anna.http.post("/mcp", json={}, headers={"authorization": "Bearer x"}).status_code == 401
    assert anna.http.post("/mcp", json={}, headers=key | {"origin": "https://other.example"}).status_code == 403
