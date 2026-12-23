"""Sachwerte: Wertverlauf aus Kaufpreis, eigenen Angaben und Schätzungen."""
import json
import time
from bisect import bisect_right
from datetime import date

from . import cutout, db, quotes

CATEGORIES = {"vehicle": "Fahrzeug", "watch": "Uhr und Schmuck", "tech": "Technik", "property": "Immobilie",
              "collectible": "Sammlerstück", "other": "Sonstiges"}

MAX_DETAILS = 2000


def _series(asset_id: int) -> list[tuple[str, float]]:
    return [(r["day"], r["value"]) for r in db.q("SELECT day, value FROM asset_values WHERE asset=? ORDER BY day", asset_id)]


def _at(series: list[tuple[str, float]], day: str) -> float:
    """Zwischen zwei Werten gleichmäßig, nach dem letzten unverändert, vor dem Kauf null."""
    k = bisect_right([d for d, _ in series], day)
    if k == 0:
        return 0.0
    d0, v0 = series[k - 1]
    if k == len(series):
        return v0
    d1, v1 = series[k]
    a, b, x = (date.fromisoformat(d).toordinal() for d in (d0, d1, day))
    return v0 + (v1 - v0) * (x - a) / (b - a)


def line(asset_id: int):
    """Liefert eine Funktion Tag -> Wert für einen Sachwert."""
    series = _series(asset_id)
    return lambda day: _at(series, day)


def yearly(asset: dict) -> dict:
    """Welcher Anteil des Werts in einem Jahr noch da ist, dazu die Spanne von heute.

    Aus der Schätzung, sonst aus dem bisherigen Verlust seit dem Kauf. Ohne beides bleibt der Wert, wie er ist.
    """
    e = asset["estimate"]
    if e and e["value"] > 0:
        return {"keeps": round(e["in_12_months"] / e["value"], 4), "low": round(e["low"] / e["value"], 4), "high": round(e["high"] / e["value"], 4)}
    years = (date.fromisoformat(asset["valued"]) - date.fromisoformat(asset["bought"])).days / 365
    if years >= .5 and asset["price"] > 0 and asset["value"] > 0:
        return {"keeps": round(min(1.1, max(.5, (asset["value"] / asset["price"]) ** (1 / years))), 4), "low": None, "high": None}
    return {"keeps": None, "low": None, "high": None}


def timeline():
    """Liefert eine Funktion Tag -> (Wert, eingesetzt) über alle Sachwerte."""
    rows = [(a["bought"], a["price"], _series(a["id"])) for a in db.q("SELECT * FROM assets")]
    return lambda day: (sum(_at(s, day) for _, _, s in rows), sum(p for b, p, _ in rows if b <= day))


def listing() -> list[dict]:
    today, out, able = quotes.vienna_day(), [], cutout.ready()
    photos = {p["asset"]: {k: p[k] for k in ("width", "height", "color", "at")} for p in db.q("SELECT asset, width, height, color, at FROM asset_photos")}
    for a in db.q("SELECT * FROM assets ORDER BY name"):
        series = _series(a["id"])
        value = _at(series, today)
        last = db.one("SELECT day, source FROM asset_values WHERE asset=? ORDER BY day DESC LIMIT 1", a["id"])
        out.append({"id": a["id"], "name": a["name"], "category": a["category"], "details": a["details"],
                    "bought": a["bought"], "price": a["price"], "value": value, "gain": value - a["price"],
                    "gain_pct": (value / a["price"] - 1) * 100 if a["price"] else None,
                    "source": last["source"], "valued": last["day"], "photo": photos.get(a["id"]), "can_cut": able,
                    "estimate": json.loads(a["estimate"]) if a["estimate"] else None,
                    "series": [{"t": d, "value": v} for d, v in series if d < today] + [{"t": today, "value": value}]})
    return sorted(out, key=lambda a: -a["value"])


def detail(asset_id: int) -> dict | None:
    return next((a for a in listing() if a["id"] == asset_id), None)


def save(asset_id: int | None, name: str, category: str, details: str, bought: str, price: float) -> int:
    with db.tx():
        if asset_id is None:
            db.q("INSERT INTO assets(name,category,details,bought,price,created) VALUES(?,?,?,?,?,?)",
                 name, category, details, bought, price, int(time.time()))
            asset_id = db.one("SELECT last_insert_rowid() i")["i"]
        else:
            db.q("UPDATE assets SET name=?, category=?, details=?, bought=?, price=? WHERE id=?",
                 name, category, details, bought, price, asset_id)
            # Werte vor einem neu gesetzten Kaufdatum ergeben keinen Sinn mehr.
            db.q("DELETE FROM asset_values WHERE asset=? AND (source='buy' OR day<?)", asset_id, bought)
        db.q("INSERT INTO asset_values VALUES(?,?,?,'buy') ON CONFLICT(asset,day) DO NOTHING", asset_id, bought, price)
    return asset_id


def add_note(asset_id: int, note: str) -> None:
    """Etwas zu den Angaben nachtragen, mit Datum, damit das Neuere vorgeht."""
    old = db.one("SELECT details FROM assets WHERE id=?", asset_id)["details"]
    db.q("UPDATE assets SET details=? WHERE id=?", f"{old}\n{quotes.vienna_day()}: {note}".strip(), asset_id)


def set_value(asset_id: int, value: float, source: str) -> None:
    db.q("INSERT INTO asset_values VALUES(?,?,?,?) ON CONFLICT(asset,day) DO UPDATE SET value=excluded.value, source=excluded.source",
         asset_id, quotes.vienna_day(), value, source)


def remove(asset_id: int) -> None:
    with db.tx():
        db.q("DELETE FROM asset_values WHERE asset=?", asset_id)
        db.q("DELETE FROM asset_photos WHERE asset=?", asset_id)
        db.q("DELETE FROM assets WHERE id=?", asset_id)
        # Die Nummer kann wieder vergeben werden, darum darf kein Sparziel mehr auf sie zeigen.
        for g in db.q("SELECT id, parts FROM goals"):
            parts = json.loads(g["parts"])
            left = [p for p in parts if p["account"] != f"asset:{asset_id}"]
            if left != parts:
                db.q("UPDATE goals SET parts=? WHERE id=?", json.dumps(left, ensure_ascii=False), g["id"])


def photo(asset_id: int) -> str | None:
    """Das freigestellte Bild als Daten-Adresse."""
    row = db.one("SELECT image FROM asset_photos WHERE asset=?", asset_id)
    return "data:image/webp;base64," + row["image"] if row else None


def set_photo(asset_id: int, cut: dict) -> dict:
    """Gespeichert wird nur der freigestellte Gegenstand, nie das ganze Foto."""
    with db.tx():
        # Der Gegenstand kann gelöscht worden sein, während das Foto in Arbeit war.
        if db.one("SELECT 1 FROM assets WHERE id=?", asset_id):
            db.q("INSERT OR REPLACE INTO asset_photos(asset,image,width,height,color,at) VALUES(?,?,?,?,?,?)",
                 asset_id, cut["image"], cut["width"], cut["height"], cut["color"], int(time.time() * 1000))
    return detail(asset_id)["photo"]


def remove_photo(asset_id: int) -> None:
    db.q("DELETE FROM asset_photos WHERE asset=?", asset_id)
