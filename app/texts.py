"""Sprache für Texte von Claude. Alle festen Texte übersetzt die Oberfläche mit derselben Liste."""
import json
from pathlib import Path

from . import db

LANGUAGES = ("de", "en")


def language() -> str:
    return db.get("language", "de")


def english() -> dict[str, str]:
    source = (Path(__file__).parent / "static" / "en.js").read_text("utf-8")
    return json.loads(source[source.index("{\n"):source.rindex("}") + 1])


def local(text: str) -> str:
    return english().get(text, text) if language() == "en" else text
