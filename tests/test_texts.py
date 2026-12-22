"""Jeder Text der Oberfläche und jede Meldung des Servers braucht eine englische Fassung."""
import ast
import re
from pathlib import Path

import pytest

from app import assets, db, engine, goals, review, spending, texts, xray

APP = Path(texts.__file__).parent
EN = texts.english()


def test_page_texts_are_translated():
    for file in (APP / "static").glob("*.js"):
        for found in re.findall(r'\bsay\(("(?:[^"\\]|\\.)*")', file.read_text("utf-8")):
            assert ast.literal_eval(found) in EN, f"{file.name}: {found}"


def _plain(node) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        parts, n = "", 0
        for v in node.values:
            parts += v.value if isinstance(v, ast.Constant) else f"{{{n}}}"
            n += not isinstance(v, ast.Constant)
        return parts
    return None


def test_server_messages_are_translated():
    shown = {"HTTPException", "ImportFailed", "BankError", "Unavailable", "Nothing", "Invalid", "Unreadable", "Refused"}
    for file in APP.glob("*.py"):
        for node in ast.walk(ast.parse(file.read_text("utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") in shown:
                for text in filter(None, map(_plain, node.args)):
                    assert text == "reauth" or text in EN, f"{file.name}: {text}"


def test_names_are_translated():
    same = {"ETF", "Cash", "USA", "Japan", "China", "Taiwan", "Israel"}
    names = {*spending.CATEGORIES.values(), *goals.SOURCES.values(), *assets.CATEGORIES.values(), *engine.KIND_NAMES.values(),
             *xray.SECTORS.values(), *xray.COUNTRIES.values(), *(r[1] for r in spending.RHYTHM)}
    assert names - same <= EN.keys()


def test_placeholders_match():
    for german, english in EN.items():
        assert set(re.findall(r"\{\d\}", german)) == set(re.findall(r"\{\d\}", english)), german


@pytest.mark.parametrize("lang,word", [("de", "Lebensmittel"), ("en", "Groceries")])
def test_claude_gets_names_in_the_chosen_language(lang, word):
    db.put("language", lang)
    assert texts.local("Lebensmittel") == word and set(review.LANGUAGE) == set(texts.LANGUAGES)


def test_all_scripts_are_preloaded():
    """Sonst entdeckt der Browser die Dateien erst nacheinander, und der Start dauert länger."""
    static, seen, todo = APP / "static", set(), ["app.js"]
    while todo:
        name = todo.pop()
        if name not in seen:
            seen.add(name)
            todo += re.findall(r'from "\./([\w-]+\.js)"', (static / name).read_text("utf-8"))
    assert set(re.findall(r'modulepreload" href="/([\w-]+\.js)"', (static / "index.html").read_text("utf-8"))) == seen - {"app.js"}
