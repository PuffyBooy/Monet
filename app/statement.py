"""Kontoauszug als CSV aus dem Online-Banking, für Girokonten ohne Bankverbindung.

Bekannt sind George (Erste Bank und Sparkasse) und Bank Austria. Andere Banken gehen, wenn ihre Spalten ähnlich heißen.
"""
import csv
import hashlib
import io
import re
import time
from collections import Counter
from datetime import datetime

from . import areas, db, spending

DAY = ("buchungsdatum", "buchungstag", "datum", "date", "valutadatum")
AMOUNT = ("betrag", "betrag (€)", "betrag (eur)", "amount")
CURRENCY = ("währung", "currency")
# Wer bezahlt hat, steht bei manchen Banken in einer anderen Spalte als der Empfänger.
PAYEE = ("partnername", "empfängername", "name zahlungsbeteiligter", "beguenstigter/zahlungspflichtiger", "auftraggeber/empfänger", "empfänger", "name")
PAYER = ("partnername", "auftraggebername", "name zahlungsbeteiligter", "beguenstigter/zahlungspflichtiger", "auftraggeber/empfänger", "auftraggeber", "name")
TEXT = ("buchungs-details", "buchungstext", "verwendungszweck", "buchungsinformationen", "umsatztext", "text", "description")
DETAIL = ("verwendungszweck", "zahlungsreferenz")
REFERENCE = ("buchungsreferenz",)
OWN = ("eigene iban", "auftragskonto")
FORMATS = ("%d.%m.%Y", "%d/%m/%Y", "%Y-%m-%d", "%d.%m.%y")
# Hinter dem Händler stehen bei Kartenzahlungen Karte, Datum und Uhrzeit.
CARD = re.compile(r"\s+K\d+\s+\d\d\.\d\d\..*|\s{3,}.*")
KIND = re.compile(r"^(LASTSCHRIFT|EINZUG|EINGANG|GUTSCHRIFT|ÜBERWEISUNG|UEBERWEISUNG|DAUERAUFTRAG)\s+(?=\S)", re.IGNORECASE)


class Unreadable(ValueError):
    """Mit einer Meldung, die direkt angezeigt werden kann."""


def _head(line: str, sep: str) -> list[str]:
    return [c.strip().strip("-").strip().lower() for c in next(csv.reader([line], delimiter=sep), [])]


def _find(text: str) -> tuple[int, str, list[str]] | None:
    """Zeile, Trennzeichen und Spalten der Kopfzeile. Manche Banken schreiben etwas darüber."""
    for n, line in enumerate(text.splitlines()[:15]):
        for sep in ";,\t":
            head = _head(line, sep)
            if any(c in head for c in DAY) and any(c in head for c in AMOUNT) and any(c in head for c in PAYEE + TEXT):
                return n, sep, head
    return None


def matches(text: str) -> bool:
    return _find(text) is not None


def _amount(text: str) -> float:
    text = re.sub(r"[^\d.,+-]", "", text.replace("−", "-"))
    if "," in text and text.rfind(",") > text.rfind("."):
        text = text.replace(".", "").replace(",", ".")
    else:
        text = text.replace(",", "")
    return float(text)


def balance(text: str) -> float | None:
    """Der eingetippte Kontostand."""
    if not text.strip():
        return None
    try:
        return _amount(text)
    except ValueError:
        raise Unreadable("Dieser Kontostand ist nicht lesbar.") from None


def _day(text: str) -> str:
    for f in FORMATS:
        try:
            return datetime.strptime(text[:10].strip(), f).date().isoformat()
        except ValueError:
            pass
    raise ValueError(text)


def parse(text: str) -> dict:
    """bank, own (Kontonummer oder leer), rows wie für spending.add und wie viele Zeilen in fremder Währung fehlen."""
    n, sep, head = _find(text)
    body = "\n".join(text.splitlines()[n + 1:])
    rows, own, foreign, seen = [], set(), 0, Counter()
    for line, cells in enumerate(csv.reader(io.StringIO(body), delimiter=sep), n + 2):
        if not any(c.strip() for c in cells):
            continue
        row = dict(zip(head, (c.strip() for c in cells), strict=False))
        first = lambda names: next((row[c] for c in names if row.get(c)), "")  # noqa: B023, E731
        if first(CURRENCY) not in ("", "EUR", "€"):
            foreign += 1
            continue
        try:
            day, amount = _day(first(DAY)), _amount(first(AMOUNT))
        except ValueError:
            raise Unreadable(f"Zeile {line} ist nicht lesbar. Nötig sind Datum und Betrag.") from None
        label = first(TEXT)
        name = first(PAYEE if amount < 0 else PAYER) or KIND.sub("", CARD.sub("", label)).split("/")[0].strip() or label
        note = " ".join(dict.fromkeys(x for x in (label, first(DETAIL)) if x))
        if ref := first(REFERENCE):
            ref = hashlib.sha256(ref.encode()).hexdigest()[:24]
        else:
            ref = spending.fingerprint(seen, day, amount, name, note)
        own.add(re.sub(r"\s", "", first(OWN)).upper())
        rows.append({"id": ref, "day": day, "amount": amount, "name": name, "note": " ".join(note.split())})
    if not rows:
        raise Unreadable("In der Datei stehen keine Umsätze in Euro.")
    if len(own - {""}) > 1:
        raise Unreadable("In der Datei stehen mehrere Konten. Lade bitte jedes Konto einzeln herunter.")
    bank = "George" if "buchungs-details" in head else "Bank Austria" if "interne notiz" in head else "Girokonto"
    return {"bank": bank, "own": max(own), "rows": rows, "foreign": foreign}


def run(text: str, name: str = "", balance: float | None = None) -> str:
    """balance: Kontostand laut Bank. Er steht in keiner der Dateien und ist nur beim ersten Mal nötig."""
    found = parse(text)
    mark, connected = spending.iban_mark(found["own"]), _connected(found)
    if connected:
        # Dieses Konto ist schon verbunden. Die Datei ergänzt nur ältere Umsätze, der Stand kommt von der Bank.
        new = spending.add(connected["id"], found["rows"])
        return _done(connected["name"], new, len(found["rows"]))
    name = name.strip()[:60] or found["bank"]
    aid = "csv-" + (mark or re.sub(r"\W+", "-", name.lower()).strip("-") or "konto")
    known = db.one("SELECT name, cash FROM accounts WHERE id=?", aid)
    if not known and balance is None:
        raise Unreadable("Gib beim ersten Mal auch den Kontostand an, der gerade bei deiner Bank steht.")
    # Wer einen Kontoauszug einliest, will ihn auch sehen.
    areas.turn_on("daily")
    with db.tx():
        if not known:
            db.q("INSERT INTO accounts(id,name,kind) VALUES(?,?,'giro')", aid, name)
        last = db.one("SELECT MAX(day) d FROM tx WHERE account=?", aid)["d"] or ""
        total = lambda: db.one("SELECT COALESCE(SUM(amount),0) s FROM tx WHERE account=? AND day>=?", aid, last)["s"]  # noqa: E731
        before = total()
        new = spending.add(aid, found["rows"])
        # Ohne neue Angabe wandert der Stand mit den Umsätzen, die seit dem letzten Mal dazugekommen sind.
        cash = balance if balance is not None else known["cash"] + total() - before
        db.q("UPDATE accounts SET cash=?, as_of=? WHERE id=?", round(cash, 2), int(time.time()), aid)
    return _done(known["name"] if known else name, new, len(found["rows"]))


def _connected(found: dict):
    """Das Konto, wenn es schon über die Bankverbindung da ist, erkannt an der IBAN oder an den gleichen Umsätzen."""
    mark, rows = spending.iban_mark(found["own"]), [(r["day"], round(r["amount"] * 100)) for r in found["rows"]]
    for aid, link in db.get("bank_links", {}).items():
        same_iban = mark and link.get("iban") == mark
        if same_iban or (not (mark and link.get("iban")) and spending.same_account(spending.bookings(aid), rows)):
            return db.one("SELECT id, name FROM accounts WHERE id=?", aid)
    return None


def _done(name: str, new: int, total: int) -> str:
    return f"{name}: {new} neue Umsätze übernommen, {total - new} waren schon da."
