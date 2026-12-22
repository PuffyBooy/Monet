import json
import time
from datetime import date, timedelta

import pytest

from app import db, engine, importer, quotes, traderepublic

DADAT = ("WP-Identifikationsart;WP-Identifikation;WP-Name;Instrumentenart;Handelswährung;Nominale / Stück;Einstandkurs;\r\n"
         "Isin;US0378331005;Apple Inc.;Aktie;EUR;3,000000;150,250000;200,100000;600,30;0,00;149,55;Deutschland;\r\n"
         "Isin;IE00B4L5Y983;iShares   World;Investmentfonds/ETFs;EUR;1.020,500000;90,500000;100,1;102152,05;0,00;8;D;\r\n"
         "aktueller Depotbestand;Depot: 1;Erzeugt: 01.06.2026 12:00:00;\r\n").encode("cp1252")
HEAD = "datetime,date,type,asset_class,name,symbol,shares,price,amount,fee,tax,description,transaction_id\n"


def tr_csv(*rows):
    return (HEAD + "\n".join(rows)).encode()


def result(price, prev, closes=None):
    return {"price": price, "prev": prev, "closes": closes or {}, "ts": int(time.time()), "currency": "EUR"}


def test_dadat_import_reads_austrian_numbers():
    importer.run(DADAT)
    rows = {r["isin"]: r for r in db.q("SELECT * FROM positions")}
    assert rows["IE00B4L5Y983"]["qty"] == 1020.5 and rows["US0378331005"]["cost"] == 150.25
    assert db.one("SELECT name FROM instruments WHERE isin='IE00B4L5Y983'")["name"] == "iShares World"
    assert db.one("SELECT as_of FROM accounts")["as_of"] == 1780308000


def test_tr_csv_builds_holdings_cash_and_average_cost():
    importer.run(tr_csv(
        "2026-01-01T10:00:00Z,2026-01-01,TRANSFER,,,,,,1000,,,,a",
        "2026-01-02T10:00:00Z,2026-01-02,BUY,STOCK,Apple,US0378331005,2,100,-200,-1,,x,b",
        "2026-01-03T10:00:00Z,2026-01-03,BUY,CRYPTO,XRP,XRP,10,2,-20,,,Buy trade XF000XRP0018 XRP,c",
        "2026-01-04T10:00:00Z,2026-01-04,SELL,STOCK,Apple,US0378331005,1,150,150,-1,,x,d"))
    rows = {r["isin"]: r for r in db.q("SELECT * FROM positions")}
    assert rows["US0378331005"]["qty"] == 1 and rows["US0378331005"]["cost"] == 100
    assert rows["XF000XRP0018"]["qty"] == 10
    assert db.one("SELECT cash FROM accounts")["cash"] == 928


def test_own_list_for_any_other_broker():
    text = ("Datum;ISIN;Name;Art;Stück;Kurs;Konto\r\n02.01.2026;IE00B4L5Y983;MSCI World;ETF;1.000,5;100,00;Flatex\r\n"
            "03.02.2026;IE00B4L5Y983;MSCI World;ETF;-500,5;120,00;Flatex\r\n2026-03-01;US0378331005;Apple;Aktie;2;150;ING\r\n;;;;;;\r\n")
    assert importer.run(text.encode()).startswith("3 Käufe und Verkäufe übernommen. Depots: 2.")
    importer.run(text.encode("cp1252"))
    rows = {r["isin"]: (r["account"], r["qty"], r["cost"]) for r in db.q("SELECT * FROM positions")}
    assert rows == {"IE00B4L5Y983": ("liste-flatex", 500, pytest.approx(100)), "US0378331005": ("liste-ing", 2, 150)}
    with pytest.raises(importer.ImportFailed, match="Zeile 2"):
        importer.run("Datum;ISIN;Stück;Kurs\n1.1.26;X;1;1".encode())


def test_own_list_in_english():
    importer.run(b"Date,ISIN,Name,Type,Shares,Price,Account\n2026-01-02,IE00B4L5Y983,MSCI World,ETF,10,105.20,Broker\n")
    importer.run('Date;ISIN;Shares;Price\n2026-01-02;US0378331005;2;"1,150.50"\n'.encode())
    rows = {r["isin"]: (r["qty"], r["cost"]) for r in db.q("SELECT * FROM positions")}
    assert rows == {"IE00B4L5Y983": (10, 105.2), "US0378331005": (2, 1150.5)}


@pytest.mark.parametrize("raw", [b"hallo", b"{}", b'{"instruments": 3}', b"WP-Identifikation;\r\n", HEAD.encode()])
def test_bad_files_change_nothing(raw):
    importer.run(DADAT)
    before = [tuple(r) for r in db.q("SELECT * FROM positions")]
    with pytest.raises(importer.ImportFailed):
        importer.run(raw)
    assert [tuple(r) for r in db.q("SELECT * FROM positions")] == before


def test_sync_values_day_change_and_snapshot(monkeypatch):
    importer.run(DADAT)
    monkeypatch.setattr(quotes, "fetch", lambda s, span: (
        {i: result(*((200, 198) if i.startswith("US") else (100, 99))) for i in s}, {}))
    assert engine.sync()
    p = engine.portfolio()
    assert p["total"] == pytest.approx(3 * 200 + 102050)
    assert p["day"] == pytest.approx(3 * 2 + 1020.5)
    assert p["gain"] == pytest.approx(p["total"] - 3 * 150.25 - 1020.5 * 90.5)
    assert len(db.q("SELECT * FROM snapshots")) == 1
    assert engine.sync(min_age=60) is False


def test_no_snapshot_while_a_price_is_missing(monkeypatch):
    importer.run(DADAT)
    monkeypatch.setattr(quotes, "fetch", lambda s, span: (
        {i: result(1, 1) for i in s if i.startswith("US")}, {"IE00B4L5Y983": "x"}))
    engine.sync()
    assert db.q("SELECT * FROM snapshots") == []
    assert engine.portfolio()["missing"] == ["iShares World"]


def test_implausible_price_is_rejected(monkeypatch):
    importer.run(DADAT)
    monkeypatch.setattr(quotes, "fetch", lambda s, span: ({i: result(100, 99) for i in s}, {}))
    engine.sync()
    monkeypatch.setattr(quotes, "fetch", lambda s, span: ({i: result(9, 9) for i in s}, {}))
    engine.sync()
    assert db.one("SELECT MIN(price) p FROM prices")["p"] == 100
    assert len(engine.portfolio()["price_errors"]) == 2


def test_old_price_is_not_todays_change(monkeypatch):
    importer.run(DADAT)
    old = dict(result(110, 100), ts=int(time.time()) - 3 * 86400)
    monkeypatch.setattr(quotes, "fetch", lambda s, span: ({i: old for i in s}, {}))
    engine.sync()
    assert engine.portfolio()["day"] == 0


def test_history_is_rebuilt_from_trades():
    d = [(date.today() - timedelta(days=n)).isoformat() for n in (10, 5, 3)]
    importer.run(tr_csv(
        f"{d[0]}T10:00:00Z,{d[0]},TRANSFER,,,,,,1000,,,,a",
        f"{d[1]}T10:00:00Z,{d[1]},BUY,STOCK,Apple,US0378331005,2,100,-200,,,x,b"))
    db.q("INSERT INTO closes VALUES('US0378331005',?,150)", d[2])
    pts = {p["t"]: p for p in engine.history("1M")}
    assert pts[d[0]]["value"] == 1000
    assert pts[d[1]] == {"t": d[1], "value": 1000, "invested": 1000, "bought": 200}
    assert pts[d[2]] == {"t": d[2], "value": 1100, "invested": 1000}


def test_spark_ends_with_the_current_price():
    importer.run(DADAT)
    isin = db.one("SELECT isin FROM positions LIMIT 1")["isin"]
    for n in range(1, 200):
        db.q("INSERT INTO closes VALUES(?,?,?)", isin, (date.today() - timedelta(days=n)).isoformat(), 100 + n)
    db.q("INSERT INTO prices VALUES(?,?,?,?,?) ON CONFLICT(isin) DO UPDATE SET price=excluded.price", isin, 99, 98, int(time.time()), "tr")
    spark = next(p for p in engine.portfolio()["positions"] if p["isin"] == isin)["spark"]
    assert spark[-1] == 99 and spark[0] > 250 and 30 <= len(spark) <= 80


def test_yahoo_chart_prev_close_and_currency(monkeypatch):
    now = int(time.time())
    def fake(path, **kw):
        usd = "RNMBY" in path
        return {"chart": {"result": [{
            "meta": {"currency": "USD", "regularMarketPrice": 220 if usd else 1.1, "regularMarketTime": now,
                     "exchangeTimezoneName": "UTC"},
            "timestamp": [now - 2 * 86400, now - 86400, now],
            "indicators": {"quote": [{"close": [210, None, 220] if usd else [1.05, 1.0, 1.1]}]}}]}}
    monkeypatch.setattr(quotes, "_get", fake)
    ok, bad = quotes.fetch({"US76206K1079": "RNMBY"})
    r = ok["US76206K1079"]
    assert not bad and r["price"] == pytest.approx(200) and r["prev"] == pytest.approx(210)
    assert sorted(r["closes"].values()) == pytest.approx([200, 200])


# --- Trade Republic ---

PORTFOLIO = {"categories": [{"positions": [
    {"isin": "US67066G1040", "netSize": "3.5", "averageBuyIn": {"value": "100"}, "name": "NVIDIA"}]}]}


@pytest.mark.parametrize("portfolio,cash", [
    (None, [{"currencyId": "EUR", "amount": 1}]), ({}, [{"currencyId": "EUR", "amount": 1}]),
    (PORTFOLIO, None), (PORTFOLIO, []), ({"categories": [{"positions": [{"foo": 1}]}]}, [{"currencyId": "EUR", "amount": 1}])])
def test_unknown_tr_answers_are_refused(portfolio, cash):
    with pytest.raises(ValueError):
        traderepublic.parse_portfolio(portfolio, cash)


def live(monkeypatch, fetch):
    db.put_secret("tr_session", {"phone": "+43", "cookies": []})
    monkeypatch.setattr(traderepublic, "fetch", fetch)
    monkeypatch.setattr(quotes, "fetch", lambda s, span: ({}, {i: "x" for i in s}))


def test_tr_sync_replaces_positions_and_prices_dadat_too(monkeypatch):
    importer.run(DADAT)
    pos, cash = traderepublic.parse_portfolio(PORTFOLIO, [{"currencyId": "EUR", "amount": 600}])
    seen = []
    def fetch(extra):
        seen.extend(extra)
        return {"positions": pos, "cash": cash, "meta": {"US67066G1040": {"name": "NVIDIA", "kind": "stock"}},
                "quotes": {i: {"price": 10, "prev": 9} for i in ["US67066G1040", *extra]}}
    live(monkeypatch, fetch)
    engine.sync()
    p = engine.portfolio()
    assert set(seen) == {"US0378331005", "IE00B4L5Y983"}
    assert p["cash"] == 600 and p["total"] == pytest.approx(600 + 35 + 30 + 10205)
    assert {a["id"]: a["status"] for a in p["accounts"]} == {"tr": "live", "dadat": "file"}


@pytest.mark.parametrize("error,status", [(traderepublic.SessionExpired(), "reauth"), (OSError(), "error")])
def test_tr_failure_keeps_holdings(monkeypatch, error, status):
    db.q("INSERT INTO accounts(id,name,cash) VALUES('tr','Trade Republic',600)")
    db.q("INSERT INTO instruments(isin,name) VALUES('US67066G1040','NVIDIA')")
    db.q("INSERT INTO positions VALUES('tr','US67066G1040',3,100)")
    def fetch(extra):
        raise error
    live(monkeypatch, fetch)
    engine.sync()
    a = engine.portfolio()["accounts"][0]
    assert a["status"] == status and a["cash"] == 600
    assert len(db.q("SELECT * FROM positions")) == 1


def test_secrets_are_encrypted_on_disk(tmp_path):
    db.put_secret("tr_session", {"phone": "+43123456789", "cookies": []})
    assert "43123456789" not in db.get("tr_session")
    assert db.get_secret("tr_session")["phone"] == "+43123456789"
    for f in tmp_path.glob("monet.db*"):
        assert b"43123456789" not in f.read_bytes()


def test_example_file_can_be_imported():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parents[1] / "tools"))
    import example
    today = date.today()
    importer.run(json.dumps(example.build(today)).encode())
    assert len(db.q("SELECT * FROM positions")) == 6 and len(db.q("SELECT * FROM tx")) > 100
    assert [a["name"] for a in engine.portfolio()["wallet"]] == ["Beispielkonto"]
