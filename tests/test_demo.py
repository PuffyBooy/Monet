"""Vorschau auf der Website: Die aufgenommenen Antworten müssen zu dem passen, was die App heute liefert."""
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
sys.path.append(str(ROOT / "tools"))

import demo  # noqa: E402

AGAIN = "Bitte neu aufnehmen: python3 tools/demo.py"


def recorded(lang: str) -> dict:
    text = (demo.OUT / f"data-{lang}.js").read_text("utf-8")
    return json.loads(text[text.index("{"):text.rindex(";")])["answers"]


def shape(value, at: str = "") -> set[str]:
    """Alle Feldnamen samt Weg dorthin. Tage und ISINs als Namen zählen nicht."""
    if isinstance(value, dict):
        return {p for k, v in value.items() for p in {f"{at}.{k}"} | shape(v, f"{at}.{k}") if not re.search(r"\d{4}-\d\d|[A-Z]{2}[A-Z0-9]{9}\d", k)}
    return {p for v in value for p in shape(v, at + "[]")} if isinstance(value, list) else set()


def by_kind(answers: dict) -> dict[str, set[str]]:
    out = {}
    for path, body in answers.items():
        kind = re.sub(r"/(\d{4}-\d\d|\d+|[A-Z]{2}[A-Z0-9]{10})(?=$|\?)", "/*", path)
        out.setdefault(re.sub(r"date=.*|offset=.*", "", kind), set()).update(shape(body))
    return out


def test_recording_has_every_field_the_app_sends():
    now, then = by_kind(demo.record("en")), by_kind(recorded("en"))
    missing = {kind: sorted(fields - then.get(kind, set())) for kind, fields in now.items() if kind not in then or fields - then[kind]}
    assert not missing, f"{AGAIN}\n{missing}"


@pytest.mark.parametrize("lang", ["de", "en"])
def test_recording_covers_what_the_app_asks_at_start(lang):
    answers, source = recorded(lang), "".join(p.read_text("utf-8") for p in (ROOT / "app" / "static").glob("*.js"))
    at_start = set(re.findall(r'api\("(/[a-z/]+(?:\?period=month)?)"\)', source)) - {"/admin", "/users", "/service", "/bank/list", "/plugins/all", "/export"}
    assert at_start and at_start <= answers.keys(), f"{AGAIN}\n{at_start - answers.keys()}"


def test_page_for_the_preview_can_be_built():
    """compose.yml macht aus der index.html der App die Seite der Vorschau. Die Stellen dafür müssen es dort geben."""
    page = (ROOT / "app" / "static" / "index.html").read_text("utf-8")
    assert '"/app.js"></script>' in page and '"/app.js"></script>|"demo.js"></script>' in (ROOT / "deploy" / "compose.yml").read_text("utf-8")
    for file in [*(ROOT / "app" / "static").glob("*.js"), ROOT / "app" / "static" / "app.css"]:
        assert not re.search(r"""(?:url\(|src: [`"'])/(?!/)""", file.read_text("utf-8")), f"{file.name}: Adressen von Bildern und Schriften relativ angeben, sonst fehlen sie in der Vorschau"
