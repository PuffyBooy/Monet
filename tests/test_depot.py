"""Depots ohne Verbindung, von Hand eingetragen."""
import time
from datetime import date, timedelta

import pytest

from app import db, depot, engine, importer, quotes

WORLD, SAP = "IE00B4L5Y983", "DE0007164600"


@pytest.fixture(autouse=True)
def title(monkeypatch):
    monkeypatch.setattr(quotes, "describe", lambda isin: {"name": "SAP SE", "type": "EQUITY"} if isin == SAP else None)


def held(aid):
    return {p["isin"]: (p["name"], p["qty"], p["cost"]) for p in depot.view(aid)["positions"]}


def test_isin_check_digit():
    assert all(depot.valid(i) for i in (WORLD, SAP, "US67066G1040", "XF000BTC0017"))
    assert not any(depot.valid(i) for i in ("IE00B4L5Y984", "SAP", "", "XF000", "de0007164600"))


def test_enter_change_and_remove():
    aid = depot.create("DADAT")
    assert aid == "dadat" == depot.create(" dadat ")
    depot.save(aid, SAP, 3, 100, day=date(2026, 1, 5))
    depot.save(aid, WORLD, 2, None, "Welt")
    assert held(aid) == {SAP: ("SAP SE", 3, 100), WORLD: ("Welt", 2, None)}
    assert db.one("SELECT kind FROM instruments WHERE isin=?", SAP)["kind"] == "stock"
    # Ein Nachkauf zu 200 hebt den Schnitt auf 150.
    depot.save(aid, SAP, 6, 150)
    assert [(t["qty"], t["price"]) for t in db.q("SELECT * FROM trades ORDER BY id")] == [(3, 100), (3, 200)]
    assert engine.portfolio()["accounts"][0]["name"] == "DADAT"
    depot.drop(aid, WORLD)
    assert list(held(aid)) == [SAP]
    depot.remove(aid)
    assert not engine.portfolio()["positions"] and not db.q("SELECT 1 FROM trades")


def test_same_depot_from_a_file_does_not_count_twice():
    aid = depot.create("Flatex")
    depot.save(aid, SAP, 3, 100)
    importer.run(b"Datum;ISIN;Name;St\xc3\xbcck;Kurs;Konto\n05.01.2026;DE0007164600;SAP;5;100;flatex\n")
    assert [p["qty"] for p in engine.portfolio()["positions"]] == [5]


def test_connected_depot_cannot_be_edited():
    db.q("INSERT INTO accounts(id,name,status) VALUES('tr','Trade Republic','live')")
    for action in (lambda: depot.save("tr", SAP, 1, 1), lambda: depot.remove("tr"), lambda: depot.view("nix"), lambda: depot.look_up("SAP")):
        with pytest.raises(depot.Refused):
            action()


def closes(isin, price, days=500):
    today = date.fromisoformat(quotes.vienna_day())
    db.executemany("INSERT OR REPLACE INTO closes VALUES(?,?,?)", [(isin, (today - timedelta(days=n)).isoformat(), price) for n in range(1, days)])
    db.q("INSERT OR REPLACE INTO prices VALUES(?,?,?,?,'x')", isin, price + 10, price, int(time.time()))


def values(span="MAX"):
    return {p["t"][:10]: (p["value"], p["invested"]) for p in engine.history(span)}


def back(n):
    return (date.fromisoformat(quotes.vienna_day()) - timedelta(days=n)).isoformat()


def test_history_before_the_import_uses_the_holdings_of_that_day():
    aid = depot.create("DADAT")
    depot.save(aid, SAP, 2, 80)
    closes(SAP, 100)
    engine.sync()
    seen = values()
    assert seen[back(300)] == (200, 160) and seen[back(0)] == (220, 160) and len(seen) == 366
    assert len(values("1M")) == 32 and engine.assumed_until() == back(0)
    # Mit Kauftag zählt der Titel erst ab dann.
    depot.drop(aid, SAP)
    depot.save(aid, SAP, 2, 80, day=date.fromisoformat(back(10)))
    engine.sync()
    assert min(values()) == back(10) and engine.assumed_until() is None


def test_depot_added_later_also_fills_the_days_already_measured():
    """Seit fünf Tagen läuft ein anderes Depot, DADAT kommt erst heute dazu."""
    db.q("INSERT INTO accounts(id,name,cash) VALUES('tr','Trade Republic',50)")
    for n in range(5, -1, -1):
        db.q("INSERT INTO snapshots VALUES(?,?,?)", int(time.time()) - n * 86400, 50, 50)
    engine.note_start()
    assert values()[back(3)] == (50, 50)
    aid = depot.create("DADAT")
    depot.save(aid, SAP, 2, 80)
    closes(SAP, 100)
    engine.sync()
    seen = values()
    assert seen[back(300)] == seen[back(3)] == (250, 210) and seen[back(0)] == (270, 210)


def test_title_bought_later_does_not_reach_back(monkeypatch):
    aid = depot.create("DADAT")
    depot.save(aid, SAP, 2, 80)
    closes(SAP, 100)
    engine.sync()
    start = db.get("start")
    start[aid]["day"] = back(1)
    db.put("start", start)
    db.q("INSERT INTO instruments(isin,name) VALUES(?,'Welt')", WORLD)
    db.q("INSERT INTO positions VALUES(?,?,1,90)", aid, WORLD)
    closes(WORLD, 90)
    engine.sync()
    assert values()[back(30)] == (200, 160) and values()[back(0)] == (320, 250)


def test_change_of_a_title_in_a_period():
    """Zehn Stück lagen schon im Depot, zwei kamen vor zehn Tagen dazu."""
    db.q("INSERT INTO accounts(id,name) VALUES('a','A')")
    db.q("INSERT INTO instruments(isin,name) VALUES(?,'SAP')", SAP)
    db.q("INSERT INTO positions VALUES('a',?,12,85)", SAP)
    db.executemany("INSERT INTO trades(account,day,isin,qty,price) VALUES('a',?,?,?,?)", [(back(400), SAP, 10, 80), (back(10), SAP, 2, 110)])
    closes(SAP, 100)
    moves = engine.portfolio()["positions"][0]["moves"]
    assert set(moves) == set(engine.RANGES)
    assert moves["1W"] == pytest.approx([120, 10]) and moves["1M"] == pytest.approx([100, 100 / 1220 * 100])
    assert moves["MAX"][0] == pytest.approx(300)


def test_profit_from_a_sale_stays_in_the_history():
    db.q("INSERT INTO accounts(id,name) VALUES('a','A')")
    db.q("INSERT INTO instruments(isin,name) VALUES(?,'SAP')", SAP)
    db.executemany("INSERT INTO trades(account,day,isin,qty,price) VALUES('a',?,?,?,?)", [(back(60), SAP, 4, 80), (back(20), SAP, -2, 100)])
    closes(SAP, 100)
    points = {p["t"][:10]: p for p in engine.history("3M")}
    assert "realized" not in points[back(30)] and points[back(10)]["realized"] == 40
    p = points[back(10)]
    assert p["value"] - p["invested"] + p["realized"] == points[back(30)]["value"] - points[back(30)]["invested"] == 80
