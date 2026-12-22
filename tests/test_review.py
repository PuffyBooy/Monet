import json
import time
from datetime import date, timedelta

import pytest

from app import dates, db, engine, goals, quotes, review, spending, valuation

TODAY = date.fromisoformat(quotes.vienna_day())
ago = lambda n: (TODAY - timedelta(days=n)).isoformat()


def own(isin="A", name="Alpha", kind="stock", qty=10, price=None, prev=None, days_ago=0):
    db.q("INSERT OR IGNORE INTO accounts(id,name,cash) VALUES('tr','TR',0)")
    db.q("INSERT INTO instruments VALUES(?,?,?,?)", isin, name, kind, isin)
    db.q("INSERT INTO positions VALUES('tr',?,?,?)", isin, qty, 100)
    if price:
        db.q("INSERT INTO prices VALUES(?,?,?,?,'tr')", isin, price, prev, int(time.time()) - days_ago * 86400)


def closes(isin, values):
    db.executemany("INSERT INTO closes VALUES(?,?,?)", [(isin, d, v) for d, v in values.items()])


def trade(isin, day, qty, price=100):
    db.q("INSERT INTO trades(account,day,isin,qty,price) VALUES('tr',?,?,?,?)", day, isin, qty, price)


def test_day_uses_quantity_of_the_evening_before():
    own(qty=10)
    trade("A", ago(20), 4)
    trade("A", ago(3), 6)
    closes("A", {ago(5): 100, ago(4): 110, ago(3): 121, ago(2): 110})
    closes("^GDAXI", {ago(4): 100, ago(3): 101})
    d = review.day(ago(3))
    assert d["change"] == 44 and d["top"][0]["pct"] == pytest.approx(10) and not d["flop"]
    assert next(m for m in d["marks"] if m["name"] == "DAX")["pct"] == pytest.approx(1)
    assert d["prev"] == ago(4) and d["next"] == ago(2)
    assert review.day(ago(2))["change"] == -110 and review.day()["day"] == ago(2)


def test_day_live_matches_overview_and_weekend_shows_friday():
    own(price=102, prev=100)
    closes("A", {ago(1): 100, ago(2): 99})
    trade("A", ago(9), 10)
    d = review.day()
    assert d["live"] and d["change"] == engine.portfolio()["day"] == 20
    db.q("UPDATE prices SET ts=ts-200000")
    own("C", "Coin", "crypto", 1, 50, 40)
    assert review.day()["day"] == ago(1)


def test_day_without_data():
    assert review.day() == {"day": None}


def test_dividends_are_projected_and_pending():
    own(qty=10)
    trade("A", ago(200), 10)
    db.executemany("INSERT INTO dividends VALUES('A',?,?)", [(ago(d), a) for d, a in ((280, .2), (190, .2), (100, .2), (9, .25))])
    c = dates.calendar()
    waiting = [e for e in c["events"] if e.get("ex")]
    assert len(waiting) == 1 and waiting[0]["amount"] == 2.5
    assert len(c["events"]) == 5 and c["dividends"] == 12.5
    assert all(date.fromisoformat(e["day"]).weekday() < 5 for e in c["events"] if not e.get("ex"))
    spending.add("tr", [{"id": "1", "day": ago(1), "amount": 2.1, "name": "Dividende Alpha", "category": "income"}])
    assert not [e for e in dates.calendar()["events"] if e.get("ex")]


def test_no_pending_dividend_when_bought_after_ex_day():
    own(qty=10)
    trade("A", ago(5), 10)
    db.q("INSERT INTO dividends VALUES('A',?,1)", ago(9))
    assert not [e for e in dates.calendar()["events"] if e.get("ex")]


def test_dividends_in_foreign_currency(monkeypatch):
    def fake(path, **k):
        meta = {"currency": "USD", "exchangeTimezoneName": "America/New_York", "regularMarketPrice": 1.25, "regularMarketTime": 1}
        return {"chart": {"result": [{"meta": meta, "timestamp": [], "indicators": {"quote": [{}]}, "events": {"dividends": {"1764682200": {"amount": .25}}}}]}}
    monkeypatch.setattr(quotes, "_get", fake)
    assert quotes.dividends("NVDA") == {"2025-12-02": pytest.approx(.2)}


def test_found_plan_moves_off_the_weekend():
    own("W", "Welt", "etf")
    for d in ("2026-09-02", "2026-10-02", "2026-11-02", "2026-12-02"):
        trade("W", d, .5)
        trade("W", d, .01 * int(d[5:7]))
    p = dates.found_plans(date(2026, 12, 22))
    assert [(x["amount"], x["next"]) for x in p] == [(50.0, "2027-01-02")]
    assert [e["day"] for e in dates.plans(date(2026, 12, 22), date(2027, 3, 1))] == ["2027-01-04", "2027-02-02"]
    assert len(dates.calendar()["next"]) <= 1
    assert not dates.found_plans(date(2027, 3, 1))


def test_live_plans_win_and_bad_answers_are_ignored():
    own("W", "Welt", "etf")
    dates.save_plans({"savingsPlans": [{"instrumentId": "W", "amount": 25, "interval": "weekly", "nextExecutionDate": "2027-01-04", "paused": False},
                                       {"instrumentId": "W", "amount": 9, "interval": "monthly", "nextExecutionDate": "2027-01-04", "paused": True}, {"kaputt": 1}]})
    dates.save_plans(None)
    dates.save_plans({"error": 1})
    found = dates.plans(date(2027, 1, 1), date(2027, 1, 20))
    assert [e["day"] for e in found] == ["2027-01-04", "2027-01-11", "2027-01-18"] and found[0]["name"] == "Welt"


def test_goals_know_what_counts():
    own(price=50, prev=50)
    db.q("INSERT INTO accounts(id,name,cash,kind) VALUES('g','Giro',200,'giro')")
    for source in goals.SOURCES:
        goals.save(None, source, 1000, source, 77, 10, 5, None)
    assert {g["name"]: g["have"] for g in goals.listing(engine.value_now()["value"])} == {"depot": 500, "all": 700, "wallet": 200, "own": 77, "pick": 77}


def fill_month():
    a = date.fromisoformat(review.last_month() + "-01")
    day = lambda n: (a + timedelta(days=n)).isoformat()
    own(qty=10)
    trade("A", day(-20), 5)
    trade("A", day(10), 5, 110)
    closes("A", {day(-20): 100, day(-1): 100, day(27): 120})
    spending.add("tr", [{"id": "1", "day": day(3), "amount": -50, "name": "BILLA DANKT", "mcc": "5411"}, {"id": "2", "day": day(4), "amount": -30, "name": "Max Mustermann", "category": "other"},
                        {"id": "3", "day": day(5), "amount": 900, "name": "Firma Geheim", "category": "income"}, {"id": "4", "day": day(6), "amount": -12.99, "name": "NETFLIX.COM"},
                        {"id": "5", "day": day(7), "amount": -8, "name": "Berta", "note": "AT61 1904 3002 3457 3201", "category": "eat"}])
    return review.last_month()


def test_month_numbers():
    m = review.month(fill_month())
    assert m["out"] == 100.99 and m["in"] == 900 and m["next"] is None
    assert m["depot"]["saved"] == 550 and m["depot"]["change"] == 150 and m["depot"]["top"][0]["change"] == 150


def test_payload_has_no_people_or_accounts():
    sent = json.dumps(review.payload(fill_month()), ensure_ascii=False)
    assert "Billa" in sent and "Netflix" in sent
    assert not any(x in sent for x in ("Mustermann", "Berta", "Geheim", "AT61"))


def test_invented_numbers_are_found():
    data = {"a": 1234.56, "b": [{"c": -7.4}]}
    assert review.invented("Du hast 1.235 € ausgegeben, 7,4 % und 7 Prozent.", data) == []
    assert review.invented("Es waren 1.300 Euro und 12 %.", data) == ["1.300", "12"]
    assert review.invented("You spent €1,235, or 1,234.56 euros, 7.4% and 7 percent.", data, "en") == []
    assert review.invented("It was €1,300.50 and 12%.", data, "en") == ["1,300.50", "12"]


def test_review_is_written_once_a_day_at_most(monkeypatch):
    month = fill_month()
    db.put_secret("ai_key", "x")
    monkeypatch.setattr(quotes, "vienna_day", lambda ts=None: TODAY.replace(day=5).isoformat() if ts is None else TODAY.isoformat())
    calls = []

    def ask(data):
        calls.append(data)
        raise valuation.Unavailable("nein")
    monkeypatch.setattr(review, "_ask", ask)
    for _ in range(2):
        review.refresh()
        time.sleep(.1)
    assert len(calls) == 1 and review.month(month)["error"] == "nein"
    monkeypatch.setattr(review, "_ask", lambda d: {"headline": "Ruhig.", "spending": "", "depot": "", "notable": [], "created": 1})
    review.start(month)
    time.sleep(.1)
    assert review.month(month)["text"]["headline"] == "Ruhig." and review.month(month)["error"] is None
    with pytest.raises(valuation.Unavailable):
        review.start(TODAY.isoformat()[:7])


def test_automatic_can_be_switched_off(monkeypatch):
    fill_month()
    db.put_secret("ai_key", "x")
    db.put("review_auto", False)
    monkeypatch.setattr(review, "start", lambda m: pytest.fail("darf nicht starten"))
    review.refresh()


def fill_week(monkeypatch, now=6):
    """Eine Handelswoche mit fünf Kursen. now ist der Wochentag, an dem nachgesehen wird, 6 ist Sonntag."""
    start = TODAY - timedelta(days=TODAY.weekday() + 14)
    day, real = lambda n: (start + timedelta(days=n)).isoformat(), quotes.vienna_day
    monkeypatch.setattr(quotes, "vienna_day", lambda ts=None: day(now) if ts is None else real(ts))
    own(qty=10)
    trade("A", day(-9), 10)
    closes("A", {day(-10): 100, day(-4): 100, day(-3): 100, day(0): 110, day(1): 99, day(2): 99, day(3): 108.9, day(4): 120})
    closes("^GDAXI", {day(-3): 100, day(0): 90, day(4): 102})
    return day


def test_week_adds_up_its_days(monkeypatch):
    day = fill_week(monkeypatch)
    w = review.week()
    assert (w["week"], w["end"], w["sunday"], w["next"]) == (day(0), day(6), True, None)
    assert w["change"] == pytest.approx(200) == sum(d["change"] for d in w["days"]) and w["pct"] == pytest.approx(20)
    assert [d["day"] for d in w["days"]] == [day(n) for n in range(5)] and w["days"][1]["pct"] == pytest.approx(-10)
    assert w["top"][0]["change"] == pytest.approx(200) and w["top"][0]["pct"] == pytest.approx(20) and not w["flop"]
    assert next(m for m in w["marks"] if m["name"] == "DAX")["pct"] == pytest.approx(2)
    assert w["prev"] == day(-7) and review.week(day(-5))["next"] == day(0)


def test_week_appears_on_sunday(monkeypatch):
    day = fill_week(monkeypatch, now=5)
    assert review.week()["week"] == day(-7)
    fresh = quotes.vienna_day
    monkeypatch.setattr(quotes, "vienna_day", lambda ts=None: day(9) if ts is None else fresh(ts))
    w = review.week()
    assert w["week"] == day(0) and not w["sunday"]


def test_week_without_data():
    assert review.week() == {"week": None}


def test_week_money_compares_with_the_week_before(monkeypatch):
    day = fill_week(monkeypatch)
    spending.add("tr", [{"id": "1", "day": day(6), "amount": -50, "name": "BILLA DANKT", "mcc": "5411"}, {"id": "2", "day": day(-1), "amount": -20, "name": "BILLA DANKT", "mcc": "5411"},
                        {"id": "3", "day": day(1), "amount": 900, "name": "Firma", "category": "income"}])
    m = review.week()["money"]
    assert (m["out"], m["before"], m["in"]) == (50, 20, 900) and m["categories"][0]["value"] == 50
    monkeypatch.setattr("app.areas.on", lambda: [])
    assert review.week()["money"] is None
