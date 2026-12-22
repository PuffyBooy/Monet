import json
from datetime import date, timedelta
from types import SimpleNamespace as NS

import pytest

from app import analysis, areas, calculator, db, quotes, spending, transfer, valuation

ago = lambda n: (date.fromisoformat(quotes.vienna_day()) - timedelta(days=n)).isoformat()


def answer(headline="Alles ruhig.", text="", rows=(), more=()):
    return {"headline": headline, "sections": [{"title": "Lage", "text": text, "rows": list(rows)}] if text or rows else [], "next": list(more)}


def says(a):
    return NS(stop_reason="end_turn", content=[NS(type="text", text=json.dumps(a))])


def uses(*calls):
    return NS(stop_reason="tool_use", content=[NS(type="tool_use", id=f"t{i}", name=n, input=k) for i, (n, k) in enumerate(calls)])


@pytest.fixture
def claude(monkeypatch):
    """Spielt vorbereitete Antworten ab und merkt sich, was hinausgegangen ist."""
    sent, script = [], []

    def create(**k):
        sent.append(json.loads(json.dumps(k, default=vars)))
        reply = script.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply
    monkeypatch.setattr(analysis.anthropic, "Anthropic", lambda **k: NS(beta=NS(messages=NS(create=create))))
    monkeypatch.setattr(db, "spawn", lambda target, *args: target(*args))
    db.put_secret("ai_key", "x")
    return NS(sent=sent, script=script)


def fill():
    db.q("INSERT INTO accounts(id,name,cash) VALUES('tr','TR',500)")
    db.q("INSERT INTO accounts(id,name,cash,kind) VALUES('g','Giro',777,'giro')")
    db.q("INSERT INTO instruments VALUES('A','Alpha','stock','A')")
    db.q("INSERT INTO positions VALUES('tr','A',10,100)")
    db.q("INSERT INTO prices VALUES('A',150,150,1,'tr')")
    spending.add("g", [{"id": "1", "day": ago(0), "amount": -40, "name": "Peter Muster", "note": "AT61 1904 3002"}, {"id": "2", "day": ago(0), "amount": -25.5, "name": "BILLA DANKT", "mcc": "5411"},
                       {"id": "3", "day": ago(0), "amount": -9, "name": "Berta", "category": "eat"}, {"id": "4", "day": ago(0), "amount": 900, "name": "Firma Geheim"}])


def test_answer_from_the_own_numbers(claude):
    fill()
    claude.script += [uses(("overview", {}), ("calculate", {"expression": "2000 * 0.7", "assumptions": {"Rückgang in %": 30}})),
                      says(answer("Dein Depot wäre dann 1.400 € wert.", "Heute sind es 2.000 €, minus 30 %.", [{"label": "Heute", "value": 2000, "unit": "eur"}], ["Und bei 50 %?"]))]
    thread = analysis.start("Was, wenn die Börse einbricht?", None)
    turn = analysis.view(thread)["turns"][0]
    assert turn["answer"]["headline"].startswith("Dein Depot") and not turn["answer"]["unproven"] and turn["answer"]["assumptions"] == {"Rückgang in %": 30}
    results = claude.sent[1]["messages"][-1]["content"]
    assert [r["is_error"] for r in results] == [False, False] and json.loads(results[1]["content"]) == {"result": 1400}
    assert len(claude.sent) == 2 and not analysis.view(thread)["running"]


def test_invented_numbers_are_sent_back_and_then_marked(claude):
    fill()
    claude.script += [says(answer("Du verlierst 4.321 €."))] * 2 + [says(answer("Das kann ich nicht sagen."))]
    assert analysis.view(analysis.start("Wie viel verliere ich?", None))["turns"][0]["answer"]["unproven"] == []
    assert "4.321 €" in claude.sent[1]["messages"][-1]["content"]
    claude.script += [says(answer("Du verlierst 4.321 €.", rows=[{"label": "X", "value": 17.3, "unit": "percent"}]))] * 3
    assert analysis.view(analysis.start("Und jetzt?", None))["turns"][0]["answer"]["unproven"] == ["4.321 €", "X: 17.3"]


def test_no_names_of_people_leave(claude):
    fill()
    claude.script += [uses(("transactions", {"limit": 50}), ("spending_summary", {}), ("monthly_recap", {})), says(answer())]
    analysis.start("Wofür gebe ich Geld aus?", None)
    text = json.dumps(claude.sent, ensure_ascii=False)
    assert "Billa" in text and "25.5" in text
    for private in ("Muster", "Berta", "Geheim", "1904"):
        assert private not in text


def test_areas_that_are_off_stay_private(claude):
    fill()
    areas.choose([])
    claude.script += [uses(("overview", {}), ("transactions", {}), ("belongings", {}), ("history", {})), says(answer())]
    analysis.start("Überblick bitte", None)
    assert {"transactions", "belongings", "spending_summary"}.isdisjoint(t["name"] for t in claude.sent[0]["tools"])
    results = claude.sent[1]["messages"][-1]["content"]
    assert [r["is_error"] for r in results] == [False, True, True, False]
    assert "777" not in str(results) and "net_worth" not in str(results)


def test_nothing_can_be_changed():
    writes = {n for n, t in analysis.connector.TOOLS.items() if t["write"]}
    assert not writes & {t["name"] for t in analysis._tools()}


def test_follow_up_failure_and_retry(claude):
    fill()
    claude.script += [says(answer("Ruhig.")), ValueError(), says(answer("Weiter ruhig."))]
    thread = analysis.start("Erste Frage", None)
    assert analysis.start("Zweite Frage", thread) == thread
    assert [bool(t["error"]) for t in analysis.view(thread)["turns"]] == [False, True]
    analysis.start("Zweite Frage", thread)
    assert [t["answer"]["headline"] for t in analysis.view(thread)["turns"]] == ["Ruhig.", "Weiter ruhig."]
    assert [m["role"] for m in claude.sent[-1]["messages"]] == ["user", "assistant", "user"]
    assert analysis.listing()["threads"][0] | {"at": 0} == {"id": thread, "question": "Erste Frage", "at": 0, "count": 2}
    with pytest.raises(valuation.Unavailable):
        analysis.start("Gibt es nicht", 99)
    analysis.remove(thread)
    assert analysis.view(thread) is None


def test_interrupted_by_a_restart():
    db.q("INSERT INTO analyses VALUES(1,1,'Frage',1,NULL)")
    assert "unterbrochen" in analysis.view(1)["turns"][0]["error"]


def test_only_after_a_key_and_not_without_end(claude):
    db.put("analysis_used", {quotes.vienna_day(): analysis.MAX_PER_DAY})
    with pytest.raises(valuation.Unavailable):
        analysis.start("Frage", None)
    db.delete("analysis_used")
    claude.script += [uses(("overview", {}))] * analysis.MAX_REQUESTS
    assert "nicht fertig" in analysis.view(analysis.start("Frage", None))["turns"][0]["error"]
    db.delete("ai_key")
    with pytest.raises(valuation.Unavailable):
        analysis.start("Frage", None)


def test_another_model_took_over():
    parts = [NS(type=t, n=i) for i, t in enumerate(("thinking", "text", "tool_use", "fallback", "thinking", "tool_use"))]
    assert [b.n for b in analysis._echo(parts)] == [1, 3, 4, 5] and analysis._echo(parts[:3]) == parts[:3]


def test_calculator():
    ledger = calculator.Ledger()
    ledger.hear("Ich habe 3.691,00 € und spare 650 im Monat bei 7 %")
    assert ledger.calculate("3691 + 650 * 12") == 11491 and ledger.calculate("sqrt(11491 / 100)") == 10.7196
    assert ledger.calculate("3691 * 1.07 ** 2") == pytest.approx(4225.83, abs=.01)
    for bad in ("4711 + 1", "__import__('os')", "3691 .real", "12 ** 12 ** 12", "1 / 0", "(0 - 1) ** (1 / 2)", "True + 1", "'a' * 9", "3691 +", "[1][0]", "-" * 390 + "1a"):
        with pytest.raises(calculator.Wrong):
            ledger.calculate(bad)


def test_rounding_is_no_invention():
    ledger = calculator.Ledger()
    ledger.learn({"a": 3691.4, "share": .1234, "b": 85000})
    assert not ledger.unproven("Das sind 3.691 €, rund 3.700 €, also 12,3 % von 85.000 €.", "de")
    assert ledger.unproven("Fast 4.000 € und 13 %.", "de") == ["4.000 €", "13 %"]
    assert not ledger.unproven("That is €3,691.40 or 12%.", "en")


def test_risk_and_forecast():
    fill()
    assert analysis.risk()["portfolio_with_todays_holdings_over_last_year"] is None
    db.executemany("INSERT INTO closes VALUES('A',?,?)", [(ago(100 - i), 100 if i < 50 else 80) for i in range(100)])
    r = analysis.risk()
    assert r["positions"][0]["largest_fall_percent"] == -20 and r["portfolio_with_todays_holdings_over_last_year"]["largest_fall_percent"] == pytest.approx(-13.3, abs=.1)
    assert r["part_of_portfolio_covered"] == 1
    f = analysis.forecast(1000, 100, 0, 2000, None)
    assert f["months_to_target"] == 10 and analysis.forecast(1000, 100, 0, None, 1)["value_after_years"] == 2200
    assert analysis.forecast(1000, 0, 0, 2000, None)["months_to_target"] is None and analysis.forecast(9, 0, 0, 5, None)["months_to_target"] == 0


def test_analyses_move_with_the_data():
    db.q("INSERT INTO analyses VALUES(1,1,'Frage',1,NULL)")
    data = json.loads(json.dumps(transfer.export(db.OWNER)))
    db.q("DELETE FROM analyses")
    transfer.restore(data)
    assert db.one("SELECT question FROM analyses")["question"] == "Frage"
