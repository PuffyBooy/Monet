import time
from datetime import date, timedelta
from types import SimpleNamespace as NS

import pytest

from app import assets, db, engine, quotes, valuation

ANSWER = {"value": 4200, "low": 3800, "high": 4600, "in_12_months": 3800, "confidence": "mittel", "reason": "Test.",
          "sources": ["https://a.at/1", "https://erfunden.at"]}


def ago(n):
    return (date.fromisoformat(quotes.vienna_day()) - timedelta(days=n)).isoformat()


def bike(days=100, price=5000):
    return assets.save(None, "Motorrad", "vehicle", "Baujahr 2020", ago(days), price)


def wait(aid):
    for _ in range(100):
        if not valuation.status(aid)["running"]:
            return
        time.sleep(.02)
    raise AssertionError("läuft noch")


def test_value_is_spread_between_known_values():
    aid = bike()
    at = assets.timeline()
    assert at(ago(101)) == (0, 0) and at(ago(0)) == (5000, 5000)
    assets.set_value(aid, 4000, "manual")
    at = assets.timeline()
    assert at(ago(50))[0] == pytest.approx(4500)
    assert assets.listing()[0]["gain"] == pytest.approx(-1000)


def test_net_worth_and_history_include_assets():
    bike()
    db.q("INSERT INTO snapshots VALUES(?,?,?)", int(time.time()), 1000, 900)
    p = engine.portfolio()
    assert p["net"] == p["total"] + 5000
    assert engine.history("3M")[-1]["value"] == 6000
    assert engine.history("3M", False)[-1]["value"] == 1000


def test_new_purchase_date_replaces_the_old_one():
    aid = bike()
    assets.save(aid, "Motorrad", "vehicle", "", ago(10), 3000)
    assert assets.detail(aid)["series"][0] == {"t": ago(10), "value": 3000}


@pytest.fixture
def claude(monkeypatch):
    calls = []

    def create(**k):
        calls.append(k)
        if len(calls) == 1:
            hit = NS(type="web_search_tool_result", content=[NS(url="https://a.at/1")])
            return NS(stop_reason="pause_turn", content=[hit], container=NS(id="c1"))
        import json
        return NS(stop_reason="end_turn", content=[NS(type="text", text=json.dumps(ANSWER))], container=None)

    monkeypatch.setattr(valuation.anthropic, "Anthropic", lambda **k: NS(beta=NS(messages=NS(create=create))))
    db.put_secret("ai_key", "geheim")
    return calls


def test_estimate_is_saved_with_real_sources_only(claude):
    aid = bike()
    valuation.start(aid)
    wait(aid)
    a = assets.detail(aid)
    assert valuation.status(aid)["error"] is None
    assert a["value"] == 4200 and a["source"] == "ai" and a["estimate"]["sources"] == ["https://a.at/1"]
    assert claude[1]["container"] == "c1" and len(claude[1]["messages"]) == 2
    assert "geheim" not in str(claude) and "geheim" not in db.get("ai_key")


def test_big_automatic_jump_is_only_suggested(claude):
    aid = bike()
    assets.set_value(aid, 9000, "manual")
    db.q("UPDATE assets SET estimate='{}'")
    valuation.refresh()
    wait(aid)
    a = assets.detail(aid)
    assert a["value"] == 9000 and a["estimate"]["adopted"] is False


@pytest.mark.parametrize("bad", [{"value": 0}, {"low": 5000}, {"in_12_months": 99999}])
def test_nonsense_is_refused(bad):
    with pytest.raises(valuation.Unavailable):
        valuation.check(ANSWER | bad, set())


def test_daily_limit(claude):
    aid = bike()
    db.put("ai_used", {quotes.vienna_day(): valuation.MAX_PER_DAY})
    with pytest.raises(valuation.Unavailable, match="Morgen"):
        valuation.start(aid)


def test_note_is_kept_and_reaches_the_next_estimate(claude):
    aid = bike()
    valuation.start(aid)
    wait(aid)
    valuation.start(aid, note="3.000 km mehr")
    wait(aid)
    asked = claude[-1]["messages"][0]["content"]
    assert "3.000 km mehr" in asked and "Letzte Schätzung" in asked and "3.000 km mehr" in assets.detail(aid)["details"]
    db.put("ai_used", {quotes.vienna_day(): valuation.MAX_PER_DAY})
    with pytest.raises(valuation.Unavailable):
        valuation.start(aid, note="geht nicht")
    assert "geht nicht" not in assets.detail(aid)["details"]


def test_estimate_is_renewed_every_week(claude):
    aid = bike()
    valuation.start(aid)
    wait(aid)
    asked = len(claude)
    for days, more in ((6, 0), (8, 1)):
        db.q("UPDATE assets SET tried=?", int(time.time()) - days * 86400)
        valuation.refresh()
        wait(aid)
        assert len(claude) == asked + more
