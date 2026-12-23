"""Abgleich, Bewertung und Verlauf."""
import copy
import logging
import math
import statistics
import threading
import time
from bisect import bisect_right
from collections import defaultdict
from datetime import date, datetime, timedelta

from . import areas, assets, config, dates, db, logos, quotes, spending, traderepublic, work
from .importer import replace_positions, save_instrument

log = logging.getLogger("engine")
_lock = db.PerUser(threading.Lock)
KIND_NAMES = {"etf": "ETF", "stock": "Aktien", "crypto": "Krypto", "bond": "Anleihen", "derivative": "Derivate", "cash": "Cash"}


# --- Abgleich --------------------------------------------------------------------

def sync(min_age: int = 0, wait: bool = False) -> bool:
    """Ein Durchlauf. Läuft schon einer oder ist der letzte frisch, passiert nichts."""
    lock = _lock()
    if not lock.acquire(blocking=wait, timeout=90 if wait else -1):
        return False
    try:
        if time.time() - db.get("last_sync", 0) < min_age:
            return False
        live = _sync_tr()
        _sync_prices(live)
        _sync_indices()
        _snapshot()
        db.put("last_sync", int(time.time()))
        return True
    finally:
        lock.release()


def _sync_tr() -> dict:
    if not traderepublic.connected():
        return {}
    dadat = [r["isin"] for r in db.q("SELECT DISTINCT isin FROM positions WHERE account<>'tr'")]
    now = int(time.time())
    try:
        data = traderepublic.fetch(dadat)
    except traderepublic.SessionExpired:
        db.q("UPDATE accounts SET status='reauth', message=? WHERE id='tr'", "Bitte neu verbinden.")
        return {}
    except Exception as e:
        log.warning("TR-Abfrage fehlgeschlagen: %s", type(e).__name__)
        db.q("UPDATE accounts SET status='error', message=? WHERE id='tr'",
             "Gerade nicht erreichbar. Der nächste Versuch folgt automatisch.")
        return {}
    with db.tx():
        db.q("INSERT INTO accounts(id,name) VALUES('tr','Trade Republic') ON CONFLICT(id) DO NOTHING")
        for p in data["positions"]:
            m = data["meta"].get(p["isin"], {})
            save_instrument(p["isin"], m.get("name") or p.get("name"), m.get("kind", "stock"))
        replace_positions("tr", data["positions"])
        db.q("UPDATE accounts SET cash=?, as_of=?, status='live', message=NULL WHERE id='tr'", data["cash"], now)
    try:
        spending.add("tr", spending.from_tr_timeline(data["events"]))
    except (KeyError, ValueError, TypeError) as e:
        log.warning("Umsätze von TR nicht lesbar: %s", type(e).__name__)
    dates.save_plans(data.get("plans"))
    return data["quotes"]


def _save_price(isin: str, price: float, prev: float | None, ts: int, source: str) -> None:
    db.q("INSERT INTO prices VALUES(?,?,?,?,?) ON CONFLICT(isin) DO UPDATE SET "
         "price=excluded.price, prev=excluded.prev, ts=excluded.ts, source=excluded.source", isin, price, prev, ts, source)


def _plausible(isin: str, price: float) -> bool:
    """Schützt vor einem falsch aufgelösten Kürzel: Sprünge über 50 % in einer Woche werden verworfen."""
    old = db.one("SELECT price, ts FROM prices WHERE isin=?", isin)
    if not old or old["ts"] < time.time() - 7 * 86400:
        return True
    return 0.5 < price / old["price"] < 2


def _sync_prices(live: dict) -> None:
    for isin, p in live.items():
        _save_price(isin, p["price"], p["prev"], p.get("ts") or int(time.time()), "tr")
    held = db.q("SELECT DISTINCT i.isin, i.symbol FROM positions p JOIN instruments i USING(isin)")
    today = quotes.vienna_day()
    backfill = db.get("closes_day") != today
    long_ago = {r["isin"] for r in held if not db.one("SELECT 1 FROM closes WHERE isin=? LIMIT 1", r["isin"])}
    todo = {}
    for r in held:
        # Tagesschlüsse einmal am Tag, aktuelle Kurse nur für Titel, die TR nicht geliefert hat.
        if r["isin"] in live and not backfill and r["isin"] not in long_ago:
            continue
        symbol = r["symbol"]
        if not symbol:
            try:
                symbol = quotes.find_symbol(r["isin"])
            except Exception:
                symbol = None
            if not symbol:
                continue
            db.q("UPDATE instruments SET symbol=? WHERE isin=?", symbol, r["isin"])
        todo[r["isin"]] = symbol
    new = {i: s for i, s in todo.items() if i in long_ago}
    known = {i: s for i, s in todo.items() if i not in long_ago}
    results, errors = {}, {}
    for symbols, span in ((new, "5y"), (known, "1mo" if backfill else "5d")):
        if symbols:
            ok, bad = quotes.fetch(symbols, span)
            results.update(ok)
            errors.update(bad)
    for isin, c in results.items():
        if isin not in live:
            if not _plausible(isin, c["price"]):
                errors[isin] = "unplausibel"
                continue
            _save_price(isin, c["price"], c["prev"], c["ts"], "yahoo")
        with db.tx():
            for day, close in c["closes"].items():
                if day < today:
                    db.q("INSERT INTO closes VALUES(?,?,?) ON CONFLICT(isin,day) DO UPDATE SET close=excluded.close",
                         isin, day, close)
    if backfill and results and not errors:
        db.put("closes_day", today)
    db.put("price_errors", sorted(i for i in errors if i not in live))


INDICES = {"^GDAXI": "DAX", "^GSPC": "S&P 500"}


def _sync_indices() -> None:
    """Vergleichswerte für den Tagesrückblick, in Punkten. Fehlt einer, bleibt der letzte Stand."""
    today = quotes.vienna_day()
    for symbol in INDICES:
        full = db.get("index_day", {}).get(symbol) != today
        try:
            c = quotes.chart(symbol, "3mo" if full else "5d")
        except Exception as e:
            log.warning("Kein Stand für %s: %s", symbol, type(e).__name__)
            continue
        with db.tx():
            _save_price(symbol, c["price"], c["prev"], c["ts"], "yahoo")
            db.executemany("INSERT INTO closes VALUES(?,?,?) ON CONFLICT(isin,day) DO UPDATE SET close=excluded.close",
                           [(symbol, day, close) for day, close in c["closes"].items() if day < today])
            db.put("index_day", db.get("index_day", {}) | {symbol: today})


def _snapshot() -> None:
    # Merkt sich je Tag, was im Depot liegt, damit spätere Rückblicke mit der richtigen Stückzahl rechnen.
    today = quotes.vienna_day()
    with db.tx():
        db.q("DELETE FROM held WHERE day=?", today)
        db.q("INSERT INTO held SELECT ?, isin, SUM(qty) FROM positions GROUP BY isin", today)
    now = int(time.time())
    if note_start():
        # Messungen von heute kennen das neue Depot noch nicht und ergäben einen Sprung.
        midnight = datetime.combine(date.fromisoformat(today), datetime.min.time(), quotes.VIENNA).timestamp()
        db.q("DELETE FROM snapshots WHERE ts>=?", midnight)
    v = value_now()
    if not v["complete"]:
        return
    with db.tx():
        db.executemany("INSERT OR REPLACE INTO account_days VALUES(?,?,?,?)", [(aid, today, a["cash"], a["titles"]) for aid, a in depots().items()])
    db.q("INSERT OR REPLACE INTO snapshots VALUES(?,?,?)", now, v["value"], v["invested"])
    # Nach 60 Tagen reicht ein Wert pro Tag.
    db.q("DELETE FROM snapshots WHERE ts<? AND ts NOT IN (SELECT MAX(ts) FROM snapshots GROUP BY date(ts,'unixepoch'))",
         now - 60 * 86400)


# --- Bewertung -------------------------------------------------------------------

def value_now() -> dict:
    rows = db.q("SELECT p.qty,p.cost,r.price FROM positions p LEFT JOIN prices r USING(isin)")
    cash = db.one("SELECT COALESCE(SUM(cash),0) c FROM accounts WHERE kind='broker'")["c"]
    priced = [r for r in rows if r["price"] is not None]
    return {
        "value": sum(r["qty"] * r["price"] for r in priced) + cash,
        "invested": sum(r["qty"] * (r["cost"] if r["cost"] is not None else r["price"]) for r in priced) + cash,
        "complete": bool(rows) and len(priced) == len(rows),
    }


def depots() -> dict[str, dict]:
    """Je Depot Name, Cash und Wert der Titel."""
    out = {a["id"]: {"name": a["name"], "cash": a["cash"], "titles": 0.0} for a in db.q("SELECT id, name, cash FROM accounts WHERE kind='broker' ORDER BY name DESC")}
    for r in db.q("SELECT p.account, SUM(p.qty*r.price) v FROM positions p JOIN prices r USING(isin) GROUP BY p.account"):
        if r["account"] in out:
            out[r["account"]]["titles"] = r["v"]
    return out


def _spark(isin: str, price: float | None, points: int = 40) -> list[float]:
    """Kursverlauf eines Jahres in wenigen Punkten, für die kleinen Kurven in der Liste."""
    start = quotes.vienna_day(time.time() - 365 * 86400)
    closes = [r["close"] for r in db.q("SELECT close FROM closes WHERE isin=? AND day>=? ORDER BY day", isin, start)]
    if price is not None:
        closes.append(price)
    step = max(1, len(closes) // points)
    return [round(c, 4) for c in closes[::-1][::step][::-1]]


def portfolio() -> dict:
    today = quotes.vienna_day()
    accounts = [dict(r) for r in db.q("SELECT * FROM accounts WHERE kind='broker' ORDER BY name DESC")]
    names = {a["id"]: a["name"] for a in accounts}
    rows = db.q("SELECT p.*, i.name, i.kind, r.price, r.prev, r.ts, r.source FROM positions p "
                "JOIN instruments i USING(isin) LEFT JOIN prices r USING(isin)")
    merged: dict[str, dict] = {}
    totals = defaultdict(float)
    for r in rows:
        m = merged.setdefault(r["isin"], {
            "isin": r["isin"], "name": r["name"], "kind": r["kind"], "price": r["price"], "ts": r["ts"],
            "source": r["source"], "qty": 0.0, "value": 0.0, "cost": 0.0, "day": 0.0, "accounts": []})
        price = r["price"]
        value = r["qty"] * price if price is not None else 0.0
        m["qty"] += r["qty"]
        m["value"] += value
        m["accounts"].append({"name": names.get(r["account"], r["account"]), "qty": r["qty"]})
        m["cost"] = None if r["cost"] is None or m["cost"] is None else m["cost"] + r["qty"] * r["cost"]
        # Nur ein Kurs von heute ergibt eine Veränderung „heute“, am Wochenende also null.
        if price is not None and r["prev"] and quotes.vienna_day(r["ts"]) == today:
            m["day"] += r["qty"] * (price - r["prev"])
        totals[r["account"]] += value
    positions = sorted(merged.values(), key=lambda p: -p["value"])
    for a in accounts:
        a["value"] = totals[a["id"]] + a["cash"]
    cash = sum(a["cash"] for a in accounts)
    total = sum(p["value"] for p in positions) + cash
    for p in positions:
        p["gain"] = p["value"] - p["cost"] if p["cost"] is not None and p["price"] is not None else None
        p["gain_pct"] = p["gain"] / p["cost"] * 100 if p["gain"] is not None and p["cost"] else None
        p["buy_price"] = p["cost"] / p["qty"] if p["cost"] is not None and p["qty"] else None
        p["share"] = p["value"] / total if total else 0
        p["spark"] = _spark(p["isin"], p["price"])
    _moves(positions)
    known = [p for p in positions if p["gain"] is not None]
    wallet = spending.wallet()
    wallet_total = sum(a["value"] for a in wallet)
    things = assets.listing()
    things_total = sum(a["value"] for a in things)
    cost, day = sum(p["cost"] for p in known), sum(p["day"] for p in positions)
    return {
        "total": total, "cash": cash, "securities": total - cash, "cost": cost,
        "gain": sum(p["gain"] for p in known), "gain_pct": sum(p["gain"] for p in known) / cost * 100 if cost else None,
        "day": day, "day_pct": day / (total - day) * 100 if total - day else 0,
        "assets": things, "assets_total": things_total, "logos": logos.known(), "wallet": wallet, "wallet_total": wallet_total,
        "net": total + things_total + wallet_total,
        "areas": areas.on(), "running": work.running(), "assumed": assumed_until(), "positions": positions, "accounts": accounts, "kinds": KIND_NAMES,
        "missing": [p["name"] for p in positions if p["price"] is None],
        "price_errors": db.get("price_errors", []), "last_sync": db.get("last_sync"),
        "sync_minutes": config.SYNC_MINUTES,
    }


# --- Verlauf ---------------------------------------------------------------------

# YTD ist das laufende Jahr.
RANGES = {"1T": 0, "1W": 7, "1M": 31, "3M": 92, "YTD": 0, "1J": 366, "MAX": 36500}


def _begin(span: str) -> str:
    """Erster Tag eines Zeitraums."""
    if span == "YTD":
        return f"{quotes.vienna_day()[:4]}-01-01"
    return quotes.vienna_day(time.time() - RANGES[span] * 86400)


def _realized() -> list[tuple[str, float]]:
    """Gewinne aus Verkäufen, je Verkaufstag die Summe bis dahin."""
    held, out, total = defaultdict(lambda: [0.0, 0.0]), {}, 0.0
    for t in db.q("SELECT * FROM trades ORDER BY day, id"):
        lot, n = held[t["account"], t["isin"]], t["qty"]
        if n > 0:
            lot[0] += n
            lot[1] += n * t["price"]
        elif lot[0] > 0:
            sold = min(-n, lot[0])
            part = lot[1] * sold / lot[0]
            total += sold * t["price"] - part
            lot[0] -= sold
            lot[1] -= part
            out[t["day"]] = total
    return list(out.items())


def _moves(positions: list[dict]) -> None:
    """Je Titel und Zeitraum die Veränderung in Euro und Prozent. Käufe im Zeitraum zählen ab ihrem Kaufpreis."""
    trades = defaultdict(list)
    for t in db.q("SELECT isin, day, qty, price FROM trades"):
        trades[t["isin"]].append(t)
    for p in positions:
        since = [p["gain"], p["gain_pct"]]
        before = p["value"] - p["day"]
        p["moves"] = {"1T": [p["day"], p["day"] / before * 100 if before else None], "MAX": since}
        rows = db.q("SELECT day, close FROM closes WHERE isin=? ORDER BY day", p["isin"])
        days = [r["day"] for r in rows]
        for span in RANGES.keys() - {"1T", "MAX"}:
            if p["price"] is None or not rows:
                p["moves"][span] = [None, None]
                continue
            start = _begin(span)
            recent = [t for t in trades[p["isin"]] if t["day"] > start]
            first = rows[max(0, bisect_right(days, start) - 1)]["close"]
            put_in = max(0.0, p["qty"] - sum(t["qty"] for t in recent)) * first + sum(t["qty"] * t["price"] for t in recent if t["qty"] > 0)
            change = p["value"] + sum(-t["qty"] * t["price"] for t in recent if t["qty"] < 0) - put_in
            p["moves"][span] = [change, change / put_in * 100 if put_in else None]


def note_start() -> bool:
    """Merkt sich, seit wann jedes Depot in der App ist und was damals darin lag. Gibt True zurück, wenn etwas dazugekommen ist.

    Ein Depotauszug sagt nicht, wann gekauft wurde. Der Verlauf davor rechnet dann mit dem Bestand vom ersten Tag.
    Titel, die später ohne Käufe auftauchen, gelten als neu gekauft und wirken nicht zurück.
    """
    today, kept = quotes.vienna_day(), db.get("start")
    first = db.one("SELECT MIN(ts) t FROM snapshots")["t"]
    # Wer die App schon länger hat, bekommt keinen Verlauf doppelt: Alles gilt als von Anfang an dabei.
    since = quotes.vienna_day(first) if kept is None and first else today
    start, grown = copy.deepcopy(kept or {}), False
    for a in db.q("SELECT id, cash FROM accounts WHERE kind='broker'"):
        held = {r["isin"]: [r["qty"], r["cost"]] for r in db.q("SELECT isin, qty, cost FROM positions WHERE account=?", a["id"])}
        entry = start.get(a["id"])
        if not entry and (held or a["cash"]):
            entry = start[a["id"]] = {"day": since, "cash": 0, "titles": {}}
        if entry and entry["day"] == since:
            grown = grown or not held.keys() <= entry["titles"].keys()
            entry.update(cash=a["cash"], titles=held)
    for gone in start.keys() - {a["id"] for a in db.q("SELECT id FROM accounts")}:
        del start[gone]
    if start != kept:
        db.put("start", start)
    return grown


def _replay(until: str, trades: list, assumed: dict[str, list], cash_rows: dict, fixed_cash: float, closes) -> list[dict]:
    """Wert und Einsatz je Tag vor until. assumed: Titel ohne bekannte Käufe, mit Stückzahl und Einstand."""
    begin = [t["day"] for t in trades[:1]] + ([min(cash_rows)] if cash_rows else [])
    if assumed or fixed_cash:
        begin.append((date.fromisoformat(until) - timedelta(days=ASSUMED_DAYS)).isoformat())
    if not begin:
        return []
    qty, cost, last, cash = defaultdict(float), defaultdict(float), {}, {}
    out, i, day, end = [], 0, date.fromisoformat(min(begin)), date.fromisoformat(until)
    while day < end:
        key = day.isoformat()
        while i < len(trades) and trades[i]["day"] <= key:
            t = trades[i]
            isin, n = t["isin"], t["qty"]
            if n > 0:
                cost[isin] += n * t["price"]
            elif qty[isin] > 0:
                cost[isin] *= max(0.0, 1 + n / qty[isin])
            qty[isin] += n
            last[isin] = t["price"]
            i += 1
        cash.update(cash_rows.get(key, {}))
        value = 0.0
        for isin, n in qty.items():
            days, prices = closes[isin]
            k = bisect_right(days, key)
            value += n * (prices[k - 1] if k else last[isin])
        money = invested = sum(cash.values()) + fixed_cash
        invested += sum(cost.values())
        for isin, n, price in assumed:
            days, prices = closes[isin]
            if k := bisect_right(days, key):
                value += n * prices[k - 1]
                invested += n * (price if price is not None else prices[-1])
        out.append({"t": key, "value": round(value + money, 2), "invested": round(invested, 2)})
        day += timedelta(days=1)
    return out


ASSUMED_DAYS = 365


def _past(first: str) -> tuple[list[dict], dict[str, tuple[float, float]]]:
    """Rechnet nach, was vor der ersten Messung war: aus Käufen, Kontoständen und dem Bestand vom ersten Tag.

    Dazu je Tag nach der ersten Messung, was Depots wert waren, die erst später in die App kamen.
    """
    closes = defaultdict(lambda: ([], []))
    for r in db.q("SELECT * FROM closes ORDER BY day"):
        closes[r["isin"]][0].append(r["day"])
        closes[r["isin"]][1].append(r["close"])
    trades, start = db.q("SELECT * FROM trades ORDER BY day, id"), db.get("start", {})
    bought, balances = {(t["account"], t["isin"]) for t in trades}, defaultdict(lambda: defaultdict(dict))
    for r in db.q("SELECT * FROM cash_days"):
        balances[r["account"]][r["day"]][r["account"]] = r["balance"]
    groups = defaultdict(set)
    for aid in {t["account"] for t in trades} | set(balances) | set(start):
        groups[max(first, start.get(aid, {}).get("day", first))].add(aid)
    groups[first] |= set()
    lines = {}
    for until, accounts in groups.items():
        cash, fixed, assumed = defaultdict(dict), 0.0, []
        for aid in accounts:
            for day, row in balances[aid].items():
                cash[day].update(row)
            entry = start.get(aid, {"cash": 0, "titles": {}})
            assumed += [(isin, *held) for isin, held in entry["titles"].items() if (aid, isin) not in bought]
            if aid not in balances or not balances[aid]:
                fixed += entry["cash"]
        lines[until] = _replay(until, [t for t in trades if t["account"] in accounts], assumed, cash, fixed, closes)
    before, later = defaultdict(lambda: [0.0, 0.0]), {}
    for line in lines.values():
        for p in line:
            total = before[p["t"]]
            total[0] += p["value"]
            total[1] += p["invested"]
    later = {day: tuple(v) for day, v in before.items() if day >= first}
    return [{"t": day, "value": round(v[0], 2), "invested": round(v[1], 2)} for day, v in sorted(before.items()) if day < first], later


def assumed_until() -> str | None:
    """Bis zu welchem Tag der Verlauf zum Teil nur mit dem damaligen Bestand gerechnet ist."""
    bought = {(r["account"], r["isin"]) for r in db.q("SELECT DISTINCT account, isin FROM trades")}
    return max((e["day"] for aid, e in db.get("start", {}).items() if any((aid, isin) not in bought for isin in e["titles"])), default=None)


def history(span: str, everything: bool = True) -> list[dict]:
    snaps = db.q("SELECT * FROM snapshots ORDER BY ts")
    first_day = quotes.vienna_day(snaps[0]["ts"]) if snaps else quotes.vienna_day()
    start = _begin(span)
    if span in ("1T", "1W"):
        recent = [s for s in snaps if quotes.vienna_day(s["ts"]) >= start]
        if span == "1T":
            before = [s for s in snaps if quotes.vienna_day(s["ts"]) < start][-1:]
            recent = before + recent
    else:
        per_day = {quotes.vienna_day(s["ts"]): s for s in snaps}
        recent = [s for d, s in per_day.items() if d >= start]
    past, later = _past(first_day)
    points = []
    for s in recent:
        value, invested = later.get(quotes.vienna_day(s["ts"]), (0, 0))
        points.append({"t": datetime.fromtimestamp(s["ts"], quotes.VIENNA).isoformat(timespec="minutes"),
                       "value": round(s["value"] + value, 2), "invested": round(s["invested"] + invested, 2)})
    if span != "1T":
        points = [p for p in past if p["t"] >= start] + points
    # Käufe hängen am ersten Punkt ihres Tages.
    bought = {r["day"]: r["paid"] for r in db.q("SELECT day, SUM(qty*price) paid FROM trades WHERE qty>0 GROUP BY day")}
    for p in points:
        if paid := bought.pop(p["t"][:10], None):
            p["bought"] = round(paid, 2)
    if sales := _realized():
        days = [day for day, _ in sales]
        for p in points:
            if k := bisect_right(days, p["t"][:10]):
                p["realized"] = round(sales[k - 1][1], 2)
    if everything:
        at, everyday = assets.timeline(), spending.timeline()
        for p in points:
            value, paid = at(p["t"][:10])
            money = everyday(p["t"][:10])
            p["value"], p["invested"] = round(p["value"] + value + money, 2), round(p["invested"] + paid + money, 2)
    return points


def swing(values: list[float]) -> dict | None:
    """Schwankung im Jahr und größter Rückgang vom Höchststand, beides in Prozent."""
    if len(values) < 40:
        return None
    moves = [math.log(b / a) for a, b in zip(values, values[1:])]
    top, worst = values[0], 0.0
    for v in values:
        top = max(top, v)
        worst = min(worst, v / top - 1)
    return {"volatility_percent": round(statistics.stdev(moves) * math.sqrt(252) * 100, 1), "largest_fall_percent": round(worst * 100, 1)}


def longest_lines(lines: dict[str, dict]) -> list[str]:
    """Titel mit Kursen über fast den ganzen Zeitraum. Es zählt die Dauer und nicht die Zahl der Kurse, denn Krypto hat auch am Wochenende welche."""
    first = {i: date.fromisoformat(min(days)) for i, days in lines.items() if days}
    return [i for i in first if (first[i] - min(first.values())).days <= 60]


def depot_swing(aid: str) -> float | None:
    """Wie stark die heutigen Titel eines Depots im letzten Jahr schwankten, in Prozent im Jahr. None, wenn für zu viel davon Kurse fehlen."""
    held = {r["isin"]: r for r in db.q("SELECT p.isin, p.qty, r.price FROM positions p JOIN prices r USING(isin) WHERE p.account=? AND p.qty*r.price>0", aid)}
    since, lines = (date.fromisoformat(quotes.vienna_day()) - timedelta(days=365)).isoformat(), defaultdict(dict)
    for r in db.q("SELECT isin, day, close FROM closes WHERE day>=? AND close>0", since):
        if r["isin"] in held:
            lines[r["isin"]][r["day"]] = r["close"]
    used = longest_lines(lines)
    worth = lambda isins: sum(held[i]["qty"] * held[i]["price"] for i in isins)  # noqa: E731
    if not used or worth(used) < .7 * worth(held):
        return None
    days = sorted(set.intersection(*(set(lines[i]) for i in used)))
    found = swing([sum(held[i]["qty"] * lines[i][d] for i in used) for d in days])
    return found and found["volatility_percent"]


def depot_days(aid: str, days: list[str]) -> list[tuple[float, float]]:
    """Cash und Wert der Titel eines Depots an diesen Tagen, aufsteigend.

    Gemessen wird das einmal am Tag. Davor zählt der heutige Bestand ohne spätere Käufe.
    """
    seen = {r["day"]: (r["cash"], r["titles"]) for r in db.q("SELECT day, cash, titles FROM account_days WHERE account=? ORDER BY day", aid)}
    known, first = list(seen), min(seen, default="9999")
    trades = defaultdict(list)
    for t in db.q("SELECT isin, day, qty FROM trades WHERE account=?", aid):
        trades[t["isin"]].append((t["day"], t["qty"]))
    titles = []
    if days[0] < first:
        held = {r["isin"]: r for r in db.q("SELECT p.isin, p.qty, r.price FROM positions p LEFT JOIN prices r USING(isin) WHERE p.account=?", aid)}
        for isin in held.keys() | trades.keys():
            closes = db.q("SELECT day, close FROM closes WHERE isin=? ORDER BY day", isin)
            now = held.get(isin)
            titles.append((now["qty"] if now else 0.0, trades[isin], [c["day"] for c in closes], [c["close"] for c in closes], (now["price"] if now else None) or 0.0))
    balances = db.q("SELECT day, balance FROM cash_days WHERE account=? ORDER BY day", aid)
    cash_days, cash = [b["day"] for b in balances], (db.one("SELECT cash FROM accounts WHERE id=?", aid) or {"cash": 0.0})["cash"]
    out = []
    for day in days:
        if day >= first:
            out.append(seen[known[bisect_right(known, day) - 1]])
            continue
        value = 0.0
        for qty, bought, on, close, price in titles:
            n = max(0.0, qty - sum(q for d, q in bought if d > day))
            k = bisect_right(on, day)
            value += n * (close[k - 1] if k else close[0] if close else price)
        k = bisect_right(cash_days, day)
        out.append((balances[k - 1]["balance"] if k else 0.0 if balances else cash, value))
    return out


def saving_rate() -> float | None:
    """Was in den letzten drei Monaten im Schnitt pro Monat neu ins Depot kam."""
    points = history("3M", False)
    if len(points) < 2:
        return None
    days = (date.fromisoformat(points[-1]["t"][:10]) - date.fromisoformat(points[0]["t"][:10])).days
    return round((points[-1]["invested"] - points[0]["invested"]) / days * 30.44, 2) if days >= 28 else None


def price_history(isin: str, span: str) -> list[dict]:
    start = _begin(span)
    out = [{"t": r["day"], "value": r["close"]} for r in
           db.q("SELECT day, close FROM closes WHERE isin=? AND day>=? ORDER BY day", isin, start)]
    now = db.one("SELECT price, ts FROM prices WHERE isin=?", isin)
    if now:
        day = quotes.vienna_day(now["ts"])
        out = [p for p in out if p["t"] < day] + [{"t": day, "value": now["price"]}]
    return out
