"""Plugins: kleine JSON-Dateien, die Monet erweitern. Sie enthalten nur Angaben und nie Code, darum kann keines Daten lesen oder verschicken.

Ein Plugin kann Farben, Vorlagen für CSV-Dateien, Händler mit ihrer Kategorie und Kacheln für die Übersicht mitbringen.
Das Verzeichnis ist der Ordner plugins/ im GitHub-Repo. Was dort liegt, wurde vorher geprüft. Der Aufbau steht in plugins/README.md.
"""
import json
import logging
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Annotated, Literal
from urllib.parse import urlsplit

from curl_cffi import requests
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from . import config, dates, db, engine, spending

log = logging.getLogger("plugins")
MAX_BYTES, MAX_INSTALLED, LIST_SECONDS = 60_000, 30, 3600
Color = Annotated[str, Field(pattern=r"^#[0-9a-f]{6}$")]
Column = Annotated[str, Field(min_length=1, max_length=60)]


class Invalid(ValueError):
    pass


class Part(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def _both(value):
    return {"de": value, "en": value} if isinstance(value, str) else value


class Words(Part):
    """Ein Text in beiden Sprachen. Ein einzelner Text gilt für beide."""
    de: str = Field(min_length=1, max_length=300)
    en: str = Field(min_length=1, max_length=300)


# --- Farben ------------------------------------------------------------------------

def _light(color: str) -> float:
    parts = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in parts)
    return .2126 * r + .7152 * g + .0722 * b


def contrast(a: str, b: str) -> float:
    high, low = sorted((_light(a), _light(b)), reverse=True)
    return (high + .05) / (low + .05)


class Shades(Part):
    accent: Color
    background: Color


class Theme(Part):
    dark: Shades
    light: Shades
    water: list[Annotated[int, Field(ge=0, lt=360)]] = Field(min_length=1, max_length=8)

    @model_validator(mode="after")
    def readable(self):
        for shades, ink in ((self.dark, "#b0b0b8"), (self.light, "#4a5a62")):
            if contrast(shades.accent, shades.background) < 4.5 or contrast(ink, shades.background) < 5:
                raise ValueError("colours are too hard to read on their background")
        return self


# --- CSV-Vorlagen --------------------------------------------------------------------

class Columns(Part):
    day: Column
    isin: Column
    shares: Column
    price: Column
    name: Column | None = None
    type: Column | None = None


class Template(Part):
    """Beschreibt den Export eines Depots: Spalten, Zahlen und Datum."""
    account: str = Field(min_length=1, max_length=40)
    header: list[Column] = Field(min_length=3, max_length=40)
    delimiter: Literal[";", ",", "\t"]
    decimal: Literal[",", "."]
    date: Literal["YYYY-MM-DD", "DD.MM.YYYY", "DD/MM/YYYY", "MM/DD/YYYY"]
    columns: Columns
    buy: list[Column] = Field([], max_length=20)
    sell: list[Column] = Field([], max_length=20)
    only: dict[Column, list[Annotated[str, Field(max_length=60)]]] = Field({}, max_length=5)
    kind: Literal["stock", "etf", "crypto", "bond"] = "stock"

    @model_validator(mode="after")
    def complete(self):
        used = {c for c in self.columns.model_dump().values() if c} | self.only.keys()
        if used - set(self.header):
            raise ValueError("every column has to be listed in header")
        if bool(self.columns.type) != bool(self.buy and self.sell):
            raise ValueError("a type column needs buy and sell, and the other way round")
        return self


# --- Händler -----------------------------------------------------------------------

class Rule(Part):
    category: Literal[*spending.SPENDING]
    names: list[Annotated[str, Field(min_length=3, max_length=60)]] = Field(min_length=1, max_length=300)


# --- Kacheln -----------------------------------------------------------------------

def _month(kind: str):
    """Der letzte volle Monat, weil ein laufender noch nichts aussagt."""
    return lambda p: spending.summary("month", 1)["current"][kind]


NUMBERS = {
    "net_worth": lambda p: p["net"], "investments": lambda p: p["total"], "securities": lambda p: p["securities"], "cash": lambda p: p["cash"],
    "purchase_cost": lambda p: p["cost"], "gain": lambda p: p["gain"], "today": lambda p: p["day"], "bank_and_cash": lambda p: p["wallet_total"],
    "belongings": lambda p: p["assets_total"], "positions": lambda p: len(p["positions"]), "largest_position": lambda p: max((x["value"] for x in p["positions"]), default=0),
    "dividends_year": lambda p: dates.calendar()["dividends"], "spent_last_month": _month("out"), "income_last_month": _month("in"),
    "average_spending": lambda p: spending.summary("month")["average"], "fixed_costs": lambda p: spending.summary("month")["fixed"],
    "monthly_investment": lambda p: engine.saving_rate(),
}
Number = Literal[*NUMBERS]
Factor = Annotated[float, Field(gt=0, lt=1e9)]


class Tile(Part):
    """Eine Zahl, höchstens in dieser Reihenfolge verrechnet: minus, times, divide."""
    title: Words
    value: Number
    minus: Number | None = None
    times: Factor | None = None
    divide: Number | Factor | None = None
    show: Literal["money", "percent", "number", "months"] = "money"

    _title = field_validator("title", mode="before")(_both)


class Plugin(Part):
    format: Literal[1]
    id: str = Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=40)
    version: str = Field(pattern=r"^\d{1,4}(\.\d{1,4}){0,2}$")
    author: str = Field(min_length=1, max_length=60)
    name: Words
    about: Words
    theme: Theme | None = None
    imports: list[Template] = Field([], max_length=10)
    rules: list[Rule] = Field([], max_length=20)
    tiles: list[Tile] = Field([], max_length=4)

    _texts = field_validator("name", "about", mode="before")(_both)

    @model_validator(mode="after")
    def useful(self):
        if not (self.theme or self.imports or self.rules or self.tiles):
            raise ValueError("needs at least one of theme, imports, rules or tiles")
        return self


def check(data) -> dict:
    try:
        return Plugin.model_validate(data).model_dump(exclude_none=True)
    except ValidationError as e:
        x = e.errors()[0]
        raise Invalid(f"Dieses Plugin ist nicht gültig: {' '.join([*map(str, x['loc']), x['msg']])}") from None


def read(text: str) -> dict:
    try:
        if len(text) > MAX_BYTES:
            raise ValueError
        return check(json.loads(text))
    except Invalid:
        raise
    except (ValueError, RecursionError):
        raise Invalid("Das ist keine Plugin-Datei.") from None


# --- Eigene Auswahl ------------------------------------------------------------------

def installed() -> list[dict]:
    return db.get("plugins", [])


def install(data) -> dict:
    """Fügt ein Plugin hinzu oder ersetzt es durch eine andere Version. Neue Farben gelten sofort."""
    plugin = check(data)
    others = [p for p in installed() if p["id"] != plugin["id"]]
    if len(others) >= MAX_INSTALLED:
        raise Invalid("Mehr Plugins gehen nicht. Entferne zuerst eines.")
    with db.tx():
        db.put("plugins", [*others, plugin])
        if "theme" in plugin:
            db.put("theme", plugin["id"])
        if plugin["rules"]:
            _sort_again(plugin)
    return plugin


def remove(plugin_id: str) -> None:
    db.put("plugins", [p for p in installed() if p["id"] != plugin_id])
    if db.get("theme") == plugin_id:
        db.delete("theme")


def use_theme(plugin_id: str | None) -> None:
    db.put("theme", plugin_id) if any(p["id"] == plugin_id and "theme" in p for p in installed()) else db.delete("theme")


def theme() -> dict | None:
    chosen = db.get("theme")
    return next((p["theme"] for p in installed() if p["id"] == chosen and "theme" in p), None) if chosen else None


def _sort_again(plugin: dict) -> None:
    """Auch bisherige Umsätze, außer sie sind von Hand oder von der KI zugeordnet oder eine Umbuchung."""
    for row in db.q("SELECT key, MAX(name) name FROM tx WHERE source IN ('none','auto') AND amount<0 AND category<>'transfer' AND key NOT IN (SELECT key FROM rules) GROUP BY key"):
        text = f" {row['key']} {spending.plain(row['name'])} "
        found = next((r["category"] for r in plugin["rules"] if any(spending.mentions(text, spending.plain(n), whole=True) for n in r["names"])), None)
        if found:
            db.q("UPDATE tx SET category=?, source='auto' WHERE key=? AND source IN ('none','auto') AND amount<0 AND category<>'transfer'", found, row["key"])


def tiles() -> list[dict]:
    wanted, out, known = [t for p in installed() for t in p["tiles"]], [], {}
    if not wanted:
        return []
    portfolio = engine.portfolio()

    def number(x):
        if not isinstance(x, str):
            return x
        if x not in known:
            known[x] = NUMBERS[x](portfolio)
        return known[x]

    for t in wanted:
        parts = [number(t["value"]), number(t["minus"]) if "minus" in t else 0, t.get("times", 1), number(t["divide"]) if "divide" in t else 1]
        # Ohne Umsätze oder Dividenden gibt es keine Zahl, dann zeigt die Kachel einen Strich.
        value = None if None in parts or parts[3] <= 0 else (parts[0] - parts[1]) * parts[2] / parts[3]
        out.append({"title": t["title"], "show": t["show"], "value": value})
    return out


# --- Verzeichnis auf GitHub ----------------------------------------------------------

_lock = threading.Lock()
_listed: dict = {"ts": 0, "files": {}}


def _fetch(url: str) -> str:
    r = requests.get(url, timeout=10, allow_redirects=False, stream=True)
    try:
        if r.status_code != 200:
            raise OSError(f"Status {r.status_code}")
        body = b""
        for part in r.iter_content():
            body += part
            if len(body) > 1_000_000:
                raise OSError("zu groß")
        return body.decode("utf-8")
    finally:
        r.close()


def listing() -> list[dict]:
    """Alle geprüften Plugins. Geladen wird höchstens einmal pro Stunde und nur, was sich geändert hat."""
    with _lock:
        if _listed["ts"] < time.time() - LIST_SECONDS:
            try:
                found = {f["sha"]: f["name"] for f in json.loads(_fetch(f"https://api.github.com/repos/{config.PLUGINS_REPO}/contents/plugins"))
                         if re.fullmatch(r"[a-z0-9-]+\.json", f["name"])}
                fresh = [s for s in found if s not in _listed["files"]]
                with ThreadPoolExecutor(8) as pool:
                    loaded = dict(zip(fresh, pool.map(lambda s: _listed_file(found[s]), fresh)))
                _listed.update(ts=time.time(), files={s: _listed["files"].get(s) or loaded.get(s) for s in found})
            except (OSError, ValueError, KeyError, TypeError, requests.RequestsError) as e:
                log.warning("Plugin-Verzeichnis nicht erreichbar: %s", type(e).__name__)
                raise Invalid("Das Verzeichnis ist gerade nicht erreichbar.") from None
        return sorted((p for p in _listed["files"].values() if p), key=lambda p: p["name"]["de"].lower())


def _listed_file(name: str) -> dict | None:
    """Eine Datei, die diese Version von Monet noch nicht versteht, fehlt einfach in der Liste."""
    text = _fetch(f"https://raw.githubusercontent.com/{config.PLUGINS_REPO}/HEAD/plugins/{name}")
    try:
        return read(text)
    except Invalid:
        return None


def from_link(url: str) -> dict:
    """Nur Adressen auf GitHub, damit niemand den Server andere Rechner im eigenen Netz abfragen lässt."""
    try:
        u = urlsplit(url.strip())
    except ValueError:
        raise Invalid("Unter diesem Link ist keine Datei erreichbar.") from None
    path = u.path
    if u.hostname == "github.com" and (m := re.fullmatch(r"/([\w.-]+)/([\w.-]+)/(?:blob|raw)/(.+)", path)):
        host, path = "raw.githubusercontent.com", f"/{m[1]}/{m[2]}/{m[3]}"
    elif u.hostname in ("raw.githubusercontent.com", "gist.githubusercontent.com"):
        host = u.hostname
    else:
        raise Invalid("Es gehen nur Links zu einer Datei auf GitHub. Alles andere lädst du als Datei.")
    try:
        text = _fetch(f"https://{host}{path}")
    except (OSError, ValueError, requests.RequestsError):
        raise Invalid("Unter diesem Link ist keine Datei erreichbar.") from None
    return read(text)
