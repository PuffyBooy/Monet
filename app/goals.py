"""Sparziele. Die Prognose rechnet die Oberfläche, damit sie beim Ändern sofort mitläuft.

target ist der Betrag, der mindestens nötig ist. steps sind Beträge darüber, aufsteigend: [{"name", "amount"}]. Ohne Namen ist es der Wunschbetrag.
Bei source='pick' sagt parts, welches Geld zählt: [{"account", "part", "amount"}]. part ist all, cash, titles oder amount,
amount heißt: höchstens dieser Betrag. Sachwerte stehen dort als "asset:<Nummer>". saved kommt dort als fester Betrag dazu.
"""
import json
import time
from collections import defaultdict
from datetime import date, timedelta

from . import areas, assets, db, engine, outlook, quotes, spending

SOURCES = {"depot": "Depot und Cash", "all": "Depot, Konten und Bargeld", "wallet": "Konten und Bargeld", "own": "Eigener Betrag", "pick": "Ausgewählte Konten"}
PARTS = ("all", "cash", "titles", "amount")
MAX_STEPS = 3


def accounts() -> list[dict]:
    """Alles, was sich für ein Ziel auswählen lässt."""
    ahead = outlook.depots()
    out = [{"id": aid, "name": a["name"], "kind": "broker", "cash": round(a["cash"], 2), "titles": round(a["titles"], 2), "value": round(a["cash"] + a["titles"], 2),
            "outlook": ahead.get(aid)}
           for aid, a in engine.depots().items()]
    out += [{"id": a["id"], "name": a["name"], "kind": "cash" if a["id"] == "cash" else "giro", "cash": a["value"], "titles": 0, "value": a["value"]} for a in spending.wallet()]
    shown = "things" in areas.on()
    return out + [{"id": f"asset:{a['id']}", "name": a["name"], "kind": "thing", "cash": round(a["value"], 2), "titles": 0, "value": round(a["value"], 2),
                   "shown": shown, **assets.yearly(a)} for a in assets.listing()]


def _claim(part: dict, cash: float, titles: float) -> tuple[float, float, float]:
    """Wie viel ein Ziel von einem Konto zählt: gesamt, davon sicher Cash, davon sicher Titel."""
    if part["part"] == "cash":
        return cash, cash, 0.0
    if part["part"] == "titles":
        return titles, 0.0, titles
    total = cash + titles
    if part["part"] == "amount":
        return max(0.0, min(part["amount"], total)), 0.0, 0.0
    return total, cash, titles


def _parts(goal: dict, known: list[dict]) -> list[dict]:
    """Auch die allgemeinen Quellen als Liste von Konten."""
    if goal["source"] == "pick":
        return goal["parts"]
    kinds = {"depot": ("broker",), "wallet": ("giro", "cash"), "all": ("broker", "giro", "cash")}.get(goal["source"], ())
    return [{"account": a["id"], "part": "all", "amount": None} for a in known if a["kind"] in kinds]


def listing(depot: float) -> list[dict]:
    known = {a["id"]: a for a in accounts()}
    wallet = sum(a["value"] for a in known.values() if a["kind"] in ("giro", "cash"))
    have = {"depot": depot, "wallet": wallet, "all": depot + wallet}
    photos = {p["goal"]: {k: p[k] for k in ("width", "height", "color", "at")} | {"cut": bool(p["cut"])} for p in db.q("SELECT goal, width, height, color, cut, at FROM goal_photos")}
    out = []
    for r in db.q("SELECT * FROM goals ORDER BY created, id"):
        g = dict(r) | {"steps": json.loads(r["steps"]), "parts": json.loads(r["parts"]), "photo": photos.get(r["id"])}
        # 0 und 5 % waren bisher vorgegeben. Nur wer selbst etwas anderes eingetragen hat, behält seine Rendite.
        g["auto"] = g["rate"] in (0, 5) if g["auto"] is None else bool(g["auto"])
        if g["source"] == "pick":
            g["have"] = g["saved"] + sum(_claim(p, known[p["account"]]["cash"], known[p["account"]]["titles"])[0] for p in g["parts"] if p["account"] in known)
        else:
            g["have"] = have.get(g["source"], g["saved"])
        g["have"] = round(g["have"], 2)
        out.append(g)
    return out


def doubled(goals: list[dict], known: list[dict]) -> dict | None:
    """Geld, das bei mehr als einem Ziel zählt: wie viel, auf welchen Konten und bei welchen Zielen."""
    claims = defaultdict(list)
    for g in goals:
        for p in _parts(g, known):
            claims[p["account"]].append((g["id"], p))
    amount, names, ids = 0.0, [], set()
    for a in known:
        rows = [(gid, _claim(p, a["cash"], a["titles"])) for gid, p in claims[a["id"]]]
        total, cash, titles = (sum(c[k] for _, c in rows) for k in range(3))
        twice = min(a["value"], max(total - a["value"], cash - a["cash"], titles - a["titles"]))
        if len(rows) > 1 and twice >= .01:
            amount += twice
            names.append(a["name"])
            ids |= {gid for gid, c in rows if c[0] > 0}
    return {"amount": round(amount, 2), "accounts": names, "goals": sorted(ids)} if ids else None


def _days(count: int = 366) -> list[str]:
    """Ein Jahr zurück, die letzten drei Monate genauer."""
    today = date.fromisoformat(quotes.vienna_day())
    return [(today - timedelta(days=n)).isoformat() for n in range(count, -1, -1) if n % (2 if n <= 92 else 6) == 0]


def with_history(goals: list[dict], known: list[dict]) -> list[dict]:
    """Ergänzt je Ziel, wie viel bisher da war. Der letzte Punkt ist der heutige Stand."""
    days, kinds, lines = _days(), {a["id"]: a["kind"] for a in known}, {}

    def line(aid: str) -> list[tuple[float, float]]:
        if aid not in lines:
            if kinds[aid] == "broker":
                lines[aid] = engine.depot_days(aid, days)
            else:
                at = assets.line(int(aid.removeprefix("asset:"))) if kinds[aid] == "thing" else spending.timeline(aid)
                lines[aid] = [(at(d), 0.0) for d in days]
        return lines[aid]

    for g in goals:
        saved = db.q("SELECT day, amount FROM goal_saved WHERE goal=? ORDER BY day", g["id"]) if g["source"] in ("own", "pick") else []
        parts, points = [p for p in _parts(g, known) if p["account"] in kinds], []
        for n, day in enumerate(days):
            fixed = next((s["amount"] for s in reversed(saved) if s["day"] <= day), 0.0)
            points.append({"t": day, "value": round(fixed + sum(_claim(p, *line(p["account"])[n])[0] for p in parts), 2)})
        points[-1]["value"] = g["have"]
        start = next((n for n, p in enumerate(points) if p["value"]), len(points) - 1)
        g["series"] = points[start:]
        brokers = [p["account"] for p in parts if kinds[p["account"]] == "broker"]
        seen = [db.one("SELECT MIN(day) d FROM account_days WHERE account=?", aid)["d"] or days[-1] for aid in brokers]
        g["measured"] = max(seen) if seen and g["series"][0]["t"] < max(seen) else None
    return goals


def view(depot: float) -> dict:
    known = accounts()
    goals = listing(depot)
    return {"goals": with_history(goals, known), "accounts": known, "doubled": doubled(goals, known)}


def save(goal_id: int | None, name: str, target: float, source: str, saved: float, monthly: float, rate: float, due: str | None,
         steps: list[dict] = (), parts: list[dict] = (), auto: bool | None = None) -> int:
    more = json.dumps(sorted(steps, key=lambda s: s["amount"]), ensure_ascii=False), json.dumps(list(parts), ensure_ascii=False)
    with db.tx():
        if goal_id is None:
            db.q("INSERT INTO goals(name,target,source,saved,monthly,rate,due,created,steps,parts,auto) VALUES(?,?,?,?,?,?,?,?,?,?,?)", name, target, source, saved, monthly, rate, due, int(time.time()), *more, auto)
            goal_id = db.one("SELECT last_insert_rowid() i")["i"]
        else:
            db.q("UPDATE goals SET name=?,target=?,source=?,saved=?,monthly=?,rate=?,due=?,steps=?,parts=?,auto=? WHERE id=?", name, target, source, saved, monthly, rate, due, *more, auto, goal_id)
        db.q("INSERT INTO goal_saved VALUES(?,?,?) ON CONFLICT(goal,day) DO UPDATE SET amount=excluded.amount", goal_id, quotes.vienna_day(), saved)
    return goal_id


def _money(value) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool) and 0 < value < 1e8


def check_steps(steps) -> list[dict]:
    """Prüft eingelesene Stufen. ValueError, KeyError oder TypeError, wenn etwas nicht stimmt."""
    if not isinstance(steps, list) or len(steps) > MAX_STEPS or not all(isinstance(s["name"], str) and _money(s["amount"]) for s in steps):
        raise ValueError
    return steps


def check_parts(parts) -> list[dict]:
    if not isinstance(parts, list) or not all(isinstance(p["account"], str) and p["part"] in PARTS and (p["part"] != "amount" or _money(p["amount"])) for p in parts):
        raise ValueError
    return parts


def remove(goal_id: int) -> None:
    with db.tx():
        db.q("DELETE FROM goals WHERE id=?", goal_id)
        for table in ("goal_saved", "goal_photos"):
            db.q(f"DELETE FROM {table} WHERE goal=?", goal_id)


def exists(goal_id: int) -> bool:
    return db.one("SELECT 1 FROM goals WHERE id=?", goal_id) is not None


def photo(goal_id: int) -> str | None:
    row = db.one("SELECT image FROM goal_photos WHERE goal=?", goal_id)
    return "data:image/webp;base64," + row["image"] if row else None


def set_photo(goal_id: int, picture: dict, cut: bool) -> dict:
    at = int(time.time() * 1000)
    db.q("INSERT OR REPLACE INTO goal_photos(goal,image,width,height,color,cut,at) VALUES(?,?,?,?,?,?,?)",
         goal_id, picture["image"], picture["width"], picture["height"], picture["color"], cut, at)
    return {k: picture[k] for k in ("width", "height", "color")} | {"cut": cut, "at": at}


def remove_photo(goal_id: int) -> None:
    db.q("DELETE FROM goal_photos WHERE goal=?", goal_id)
