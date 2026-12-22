"""Datei-Import: DADAT-Depotbestand, Trade-Republic-Transaktionen, Kontoauszüge und eigene Listen (CSV), Startbestand (JSON)."""
import csv
import io
import json
import re
from collections import defaultdict
from datetime import datetime
from zoneinfo import ZoneInfo

from . import db, spending, statement

ISIN = re.compile(r"\b[A-Z]{2}[A-Z0-9]{9}\d\b")
KIND = {"STOCK": "stock", "FUND": "etf", "CRYPTO": "crypto", "BOND": "bond", "DERIVATIVE": "derivative"}


# Mehr verschiedene Titel hat niemand, und für jeden fragt die App regelmäßig Kurse ab.
MAX_INSTRUMENTS = 500


class ImportFailed(ValueError):
    pass


# Englische Spaltennamen der eigenen Liste.
COLUMNS = {"date": "datum", "type": "art", "shares": "stück", "price": "kurs", "account": "konto"}


def _de(value: str) -> float:
    return float(value.strip().replace(".", "").replace(",", "."))


def _en(value: str) -> float:
    return float(value.strip().replace(",", ""))


def _f(value) -> float:
    return float(value) if value not in (None, "") else 0.0


def decode(raw: bytes) -> str:
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", "replace")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252")


def save_instrument(isin: str, name: str | None, kind: str) -> None:
    """Ein schon vergebener Name bleibt, damit ein Import ihn nicht mit Depotkürzeln überschreibt."""
    db.q("INSERT INTO instruments(isin,name,kind) VALUES(?,?,?) ON CONFLICT(isin) DO NOTHING", isin, name or isin, kind)
    if db.one("SELECT COUNT(*) n FROM instruments")["n"] > MAX_INSTRUMENTS:
        raise ImportFailed(f"Mehr als {MAX_INSTRUMENTS} verschiedene Wertpapiere gehen nicht.")


def replace_positions(account: str, positions: list[dict]) -> None:
    old = {r["isin"]: r["cost"] for r in db.q("SELECT isin,cost FROM positions WHERE account=?", account)}
    db.q("DELETE FROM positions WHERE account=?", account)
    for p in positions:
        cost = p["cost"] if p.get("cost") is not None else old.get(p["isin"])
        db.q("INSERT INTO positions VALUES(?,?,?,?)", account, p["isin"], p["qty"], cost)


def _account(aid: str, name: str) -> None:
    db.q("INSERT INTO accounts(id,name) VALUES(?,?) ON CONFLICT(id) DO NOTHING", aid, name)


def run(raw: bytes, name: str = "", balance: float | None = None) -> str:
    """name und balance gelten nur für den Kontoauszug eines Girokontos."""
    text = decode(raw)
    if text.lstrip().startswith("{"):
        return _seed(text)
    if "WP-Identifikation" in text[:300]:
        return _dadat(text)
    if '"transaction_id"' in text[:600] or "transaction_id" in text[:600]:
        return _tr_csv(text)
    if template := _template(text):
        return _from_template(text, template)
    head = {COLUMNS.get(c.strip().lower(), c.strip().lower()) for c in re.split("[;,]", text.split("\n", 1)[0])}
    if {"isin", "datum", "kurs"} <= head:
        return _list(text)
    if statement.matches(text):
        try:
            return statement.run(text, name, balance)
        except statement.Unreadable as e:
            raise ImportFailed(str(e)) from None
    raise _unknown()


def _unknown() -> ImportFailed:
    return ImportFailed("Diese Datei kenne ich nicht. Vielleicht gibt es dafür ein Plugin. Ohne Plugin gehen der DADAT-Depotbestand, der Trade-Republic-Export, "
                        "Kontoauszüge von George und Bank Austria, die Startdatei und eine Liste mit Datum, ISIN, Name, Stück, Kurs und Konto.")


def _list(text: str) -> str:
    """Eigene Liste für jedes andere Depot: je Zeile ein Kauf, ein Verkauf hat eine negative Stückzahl."""
    from . import depot
    sep, accounts, meta = ";" if ";" in text.split("\n", 1)[0] else ",", defaultdict(list), {}
    english = "date" in text.split("\n", 1)[0].lower()
    number = _en if english or sep == "," else _de
    for n, raw in enumerate(csv.DictReader(io.StringIO(text), delimiter=sep), 2):
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in raw.items() if isinstance(v, str)}
        row = {COLUMNS.get(k, k): v for k, v in row.items()}
        if not any(row.values()):
            continue
        # Der Export eines Depots sieht ähnlich aus, hat aber andere Zahlen und Verkäufe ohne Minus.
        if row.get("art", "").lower() in ("buy", "sell", "kauf", "verkauf", "savings plan", "sparplan"):
            raise _unknown()
        try:
            isin, day = row["isin"].upper(), row["datum"]
            day = (datetime.strptime(day, "%d.%m.%Y") if "." in day else datetime.strptime(day, "%Y-%m-%d")).date().isoformat()
            qty, price, account = number(row["stück"]), number(row["kurs"]), row.get("konto") or "Depot"
            if not ISIN.fullmatch(isin) or not qty or price <= 0:
                raise ValueError
        except (KeyError, ValueError):
            raise ImportFailed(f"Zeile {n} ist nicht lesbar. Nötig sind Datum, ISIN, Stück und Kurs in Euro.") from None
        accounts[account].append((day, isin, qty, price))
        kind = {"etf": "etf", "fonds": "etf", "fund": "etf", "krypto": "crypto", "crypto": "crypto", "anleihe": "bond", "bond": "bond"}.get(row.get("art", "").lower(), "stock")
        meta[isin] = (row.get("name") or isin, kind)
    if not accounts:
        raise ImportFailed("Die Liste ist leer.")
    with db.tx():
        for isin, (name, kind) in meta.items():
            save_instrument(isin, name, kind)
        for name, trades in accounts.items():
            aid = depot.by_name(name) or "liste-" + re.sub(r"\W+", "-", name.lower()).strip("-")
            _account(aid, name[:60])
            _history(aid, trades, {})
            replace_positions(aid, holdings(trades))
            db.q("UPDATE accounts SET as_of=? WHERE id=?", int(datetime.now().timestamp()), aid)
    return f"{sum(map(len, accounts.values()))} Käufe und Verkäufe übernommen. Depots: {len(accounts)}."


FUND = re.compile(r"\b(ETF|UCITS|ISHARES|XTRACKERS|AMUNDI|VANGUARD|MSCI|SPDR|INVESCO)\b", re.IGNORECASE)
DATES = {"YYYY-MM-DD": "%Y-%m-%d", "DD.MM.YYYY": "%d.%m.%Y", "DD/MM/YYYY": "%d/%m/%Y", "MM/DD/YYYY": "%m/%d/%Y"}


def _cells(line: str, template: dict) -> list[str]:
    return [c.strip() for c in next(csv.reader([line], delimiter=template["delimiter"]), [])]


def _template(text: str) -> dict | None:
    """Vorlage aus einem Plugin, deren Spalten alle in der Kopfzeile stehen."""
    head = text.split("\n", 1)[0].strip()
    return next((t for p in db.get("plugins", []) for t in p["imports"] if set(t["header"]) <= set(_cells(head, t))), None)


def _from_template(text: str, t: dict) -> str:
    from . import depot
    c, number, trades, meta, skipped = t["columns"], _de if t["decimal"] == "," else _en, [], {}, 0
    for n, raw in enumerate(csv.DictReader(io.StringIO(text), delimiter=t["delimiter"]), 2):
        row = {(k or "").strip(): v.strip() for k, v in raw.items() if isinstance(v, str)}
        if not any(row.values()):
            continue
        kind = row.get(c["type"]) if "type" in c else None
        if any(row.get(k) not in values for k, values in t["only"].items()) or ("type" in c and kind not in t["buy"] + t["sell"]):
            skipped += 1
            continue
        try:
            isin, qty, price = row[c["isin"]].upper(), number(row[c["shares"]]), number(row[c["price"]])
            day = datetime.strptime(row[c["day"]][:10], DATES[t["date"]]).date().isoformat()
            if not ISIN.fullmatch(isin) or not qty or price <= 0:
                raise ValueError
        except (KeyError, ValueError):
            raise ImportFailed(f"Zeile {n} passt nicht zur Vorlage des Plugins.") from None
        if "type" in c:
            qty = -abs(qty) if kind in t["sell"] else abs(qty)
        trades.append((day, isin, qty, price))
        meta[isin] = row.get(c.get("name"), "") or isin
    if not trades:
        raise ImportFailed("In der Datei stehen keine Käufe oder Verkäufe.")
    # Neueste zuerst ist bei Exporten üblich, gerechnet wird der Reihe nach.
    if trades[0][0] > trades[-1][0]:
        trades.reverse()
    aid = depot.by_name(t["account"]) or "plugin-" + re.sub(r"\W+", "-", t["account"].lower()).strip("-")
    with db.tx():
        for isin, name in meta.items():
            save_instrument(isin, name[:80], "etf" if t["kind"] == "stock" and FUND.search(name) else t["kind"])
        _account(aid, t["account"])
        _history(aid, trades, {})
        replace_positions(aid, holdings(trades))
        db.q("UPDATE accounts SET as_of=? WHERE id=?", int(datetime.now().timestamp()), aid)
    return f"{t['account']}: {len(trades)} Käufe und Verkäufe übernommen, {skipped} andere Zeilen ausgelassen."


def _dadat(text: str) -> str:
    positions, as_of = [], None
    for row in csv.reader(io.StringIO(text), delimiter=";"):
        if len(row) >= 9 and row[0].strip().lower() == "isin":
            try:
                positions.append({"isin": row[1].strip(), "name": " ".join(row[2].split()),
                                  "kind": "etf" if "ETF" in row[3] else "stock", "qty": _de(row[5]), "cost": _de(row[6])})
            except ValueError:
                raise ImportFailed("Eine Zeile im Depotbestand ist nicht lesbar.") from None
        elif m := re.search(r"Erzeugt: (\d\d\.\d\d\.\d{4} \d\d:\d\d:\d\d)", ";".join(row)):
            as_of = datetime.strptime(m[1], "%d.%m.%Y %H:%M:%S").replace(tzinfo=ZoneInfo("Europe/Vienna"))
    if not positions:
        raise ImportFailed("In der Datei stehen keine Positionen.")
    with db.tx():
        _account("dadat", "DADAT")
        for p in positions:
            save_instrument(p["isin"], p["name"], p["kind"])
        replace_positions("dadat", positions)
        db.q("UPDATE accounts SET as_of=? WHERE id='dadat'", int(as_of.timestamp()) if as_of else None)
    return f"DADAT: {len(positions)} Positionen übernommen."


def _tr_csv(text: str) -> str:
    rows = list(csv.DictReader(io.StringIO(text)))
    try:
        rows.sort(key=lambda r: r["datetime"])
        trades, cash_days, cash, meta = [], {}, 0.0, {}
        for r in rows:
            cash += _f(r["amount"]) + _f(r["fee"]) + _f(r["tax"])
            cash_days[r["date"]] = round(cash, 2)
            if r["type"] in ("BUY", "SELL"):
                found = ISIN.search(r["description"]) or ISIN.search(r["symbol"])
                if not found:
                    raise ImportFailed(f"Zu {r['name']} fehlt die ISIN.")
                qty = abs(_f(r["shares"])) * (1 if r["type"] == "BUY" else -1)
                trades.append((r["date"], found[0], qty, _f(r["price"])))
                meta[found[0]] = (r["name"], KIND.get(r["asset_class"], "stock"))
    except (KeyError, ValueError) as e:
        if isinstance(e, ImportFailed):
            raise
        raise ImportFailed("Der Trade-Republic-Export hat ein unbekanntes Format.") from None
    if not rows:
        raise ImportFailed("Der Export ist leer.")
    with db.tx():
        _account("tr", "Trade Republic")
        for isin, (name, kind) in meta.items():
            save_instrument(isin, name, kind)
        _history("tr", trades, cash_days)
        # Ist das Konto live verbunden, gelten Bestand und Guthaben von dort.
        if db.get("tr_session") is None:
            replace_positions("tr", holdings(trades))
            as_of = int(datetime.fromisoformat(rows[-1]["datetime"].replace("Z", "+00:00")).timestamp())
            db.q("UPDATE accounts SET cash=?, as_of=? WHERE id='tr'", round(cash, 2), as_of)
    new = spending.add("tr", spending.from_tr_csv(rows))
    return f"Trade Republic: {new} neue Umsätze und {len(trades)} Käufe und Verkäufe übernommen."


def holdings(trades: list[tuple]) -> list[dict]:
    """Bestand mit Durchschnittskosten. Verkäufe senken die Kosten anteilig."""
    qty, cost = defaultdict(float), defaultdict(float)
    for _, isin, n, price in sorted(trades, key=lambda t: t[0]):
        if n > 0:
            cost[isin] += n * price
        elif qty[isin] > 0:
            cost[isin] *= max(0.0, 1 + n / qty[isin])
        qty[isin] += n
    return [{"isin": i, "qty": round(q, 8), "cost": cost[i] / q} for i, q in qty.items() if q > 1e-7]


def _history(account: str, trades: list[tuple], cash_days: dict[str, float]) -> None:
    db.q("DELETE FROM trades WHERE account=?", account)
    db.q("DELETE FROM cash_days WHERE account=?", account)
    for day, isin, qty, price in trades:
        db.q("INSERT INTO trades(account,day,isin,qty,price) VALUES(?,?,?,?,?)", account, day, isin, qty, price)
    for day, balance in cash_days.items():
        db.q("INSERT INTO cash_days VALUES(?,?,?)", account, day, balance)


def _seed(text: str) -> str:
    try:
        data = json.loads(text)
        if "monet_export" in data:
            from .transfer import restore
            return restore(data)
        with db.tx():
            for i in data["instruments"]:
                save_instrument(i["isin"], i["name"], i["kind"])
                db.q("UPDATE instruments SET name=?, kind=? WHERE isin=?", i["name"], i["kind"], i["isin"])
                if i.get("symbol"):
                    db.q("UPDATE instruments SET symbol=? WHERE isin=?", i["symbol"], i["isin"])
            for a in data["accounts"]:
                _account(a["id"], a["name"])
                trades = [(t["day"], t["isin"], float(t["qty"]), float(t["price"])) for t in a["trades"]]
                _history(a["id"], trades, a["cash_days"])
                if a["id"] == "tr" and db.get("tr_session") is not None:
                    continue
                replace_positions(a["id"], holdings(trades))
                db.q("UPDATE accounts SET cash=?, as_of=?, kind=? WHERE id=?", a["cash"], a["as_of"], a.get("kind", "broker"), a["id"])
            for r in data.get("rules", []):
                if r["category"] not in spending.CATEGORIES:
                    raise ValueError
                spending.set_rule(spending.key(r["name"]), r["category"], "user")
            from . import goals  # Erst hier, denn goals braucht engine und engine diese Datei.
            for g in data.get("goals", []):
                if not db.one("SELECT 1 FROM goals WHERE name=?", g["name"]):
                    goals.save(None, g["name"], float(g["target"]), g["source"], 0, float(g["monthly"]), float(g["rate"]), g.get("due"), goals.check_steps(g.get("steps", [])))
            for account, rows in data.get("spending", {}).items():
                spending.add(account, rows)
    except (KeyError, TypeError, ValueError, AttributeError):
        raise ImportFailed("Die Startdatei ist beschädigt.") from None
    return f"Startbestand mit {len(data['instruments'])} Titeln übernommen."
