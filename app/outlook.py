"""Was von den Wertpapieren eines Depots zu erwarten ist: mittlere Rendite und Schwankung im Jahr, je Titel und zusammen.

Grundlage sind Monatskurse jedes Titels über bis zu 20 Jahre, Ausschüttungen eingerechnet. Drei Dinge halten das nüchtern:
- Frühere Gewinne sagen wenig über künftige. Die eigene Rendite eines Titels zählt nur so viel, wie seine Kurse hergeben, sonst gilt ein üblicher Wert.
- Bei kurzer Kursgeschichte zählt zum Teil die übliche Schwankung seiner Art.
- Das letzte Jahr zählt bei der Schwankung etwas mehr, denn unruhige Zeiten halten oft an.
"""
import logging
import math
import statistics
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from . import db, quotes

log = logging.getLogger("outlook")
MONTHS = 240
# Übliche Schwankung im Jahr je Art
USUAL = {"etf": .16, "stock": .30, "crypto": .75, "bond": .06, "derivative": .50}
# Üblicher Ertrag im Jahr: sicheres Geld, dazu ein Aufschlag für das Risiko, der ab der Schwankung eines breiten Aktienfonds nicht weiter steigt.
SAFE, EXTRA, BROAD = .025, .04, .16
# Wie weit der wahre Ertrag eines Titels vom üblichen abweichen dürfte
APART = .02
RECENT, FEW = .3, 24
# Noch größere Sprünge in einem Monat sind Fehler in den Kursen.
JUMP = {"crypto": 3.0}
ALIKE = .5


def refresh() -> None:
    """Lädt die Monatskurse der Titel im Depot, je Titel höchstens einmal im Monat, nach einem Fehler am nächsten Tag wieder."""
    today = quotes.vienna_day()
    asked, old = db.get("months_at", {}), (date.fromisoformat(today) - timedelta(days=25)).isoformat()
    held = {r["isin"]: r["symbol"] for r in db.q("SELECT DISTINCT i.isin, i.symbol FROM positions p JOIN instruments i USING(isin) WHERE i.symbol IS NOT NULL")}
    due = {i: s for i, s in held.items() if i not in asked or asked[i]["day"] < (old if asked[i]["ok"] else today)}
    if not due:
        return
    with ThreadPoolExecutor(6) as pool:
        answers = {isin: pool.submit(quotes.months, symbol) for isin, symbol in due.items()}
    with db.tx():
        for isin, answer in answers.items():
            try:
                found = answer.result()
                db.q("DELETE FROM month_closes WHERE isin=?", isin)
                db.executemany("INSERT INTO month_closes VALUES(?,?,?)", [(isin, m, c) for m, c in found.items()])
            except Exception as e:
                log.warning("Keine Monatskurse für %s: %s", due[isin], type(e).__name__)
                found = None
            asked[isin] = {"day": today, "ok": found is not None}
        db.q("DELETE FROM month_closes WHERE isin NOT IN (SELECT isin FROM positions)")
        db.put("months_at", {i: a for i, a in asked.items() if i in held})


def moves(closes: dict[str, float], kind: str) -> dict[str, float]:
    """Monat -> Veränderung, als Logarithmus. Nur zwischen Monaten, die aufeinander folgen."""
    out, months = {}, sorted(closes)[-MONTHS - 1:]
    number = lambda m: int(m[:4]) * 12 + int(m[5:7])  # noqa: E731
    for a, b in zip(months, months[1:]):
        step = math.log(closes[b] / closes[a])
        if number(b) - number(a) == 1 and abs(step) <= JUMP.get(kind, 1.2):
            out[b] = step
    return out


def title(steps: dict[str, float], kind: str) -> dict:
    """Erwarteter Ertrag (mean, im Durchschnitt), Schwankung (swing), Jahre mit Kursen und der größte Rückgang."""
    usual, values = USUAL.get(kind, USUAL["stock"]), [steps[m] for m in sorted(steps)]
    n, swing, fall = len(values), usual, None
    if n >= 6:
        recent = values[-12:]
        own = (1 - RECENT) * statistics.variance(values) * 12 + RECENT * statistics.fmean(v * v for v in recent) * 12
        weight = n / (n + FEW)
        swing = math.sqrt(weight * own + (1 - weight) * usual ** 2)
        level = top = fall = 0.0
        for v in values:
            level += v
            top = max(top, level)
            fall = min(fall, math.exp(level - top) - 1)
    # Bei Krypto gibt es keinen Ertrag, der sich begründen ließe.
    mean = 0.0 if kind == "crypto" else SAFE + EXTRA * min(1, swing / BROAD)
    if n >= 12 and kind != "crypto":
        past = math.exp(statistics.fmean(values) * 12 + swing ** 2 / 2) - 1
        mean += APART ** 2 / (APART ** 2 + swing ** 2 / (n / 12)) * (past - mean)
    return {"mean": mean, "swing": swing, "years": n / 12 if n >= 6 else 0, "fall": fall}


def growth(mean: float, swing: float) -> float:
    """Mittlerer Fall im Jahr. Starke Schwankung drückt ihn unter den Durchschnitt. Ein Verlust gilt nie als Normalfall."""
    return max(0.0, math.log(1 + mean) - swing ** 2 / 2)


def _alike(a: dict[str, float], b: dict[str, float]) -> float:
    """Wie sehr zwei Titel gemeinsam steigen und fallen, bei wenigen gemeinsamen Monaten nahe am üblichen Wert."""
    both = sorted(a.keys() & b.keys())
    if len(both) < 12:
        return ALIKE
    x, y = [a[m] for m in both], [b[m] for m in both]
    if not statistics.pstdev(x) or not statistics.pstdev(y):
        return ALIKE
    weight = len(both) / (len(both) + FEW)
    return weight * statistics.correlation(x, y) + (1 - weight) * ALIKE


def together(titles: list[dict]) -> dict:
    """titles: value, mean, swing und steps je Titel. Wer verschiedene Titel hat, schwankt weniger als jeder für sich."""
    total = sum(t["value"] for t in titles)
    share = [t["value"] / total for t in titles]
    spread = sum(p * q * a["swing"] * b["swing"] * (1 if a is b else _alike(a["steps"], b["steps"]))
                 for p, a in zip(share, titles) for q, b in zip(share, titles))
    swing = math.sqrt(max(0.0, spread))
    return {"growth": growth(sum(p * t["mean"] for p, t in zip(share, titles)), swing), "swing": swing}


def _percent(log_growth: float) -> float:
    return round((math.exp(log_growth) - 1) * 100, 1)


def depots() -> dict[str, dict]:
    """Je Depot growth (mittlere Rendite) und swing (Schwankung), beides in Prozent im Jahr, dazu dasselbe je Titel."""
    closes, held = {}, {}
    for r in db.q("SELECT * FROM month_closes"):
        closes.setdefault(r["isin"], {})[r["month"]] = r["close"]
    known = {}
    for r in db.q("SELECT p.account, p.isin, i.name, i.kind, p.qty*r.price value FROM positions p JOIN prices r USING(isin) JOIN instruments i USING(isin) WHERE p.qty*r.price>0 ORDER BY value DESC"):
        if r["isin"] not in known:
            steps = moves(closes.get(r["isin"], {}), r["kind"])
            known[r["isin"]] = title(steps, r["kind"]) | {"steps": steps}
        held.setdefault(r["account"], []).append(known[r["isin"]] | {"name": r["name"], "value": r["value"]})
    out = {}
    for account, titles in held.items():
        both = together(titles)
        out[account] = {"growth": _percent(both["growth"]), "swing": round(both["swing"] * 100, 1), "titles": [
            {"name": t["name"], "value": round(t["value"], 2), "growth": _percent(growth(t["mean"], t["swing"])), "swing": round(t["swing"] * 100, 1),
             "years": round(t["years"], 1), "fall": round(t["fall"] * 100, 1) if t["fall"] is not None else None} for t in titles]}
    return out
