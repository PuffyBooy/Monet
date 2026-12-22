"""Code-Plugins. Nur der Betreiber installiert sie, als Ordner am Server. Jeder Nutzer schaltet sie für sich ein.

Ein Ordner enthält plugin.json, plugin.py und bei Bedarf page.js. Anleitung: extensions/README.md im Repo.
Der Code läuft mit allen Rechten der App. Darum gibt es keinen Weg, ihn über die Oberfläche zu laden.
"""
import importlib.util
import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType

from . import config, db, engine, goals, spending, texts

log = logging.getLogger("extensions")
ID = re.compile(r"[a-z0-9][a-z0-9-]{1,39}")
SHOW = ("money", "percent", "number", "months")


@dataclass
class Extension:
    id: str
    folder: Path
    name: dict = field(default_factory=dict)
    about: dict = field(default_factory=dict)
    version: str = ""
    module: ModuleType | None = None
    error: str | None = None

    @property
    def page(self) -> bool:
        return (self.folder / "page.js").is_file()

    def view(self) -> dict:
        return {"id": self.id, "name": self.name, "about": self.about, "version": self.version, "page": self.page, "error": self.error}


class App:
    """Was ein Code-Plugin von Monet bekommt. Alles gilt für den Nutzer, der gerade gewählt ist."""

    def __init__(self, extension: str):
        self._key = f"extension:{extension}"
        self.log = logging.getLogger(f"extension.{extension}")

    @property
    def language(self) -> str:
        return texts.language()

    def portfolio(self) -> dict:
        return engine.portfolio()

    def transactions(self, since: str = "0000-00-00") -> list[dict]:
        return [dict(r) for r in db.q("SELECT day, amount, name, category, account FROM tx WHERE day>=? ORDER BY day", since)]

    def goals(self) -> list[dict]:
        return goals.listing(engine.portfolio()["total"])

    def add_transactions(self, account: str, rows: list[dict]) -> int:
        """rows: id, day, amount, name und bei Bedarf note. Bekannte Nummern bleiben unverändert."""
        return spending.add(account, rows)

    def get(self, name: str, default=None):
        return db.get(self._key, {}).get(name, default)

    def put(self, name: str, value) -> None:
        db.put(self._key, db.get(self._key, {}) | {name: value})


_found: dict[str, Extension] = {}


def _both(value) -> dict:
    if isinstance(value, str):
        value = {"de": value, "en": value}
    if not isinstance(value, dict) or not all(isinstance(value.get(k), str) and value[k] for k in ("de", "en")):
        raise ValueError("Texte brauchen de und en")
    return {k: value[k][:200] for k in ("de", "en")}


def _load(folder: Path) -> Extension:
    x = Extension(folder.name, folder, {"de": folder.name, "en": folder.name}, {"de": "", "en": ""})
    try:
        about = json.loads((folder / "plugin.json").read_text("utf-8"))
        x.name, x.about, x.version = _both(about["name"]), _both(about["about"]), str(about.get("version", ""))[:20]
        spec = importlib.util.spec_from_file_location(f"monet_extension_{x.id.replace('-', '_')}", folder / "plugin.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        x.module = module
    # Fremder Code kann alles Mögliche werfen. Die App startet trotzdem.
    except Exception as e:
        log.exception("Code-Plugin %s lässt sich nicht laden", x.id)
        x.error = type(e).__name__
    return x


def init() -> None:
    """Einmal beim Start. Neue Ordner gelten nach einem Neustart."""
    _found.clear()
    if config.EXTENSIONS_DIR.is_dir():
        for folder in sorted(config.EXTENSIONS_DIR.iterdir()):
            if folder.is_dir() and ID.fullmatch(folder.name):
                _found[folder.name] = _load(folder)


def _on() -> list[Extension]:
    return [_found[i] for i in db.get("extensions", []) if i in _found and _found[i].module]


def listing(owner: bool) -> list[dict]:
    """Ein kaputtes Plugin sieht nur der Besitzer."""
    on = db.get("extensions", [])
    return [x.view() | {"on": x.id in on} for x in _found.values() if owner or x.module]


def switch(extension: str, on: bool) -> None:
    if on and (extension not in _found or not _found[extension].module):
        raise KeyError(extension)
    others = [i for i in db.get("extensions", []) if i != extension]
    db.put("extensions", others + [extension] if on else others)


def _call(x: Extension, hook: str, *args):
    """Ein Fehler im Plugin darf die App nicht aufhalten."""
    if not hasattr(x.module, hook):
        return None
    try:
        return getattr(x.module, hook)(App(x.id), *args)
    except Exception:
        log.exception("Code-Plugin %s: %s ist fehlgeschlagen", x.id, hook)
        return None


def update() -> None:
    for x in _on():
        _call(x, "update")


def tiles() -> list[dict]:
    out = []
    for x in _on():
        for t in _call(x, "tiles") or []:
            try:
                value = None if t["value"] is None else float(t["value"])
                if t["show"] not in SHOW:
                    raise ValueError(t["show"])
                out.append({"title": _both(t["title"]), "show": t["show"], "value": value})
            except (KeyError, TypeError, ValueError):
                log.warning("Code-Plugin %s: ungültige Kachel", x.id)
    return out


def find(extension: str) -> Extension | None:
    """Nur was der Nutzer eingeschaltet hat."""
    return next((x for x in _on() if x.id == extension), None)


def answer(extension: str, action: str, data: dict):
    """Anfrage von page.js. Fehler vom Typ ValueError sieht der Nutzer als Meldung."""
    x = find(extension)
    if not x or not hasattr(x.module, "answer"):
        raise KeyError(extension)
    return x.module.answer(App(x.id), action, data)
