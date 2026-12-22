import time

import pytest

from app import db, xray

CSV = '''\ufeffFund Holdings as of,"18/Dec/2026"

Ticker,Name,Sector,Asset Class,Market Value,Weight (%),Notional Value,Shares,Price,Location,Exchange,Market Currency
"AAPL","APPLE INC","Information Technology","Equity","1","40.00","1","1","1","United States","NASDAQ","USD"
"GOOGL","ALPHABET INC CLASS A","Communication","Equity","1","20.00","1","1","1","United States","NASDAQ","USD"
"GOOG","ALPHABET INC CLASS C","Communication","Equity","1","10.00","1","1","1","United States","NASDAQ","USD"
"RHM","RHEINMETALL AG","Industrials","Equity","1","28.00","1","1","1","Germany","Xetra","EUR"
"USD","USD CASH","Cash and/or Derivatives","Cash","1","2.00","1","1","1","United States","-","USD"
'''


def pos(isin, name, kind, value):
    return {"isin": isin, "name": name, "kind": kind, "value": value}


def test_direct_and_indirect_are_joined():
    as_of, holdings = xray.parse(CSV)
    assert as_of == "2026-12-18" and len(holdings) == 4
    db.put("fund_IE00B4L5Y983", {"loaded": int(time.time()), "as_of": as_of, "holdings": holdings})
    r = xray.analyse({"total": 1000, "cash": 100, "positions": [
        pos("IE00B4L5Y983", "MSCI World", "etf", 500), pos("US0378331005", "Apple", "stock", 200),
        pos("US76206K1079", "Rheinmetall", "stock", 100), pos("IE00BK5BQT80", "FTSE All-World", "etf", 60),
        pos("XF000XRP0018", "XRP", "crypto", 40)]})
    firms = {f["name"]: f for f in r["firms"]}
    assert firms["Apple"]["direct"] == pytest.approx(.2) and firms["Apple"]["via"] == pytest.approx(.2)
    assert firms["Rheinmetall"]["direct"] + firms["Rheinmetall"]["via"] == pytest.approx(.24)
    assert r["count"] == 3 and r["closed"] == ["FTSE All-World"]
    for part in ("sectors", "countries"):
        assert sum(x["share"] for x in r[part]) == pytest.approx(1)
    assert {x["name"]: x["share"] for x in r["sectors"]}["Technologie"] == pytest.approx(.4)


@pytest.mark.parametrize("a,b", [("NVIDIA CORP", "NVIDIA"), ("AMAZON COM INC", "Amazon"), ("MCDONALDS CORP", "McDonald's"),
                                 ("PALANTIR TECHNOLOGIES INC CLASS A", "Palantir"), ("NETFLIX INC", "Netflix"), ("APPLE INC", "Apple")])
def test_names_match(a, b):
    assert xray.key(a) == xray.key(b)


@pytest.mark.parametrize("text", ["<html>", CSV.replace("40.00", "4.00")])
def test_broken_fund_file_is_refused(text):
    with pytest.raises(ValueError):
        xray.parse(text)


def test_fallback_until_the_fund_file_is_loaded():
    r = xray.analyse({"total": 100, "cash": 0, "positions": [pos("IE00B4L5Y983", "MSCI World", "etf", 100)]})
    sectors = {x["name"]: x["share"] for x in r["sectors"]}
    assert sectors["Technologie"] == pytest.approx(.287) and sum(sectors.values()) == pytest.approx(1)
    assert {f["name"]: f["via"] for f in r["firms"]}["Alphabet"] == pytest.approx(.0345)
    assert r["opened"][0]["complete"] is False
