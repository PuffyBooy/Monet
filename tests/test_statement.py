"""Kontoauszüge als Datei: George, Bank Austria und ähnliche."""
import pytest

from app import db, importer, spending

GEORGE = '''"Buchungsdatum";"Partnername";"Partner IBAN";"Betrag";"Währung";"Buchungs-Details";"Buchungsreferenz";"Eigener Kontoname";"Eigene IBAN"
"01.08.2026";"BILLA";"";"-45,32";"EUR";"POS 45,32 AT K1 01.08. 10:00 BILLA DANKT 0003050";"r1";"Konto";"AT00 0001"
"04.08.2026";"ACME AG";"AT99";"2.500,00";"EUR";"Gehalt August";"r2";"Konto";"AT000001"
"05.08.2026";"Shop";"";"-10,00";"USD";"Einkauf";"r3";"Konto";"AT000001"
'''
AUSTRIA = '''Buchungsdatum;Valutadatum;Buchungstext ;Interne Notiz;Währung;Betrag;Belegdaten;
22/02/2026;22/02/2026;MCDONALDS 66 0066  K4 22.02.UM 15.26     O;;EUR;-10,55;"";
23.02.2026;23.02.2026;LASTSCHRIFT WIENER LINIEN/MONATSKARTE;;EUR;-51,00;"";
23.02.2026;23.02.2026;LASTSCHRIFT WIENER LINIEN/MONATSKARTE;;EUR;-51,00;"";
'''


@pytest.fixture(autouse=True)
def user():
    db.enter(db.OWNER)


def rows() -> list[tuple]:
    return [(r["day"], r["amount"], r["name"], r["category"]) for r in db.q("SELECT * FROM tx ORDER BY day, amount")]


def account() -> dict:
    [a] = spending.wallet()
    return a


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "cp1252", "utf-16"])
def test_george(encoding):
    raw = GEORGE.encode(encoding)
    with pytest.raises(importer.ImportFailed, match="Kontostand"):
        importer.run(raw)
    assert not spending.wallet() and not rows()
    assert importer.run(raw, balance=3000) == "George: 2 neue Umsätze übernommen, 0 waren schon da."
    assert rows() == [("2026-08-01", -45.32, "Billa", "food"), ("2026-08-04", 2500.0, "Acme", "income")]
    assert (account()["name"], account()["value"], account()["status"]) == ("George", 3000, "file")


def test_balance_moves_with_new_bookings_only():
    importer.run(GEORGE.encode(), balance=3000)
    more = GEORGE + '"04.08.2026";"Kiosk";"";"-5,00";"EUR";"Zeitung";"r4";"Konto";"AT000001"\n"06.08.2026";"Kiosk";"";"-7,00";"EUR";"Zeitung";"r5";"Konto";"AT000001"\n'
    assert importer.run(more.encode()) == "George: 2 neue Umsätze übernommen, 2 waren schon da."
    assert account()["value"] == 2988
    # Ein älterer Auszug bringt Umsätze nach, die im Stand schon enthalten sind.
    old = GEORGE.split("\n")[0] + '\n"01.07.2026";"Kiosk";"";"-9,00";"EUR";"Zeitung";"r0";"Konto";"AT000001"\n'
    importer.run(old.encode())
    assert account()["value"] == 2988 and len(rows()) == 5
    importer.run(more.encode(), balance=100)
    assert account()["value"] == 100 and len(rows()) == 5


def test_bank_austria():
    importer.run(AUSTRIA.encode("cp1252"), balance=0)
    assert rows() == [("2026-02-22", -10.55, "Mcdonalds", "eat"), ("2026-02-23", -51.0, "Wiener Linien", "move"), ("2026-02-23", -51.0, "Wiener Linien", "move")]
    assert importer.run(AUSTRIA.encode()) == "Bank Austria: 0 neue Umsätze übernommen, 3 waren schon da."
    importer.run(AUSTRIA.encode(), "Haushalt", 50)
    assert {a["name"]: a["value"] for a in spending.wallet()} == {"Bank Austria": 0, "Haushalt": 50}


def test_partner_depends_on_direction():
    text = "Buchungsdatum;Buchungstext;Interne Notiz;Währung;Betrag;Auftraggebername-;Empfängername\n01.02.2026;x;;EUR;-5,00;Ich;Tierarzt\n02.02.2026;x;;EUR;5,00;Oma;Ich\n"
    importer.run(text.encode(), balance=1)
    assert [r[2] for r in rows()] == ["Tierarzt", "Oma"]


@pytest.mark.parametrize("text,error", [
    ("Datum;Betrag;Text\n31.02.2026;1,00;x\n", "Zeile 2"), ("Datum;Betrag;Text\n01.02.2026;viel;x\n", "Zeile 2"), ("Datum;Betrag;Text\n", "keine Umsätze"),
    (GEORGE.replace('"r2";"Konto";"AT000001"', '"r2";"Konto";"AT000002"'), "mehrere Konten"),
])
def test_unreadable_files_change_nothing(text, error):
    with pytest.raises(importer.ImportFailed, match=error):
        importer.run(text.encode(), balance=1)
    assert not spending.wallet() and not rows()


@pytest.mark.parametrize("text,value", [("-1.234,56", -1234.56), ("1,234.56", 1234.56), ("12.50", 12.5), ("+7 €", 7), ("−3,00", -3)])
def test_amounts(text, value):
    from app import statement
    assert statement._amount(text) == value


def test_typed_balance():
    from app import statement
    assert statement.balance(" ") is None and statement.balance("1.234,5") == 1234.5
    with pytest.raises(statement.Unreadable):
        statement.balance("viel")


def connected(iban, rows):
    """Ein Konto, das über die Bankverbindung da ist."""
    db.q("INSERT INTO accounts(id,name,kind,status,cash) VALUES('b1','George','giro','live',700)")
    db.put("bank_links", {"b1": {"uid": "u", "session": "s", "until": 9e9, "fetched": 0, "iban": spending.iban_mark(iban)}})
    spending.add("b1", rows)


def test_file_for_a_connected_account_only_adds_older_bookings():
    connected("AT00 0001", [{"id": "x", "day": "2026-08-04", "amount": 2500.0, "name": "ACME", "note": ""}])
    assert importer.run(GEORGE.encode()) == "George: 1 neue Umsätze übernommen, 1 waren schon da."
    assert account()["value"] == 700 and len(rows()) == 2


def test_file_first_and_connection_later():
    importer.run(GEORGE.encode(), balance=3000)
    spending.set_category(db.one("SELECT id FROM tx WHERE amount<0")["id"], "fun", False)
    connected("AT99", [{"id": "x", "day": "2026-08-01", "amount": -45.32, "name": "BILLA", "note": ""}])
    spending.merge("csv-" + spending.iban_mark("AT000001"), "b1")
    assert account()["id"] == "b1" and [r[3] for r in rows()] == ["fun", "income"]


def test_accounts_are_recognised_by_their_bookings():
    lines = [f"{d:02}.02.2026;x;;EUR;-{d},50" for d in range(1, 9)]
    text = "Buchungsdatum;Buchungstext;Interne Notiz;Währung;Betrag\n" + "\n".join(lines)
    connected("AT1", [{"id": f"r{d}", "day": f"2026-02-{d:02}", "amount": -d - .5, "name": "Laden", "note": ""} for d in range(2, 9)])
    assert importer.run(text.encode()).startswith("George: 1 neue Umsätze")
    other = text.replace(",50", ",70")
    importer.run(other.encode(), balance=1)
    assert len(spending.wallet()) == 2
