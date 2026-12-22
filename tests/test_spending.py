import json
import time
from datetime import date, timedelta
from types import SimpleNamespace as NS

import pytest

from app import bank, db, engine, quotes, spending, valuation

TODAY = date.fromisoformat(quotes.vienna_day())


def ago(n):
    return (TODAY - timedelta(days=n)).isoformat()


def tx(i, days, amount, name, mcc="", **k):
    return {"id": str(i), "day": ago(days), "amount": amount, "name": name, "mcc": mcc, **k}


def cat(name):
    return db.one("SELECT category FROM tx WHERE name=?", name)["category"]


@pytest.mark.parametrize("name,mcc,expected", [
    ("BILLA DANKT 0000703", "5411", "food"), ("MCDONALD'S", "", "eat"), ("Zweirad Beispiel", "5571", "move"),
    ("ANTHROPIC* CLAUDE SUB", "5734", "digital"), ("Foodora AB", "5499", "eat"), ("SumUp  *Eck-Laden", "5999", "shop"),
    ("BIPA DANKT 0300778", "5977", "health"), ("Bankomat 1010", "6011", "atm"), ("Irgendwas", "", "other"), ("Dreiecksdruck", "", "other"),
])
def test_guess(name, mcc, expected):
    assert spending.guess(name, "", mcc, -5)[0] == expected


def test_same_merchant_and_learning():
    assert spending.key("SPAR DANKT 4741") == spending.key("Spar dankt 3599")
    spending.add("tr", [tx(1, 3, -5, "Kiosk Eck 12"), tx(2, 2, -6, "KIOSK ECK 9")])
    spending.set_category("tr:1", "food", True)
    spending.add("tr", [tx(3, 1, -7, "Kiosk Eck 3")])
    assert {r["category"] for r in db.q("SELECT category FROM tx")} == {"food"}
    assert spending.add("tr", [tx(3, 1, -7, "Kiosk Eck 3")]) == 0


def test_transfers_between_own_accounts_do_not_count():
    spending.add("bgiro", [tx(1, 1, -200, "Erika Muster"), tx(2, 1, -20, "SPAR")])
    spending.add("tr", [tx(1, 0, 200, "Erika Muster")])
    s = [spending.summary("month", o)["current"] for o in (0, 1)]
    assert sum(x["out"] for x in s) == 20 and sum(x["in"] for x in s) == 0


def transfers():
    return {r["id"] for r in db.q("SELECT id FROM tx WHERE category='transfer'")}


def test_one_outgoing_payment_pairs_with_one_incoming():
    spending.add("bgiro", [tx(1, 2, -50, "Erika Muster")])
    spending.add("tr", [tx(1, 2, 50, "Erika Muster"), tx(2, 1, 50, "Oma")])
    assert transfers() == {"bgiro:1", "tr:1"}


def test_shopping_is_never_paired_with_a_gift():
    spending.add("bgiro", [tx(1, 1, -20, "SPAR"), tx(2, 1, -30, "Peter Pan")])
    spending.add("tr", [tx(1, 1, 20, "Oma"), tx(2, 1, 30, "Susi Sorglos")])
    assert not transfers()
    live = {"id": "x", "eventType": "CARD_TRANSACTION", "timestamp": f"{ago(1)}T10:00:00.000+0000", "title": "Kiosk", "amount": {"value": -44}}
    spending.add("tr", spending.from_tr_timeline([live]))
    spending.add("bgiro", [tx(3, 1, 44, "Kiosk")])
    assert not transfers()


def test_money_sent_to_a_depot_without_connection():
    db.q("INSERT INTO accounts(id,name) VALUES('dadat','DADAT')")
    spending.add("bgiro", [tx(1, 5, -300, "DAD.AT Verrechnungskonto"), tx(2, 4, -9, "Dadaistisches Theater")])
    assert transfers() == {"bgiro:1"}
    # Der eigene Name wird aus zwei sicheren Paaren gelernt.
    spending.add("bgiro", [tx(f"a{i}", 30 * i + 9, -100 - i, "Erika Muster") for i in range(2)] + [tx("solo", 3, -70, "Muster Erika")])
    spending.add("tr", [tx(f"a{i}", 30 * i + 9, 100 + i, "Erika Muster") for i in range(2)])
    assert "bgiro:solo" in transfers() and "bgiro:2" not in transfers()


def test_own_choice_beats_pairing_and_pairs_dissolve():
    spending.add("bgiro", [tx(1, 1, -200, "Erika Muster")])
    spending.add("tr", [tx(1, 1, 200, "Erika Muster")])
    assert len(transfers()) == 2
    spending.set_category("bgiro:1", "home", False)
    assert not transfers() and db.one("SELECT category FROM tx WHERE id='tr:1'")["category"] == "income"


def test_same_booking_with_a_new_number_stays_single():
    assert spending.add("b1", [tx("r1", 1, -5, "Kiosk"), tx("r2", 1, -5, "Kiosk")]) == 2
    assert spending.add("b1", [tx("x1", 1, -5, "KIOSK 7"), tx("x2", 1, -5, "KIOSK 7")]) == 0
    assert spending.add("b1", [tx("x1", 1, -5, "KIOSK 7"), tx("x2", 1, -5, "KIOSK 7"), tx("x3", 1, -5, "KIOSK 7")]) == 1
    # Auch Datei nach Verbindung, um einen Tag verschoben. Zwei gleiche Einkäufe an zwei Tagen bleiben zwei.
    assert spending.add("tr", [tx("live-a", 2, -3, "Kiosk"), tx("live-b", 1, -3, "Kiosk")]) == 2
    assert spending.add("tr", [tx("c1", 3, -3, "Kiosk"), tx("c2", 1, -3, "Kiosk")]) == 0
    assert spending.add("tr", [tx("live-c", 1, -3, "Kiosk")]) == 1


def test_recurring_finds_subscriptions_not_favourite_shops():
    rows = [tx(f"n{i}", 5 + 30 * i, -12.99, "NETFLIX.COM") for i in range(4)]
    rows += [tx(f"g{i}", 3 + 30 * i, 800 + i, "Firma Gmbh") for i in range(4)]
    rows += [tx(f"s{i}", d, -a, "SPAR DANKT 1", "5411") for i, (d, a) in enumerate([(1, 5), (3, 22), (11, 9), (30, 41), (33, 3)])]
    rows += [tx(f"o{i}", 200 + 30 * i, -9, "Altes Abo") for i in range(4)]
    spending.add("tr", rows)
    r = {x["name"]: x for x in spending.recurring()}
    assert set(r) == {"Netflix", "Firma"}
    assert r["Netflix"]["rhythm"] == "monatlich" and r["Netflix"]["next"] >= TODAY.isoformat()


def test_cash_follows_withdrawals_and_purchases():
    spending.set_cash(50)
    a = db.get("cash")
    db.put("cash", a | {"ts": a["ts"] - 5})
    spending.add("tr", [tx(1, 0, -100, "Bankomat", "6011")])
    spending.add("cash", [tx(2, 0, -8, "Markt", category="food")])
    assert spending.cash_value() == 142
    assert spending.summary("month")["current"]["out"] == 8
    assert engine.portfolio()["net"] == 142
    spending.set_cash(None)
    assert spending.summary("month")["current"]["out"] == 108


def test_giro_history_is_reconstructed():
    db.q("INSERT INTO accounts(id,name,cash,kind) VALUES('b1','Giro',500,'giro')")
    spending.add("b1", [tx(1, 10, -100, "SPAR"), tx(2, 5, 50, "Oma")])
    at = spending.timeline()
    assert (at(ago(11)), at(ago(10)), at(ago(0))) == (550, 450, 500)
    assert engine.portfolio()["total"] == 0 and engine.portfolio()["wallet_total"] == 500


def test_tr_live_events_do_not_duplicate_the_file():
    spending.add("tr", [tx("csv", 1, -5.5, "SPAR", "5411")])
    stamp = f"{ago(1)}T10:00:00.000+0000"
    e = lambda i, kind, amount, **k: {"id": i, "eventType": kind, "timestamp": stamp, "title": "Spar", "amount": {"value": amount}, **k}
    rows = spending.from_tr_timeline([e("a", "CARD_TRANSACTION", -5.5), e("b", "CARD_TRANSACTION", -5.5), e("c", "TRADING_TRADE_EXECUTED", -90),
                                      e("d", "CARD_TRANSACTION", -3, status="CANCELED"), e("f", "CARD_SUCCESSFUL_VERIFICATION", 0)])
    assert [r["id"] for r in rows] == ["live-a", "live-b"]
    assert [(r["name"], r["category"]) for r in spending.from_tr_timeline([e("x", "CREDIT", 1.5) | {"title": "NVIDIA", "subtitle": "Bardividende"}])] == [("Dividende NVIDIA", "income")]
    assert spending.add("tr", rows) == 1 and spending.add("tr", spending.from_tr_timeline([e("b", "CARD_TRANSACTION", -5.5)])) == 0


def test_ai_gets_only_merchant_names(monkeypatch):
    sent = []

    def create(**k):
        sent.append(k)
        return NS(stop_reason="end_turn", content=[NS(type="text", text=json.dumps({"items": [{"n": 0, "category": "fun"}, {"n": 99, "category": "fun"}]}))])
    monkeypatch.setattr(spending.anthropic, "Anthropic", lambda **k: NS(beta=NS(messages=NS(create=create))))
    db.put_secret("ai_key", "x")
    spending.add("tr", [tx(1, 1, -77.31, "QWZ1 Halle", "9399"), tx(2, 1, -40, "Peter Muster")])
    assert spending.sort_unknown() == 1 and cat("QWZ Halle") == "fun"
    text = str(sent)
    assert "77.31" not in text and "Muster" not in text
    assert spending.sort_unknown() == 0 and len(sent) == 1


# --- Bank ------------------------------------------------------------------------

def entry(amount, sign, day, ref=None, status="BOOK", name="SPAR"):
    return {"transaction_amount": {"amount": amount, "currency": "EUR"}, "credit_debit_indicator": sign, "booking_date": day, "entry_reference": ref,
            "status": status, "creditor": {"name": name}, "debtor": {"name": name}, "remittance_information": ["Zeile"]}


@pytest.fixture
def service(monkeypatch):
    log = []
    db.put_secret("bank_app", {"id": "x", "pem": "y"})

    def call(method, path, app=None, visitor=None, **kw):
        log.append((method, path, visitor, kw))
        if path == "/aspsps":
            return {"aspsps": [{"name": "Testbank", "country": "AT", "maximum_consent_validity": 15552000, "psu_types": ["personal"]}]}
        if path == "/auth":
            return {"url": "https://bank.example/login"}
        if path == "/sessions":
            return {"session_id": "s1", "accounts": [{"uid": "u1", "identification_hash": "h1", "currency": "EUR"}]}
        if method == "DELETE":
            return {}
        if path.endswith("/balances"):
            if visitor:
                raise bank.BankError("nein", 422, "PSU_HEADER_NOT_PROVIDED")
            return {"balances": [{"balance_type": "ITAV", "balance_amount": {"amount": "999", "currency": "EUR"}}, {"balance_type": "ITBD", "balance_amount": {"amount": "321.50", "currency": "EUR"}}]}
        if "continuation_key" in kw["params"]:
            return {"transactions": [entry("3.00", "DBIT", ago(2))]}
        return {"transactions": [entry("3.00", "DBIT", ago(1)), entry("3.00", "DBIT", ago(1)), entry("9", "DBIT", ago(0), status="PDNG"), entry("40", "CRDT", ago(3), "r1", name="Oma")], "continuation_key": "k"}
    monkeypatch.setattr(bank, "_call", call)
    return log


def test_bank_flow(service):
    assert bank.connect("Testbank") == "https://bank.example/login"
    state = service[-1][3]["json"]["state"]
    with pytest.raises(bank.BankError):
        bank.finish("code", "falsch")
    assert bank.finish("code", state) == 1
    # Das Konto ist sofort da, Stand und Umsätze folgen.
    assert spending.wallet()[0]["status"] == "loading" and not db.q("SELECT 1 FROM tx")
    bank.refresh()
    assert [k["params"].get("strategy") for _, path, _, k in service if path.endswith("/transactions")] == ["longest", "longest"]
    account = spending.wallet()[0]
    assert account["name"] == "Testbank" and account["value"] == 321.5 and account["status"] == "live"
    assert [r["amount"] for r in db.q("SELECT amount FROM tx ORDER BY amount")] == [-3, -3, -3, 40]
    with pytest.raises(bank.BankError):
        bank.finish("code", state)
    n = len(service)
    bank.refresh()
    assert len(service) == n
    links = db.get("bank_links")
    links[account["id"]]["fetched"] -= 3600
    db.put("bank_links", links)
    bank.refresh({"Psu-Ip-Address": "1.2.3.4"})
    assert db.one("SELECT COUNT(*) n FROM tx")["n"] == 4 and spending.wallet()[0]["status"] == "live"
    bank.remove(account["id"])
    assert not spending.wallet() and not db.q("SELECT 1 FROM tx")


def test_expired_consent_is_reported(service, monkeypatch):
    bank.connect("Testbank")
    bank.finish("code", service[-1][3]["json"]["state"])
    bank.refresh()
    monkeypatch.setattr(bank, "_call", lambda *a, **k: (_ for _ in ()).throw(bank.BankError("x", 401, "EXPIRED_SESSION")))
    bank.refresh(force=True)
    a = spending.wallet()[0]
    assert a["status"] == "reauth" and a["value"] == 321.5


def test_bank_list_is_asked_once(service):
    assert bank.banks() == bank.banks() == ["Testbank"]
    bank.connect("Testbank")
    assert [path for _, path, _, _ in service] == ["/aspsps", "/auth"]


def test_repeated_references_do_not_swallow_bookings():
    rows = bank.parse([entry("3", "DBIT", ago(1), "x", name="A"), entry("4", "DBIT", ago(1), "x", name="B"), entry("5", "DBIT", ago(1), "y", name="C")])
    assert len({r["id"] for r in rows}) == 3


def test_removed_account_gets_no_late_bookings(service, monkeypatch):
    bank.connect("Testbank")
    bank.finish("code", service[-1][3]["json"]["state"])
    aid, get = spending.wallet()[0]["id"], bank._get

    def late(path, visitor, **kw):
        answer = get(path, visitor, **kw)
        if path.endswith("/transactions"):
            bank.remove(aid)
        return answer
    monkeypatch.setattr(bank, "_get", late)
    bank.refresh()
    assert not db.q("SELECT 1 FROM tx") and not spending.wallet() and not db.get("bank_links")


def test_key_file_is_checked():
    with pytest.raises(bank.BankError, match="Schlüsseldatei"):
        bank.save_app("0123456789", "kein Schlüssel")


def test_tr_csv_rows():
    base = dict.fromkeys(["name", "counterparty_name", "description", "mcc_code", "fee", "tax"], "") | {"date": ago(1)}
    rows = spending.from_tr_csv([
        base | {"type": "BUY", "amount": "-100", "transaction_id": "1"},
        base | {"type": "TRANSFER_INSTANT_INBOUND", "amount": "50", "transaction_id": "2", "description": "Incoming transfer from Max Müster (AT12)"},
        base | {"type": "CARD_TRANSACTION", "amount": "-4", "transaction_id": "3", "name": "SPAR", "mcc_code": "5411"}])
    assert [(r["name"], r["amount"]) for r in rows] == [("Max Müster", 50), ("SPAR", -4)]
