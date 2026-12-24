"""Hochrechnung der Wertpapiere: Monatskurse laden, je Titel rechnen, zusammenführen."""
import math
import random
from datetime import datetime

import pytest

from app import db, outlook, quotes


def own(isin, kind="etf", qty=1):
    db.q("INSERT INTO instruments VALUES(?,?,?,?)", isin, isin, kind, isin + ".DE")
    db.q("INSERT INTO positions(account,isin,qty) VALUES('tr',?,?)", isin, qty)
    db.q("INSERT INTO prices VALUES(?,100,100,0,'test')", isin)


def months(count, growth=.005, spread=.04, seed=1):
    """count Monate bis Ende 2025."""
    rnd, level, out = random.Random(seed), 100.0, {}
    for n in range(count):
        m = 2026 * 12 - count + n
        out[f"{m // 12}-{m % 12 + 1:02d}"] = level
        level *= math.exp(rnd.gauss(growth, spread))
    return out


def answer(stamps, closes, currency="EUR", **more):
    return {"chart": {"result": [{"meta": {"currency": currency, "exchangeTimezoneName": "Europe/Berlin"},
                                  "timestamp": [int(datetime(*s, 12).timestamp()) for s in stamps], "indicators": {"quote": [{"close": closes}], **more}}]}}


def test_months_use_distributions_and_euro_and_skip_the_running_month(monkeypatch):
    today = datetime.fromisoformat(quotes.vienna_day())
    days = [(2025, 1, 1), (2025, 2, 1), (2025, 3, 1), (today.year, today.month, 1)]

    def fake(path, **params):
        assert params["interval"] == "1mo" and params["period1"] == 0
        if "EURUSD" in path:
            return answer(days, [1.0, 2.0, None, 2.0], "USD")
        return answer(days, [10, 10, 10, 10], "USD", adjclose=[{"adjclose": [8, 9, 10, 10]}])
    monkeypatch.setattr(quotes, "_get", fake)
    assert quotes.months("X") == {"2025-01": 8, "2025-02": 4.5}


def test_months_load_once_and_failures_try_again_next_day(monkeypatch):
    own("A"), own("B")
    asked, day = [], ["2026-03-10"]

    def fake(symbol):
        asked.append(symbol)
        if symbol == "B.DE":
            raise OSError
        return {"2026-01": 1.0, "2026-02": 2.0}
    monkeypatch.setattr(quotes, "months", fake)
    monkeypatch.setattr(quotes, "vienna_day", lambda *a: day[0])
    outlook.refresh(), outlook.refresh()
    assert sorted(asked) == ["A.DE", "B.DE"] and len(db.q("SELECT * FROM month_closes")) == 2
    day[0] = "2026-03-11"
    outlook.refresh()
    assert asked[2:] == ["B.DE"]
    day[0] = "2026-04-10"
    db.q("DELETE FROM positions WHERE isin='B'")
    outlook.refresh()
    assert asked[3:] == ["A.DE"] and list(db.get("months_at")) == ["A"]


def test_a_failed_reload_keeps_the_old_months(monkeypatch):
    own("A")
    db.q("INSERT INTO month_closes VALUES('A','2026-01',1)")
    monkeypatch.setattr(quotes, "months", lambda s: (_ for _ in ()).throw(OSError()))
    outlook.refresh()
    assert len(db.q("SELECT * FROM month_closes")) == 1


def test_errors_in_prices_and_gaps_do_not_count():
    steps = outlook.moves({"2025-01": 100, "2025-02": 110, "2025-03": 11, "2025-04": 12, "2025-08": 20}, "stock")
    assert set(steps) == {"2025-02", "2025-04"}


def test_long_history_shows_its_own_swing_and_short_history_the_usual_one():
    calm, wild = (outlook.title(outlook.moves(months(200, spread=s), "stock"), "stock") for s in (.03, .12))
    assert .09 < calm["swing"] < .16 and .35 < wild["swing"] < .48
    short = outlook.title(outlook.moves(months(4), "stock"), "stock")
    assert short["swing"] == .3 and short["years"] == 0 and short["fall"] is None
    assert wild["fall"] < calm["fall"] < 0


def test_past_gains_move_the_expected_return_only_a_little():
    slow, fast = (outlook.title(outlook.moves(months(120, growth=g), "etf"), "etf")["mean"] for g in (0, .02))
    assert slow < fast < slow + .1 and .03 < slow and fast < .15


def test_crypto_gets_no_return_and_strong_swings_never_a_loss():
    found = outlook.title(outlook.moves(months(120, growth=.05, spread=.2), "crypto"), "crypto")
    assert found["mean"] == 0 and outlook.growth(found["mean"], found["swing"]) == 0


def test_different_securities_swing_less_together():
    def one(seed):
        steps = outlook.moves(months(200, seed=seed), "etf")
        return outlook.title(steps, "etf") | {"steps": steps, "value": 100}
    a, b = one(1), one(2)
    assert outlook.together([a, b])["swing"] < .85 * min(a["swing"], b["swing"])
    assert outlook.together([a, dict(a)])["swing"] == pytest.approx(a["swing"], rel=.06)


def test_each_depot_lists_its_securities():
    own("A", qty=3), own("B", "crypto")
    db.executemany("INSERT INTO month_closes VALUES('A',?,?)", list(months(200).items()))
    found = outlook.depots()["tr"]
    assert [t["name"] for t in found["titles"]] == ["A", "B"] and 16 < found["titles"][0]["years"] < 17
    assert 0 < found["growth"] < 4 and found["titles"][1]["swing"] == 75
