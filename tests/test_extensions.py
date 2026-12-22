"""Code-Plugins: nur vom Betreiber am Server, jeder Nutzer schaltet sie selbst ein."""
import json
from pathlib import Path

import pytest

from app import config, db, extensions
from test_users import Device, passkeys, two  # noqa: F401


def install(folder: Path, code: str, page: str | None = None) -> None:
    folder.mkdir(parents=True)
    (folder / "plugin.json").write_text(json.dumps({"name": "Probe", "about": {"de": "Ein Test", "en": "A test"}, "version": "1"}))
    (folder / "plugin.py").write_text(code)
    if page:
        (folder / "page.js").write_text(page)


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "EXTENSIONS_DIR", tmp_path / "extensions")
    yield tmp_path / "extensions"
    extensions._found.clear()


def test_everyone_switches_for_themselves(two, folder):
    anna, ben = two
    install(folder / "probe", """
def tiles(app):
    return [{"title": "Zahl", "show": "number", "value": app.get("n", 0)}, {"title": "kaputt"}]
def update(app):
    app.put("n", app.get("n", 0) + 1)
def answer(app, action, data):
    if action == "fail":
        raise ValueError("Das geht nicht.")
    return {"action": action, "data": data, "n": app.get("n", 0)}
""", "export default () => {}")
    install(folder / "kaputt", "import gibt_es_nicht")
    install(folder / "Nicht Erlaubt", "")
    extensions.init()
    assert {x["id"]: x["error"] for x in anna("GET", "/plugins")["code"]} == {"probe": None, "kaputt": "ModuleNotFoundError"}
    assert [(x["id"], x["on"]) for x in ben("GET", "/plugins")["code"]] == [("probe", False)]
    ben("GET", "/extensions/probe/page.js", status=404)
    ben("POST", "/extensions/probe/list", {}, 404)
    ben("PUT", "/extensions/probe", {"on": True})
    ben("PUT", "/extensions/kaputt", {"on": True}, 404)
    with db.as_user(2):
        extensions.update()
    with db.as_user(1):
        extensions.update()
        assert db.get("extension:probe") is None
    assert ben("GET", "/plugins/extras")["tiles"] == [{"title": {"de": "Zahl", "en": "Zahl"}, "show": "number", "value": 1}]
    assert anna("GET", "/plugins/extras")["tiles"] == []
    assert ben("POST", "/extensions/probe/list", {"a": 1}) == {"action": "list", "data": {"a": 1}, "n": 1}
    assert ben("POST", "/extensions/probe/fail", {}, 400)["detail"] == "Das geht nicht."
    assert ben.http.get("/api/extensions/probe/page.js").headers["content-type"].startswith("text/javascript")
    ben("PUT", "/extensions/probe", {"on": False})
    ben("POST", "/extensions/probe/list", {}, 404)


def test_the_example_works(monkeypatch):
    monkeypatch.setattr(config, "EXTENSIONS_DIR", Path(__file__).parents[1] / "extensions")
    extensions.init()
    db.enter(db.OWNER)
    [x] = extensions.listing(True)
    assert x["error"] is None and x["page"]
    extensions.switch(x["id"], True)
    monkeypatch.setattr(extensions.engine, "portfolio", lambda: {"net": 12_500.0, "total": 0})
    extensions.update()
    assert extensions.tiles()[0]["value"] == 7500
    answer = extensions.answer(x["id"], "list", {})
    assert answer["next"] == 20_000 and list(answer["reached"]) == ["1000", "2000", "5000", "10000"]
    extensions._found.clear()
