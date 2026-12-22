"""Plugins: das Verzeichnis im Repo, Prüfung der Dateien und ihre Wirkung."""
import copy
import json
from pathlib import Path

import pytest

from app import db, engine, importer, plugins, spending
from test_spending import tx

FOLDER = Path(__file__).parent.parent / "plugins"
FILES = sorted(FOLDER.glob("*.json"))
BASE = {"format": 1, "id": "test", "version": "1.0", "author": "A", "name": "Test", "about": "Nur ein Test"}


def load(name):
    return json.loads((FOLDER / f"{name}.json").read_text("utf-8"))


def rules(*names, category="fun"):
    return BASE | {"rules": [{"category": category, "names": list(names)}]}


@pytest.mark.parametrize("file", FILES, ids=lambda f: f.stem)
def test_directory(file):
    plugin = plugins.read(file.read_text("utf-8"))
    assert plugin["id"] == file.stem


def changed(path, value):
    data = copy.deepcopy(load("water-lilies"))
    *way, last = path
    at = data
    for step in way:
        at = at[step]
    at[last] = value
    return data


@pytest.mark.parametrize("data", [
    BASE, [], None, {**rules("Kino"), "script": "alert(1)"}, rules("Kino", category="income"), rules("ab"), rules("Kino") | {"id": "../x"}, rules("Kino") | {"format": 2},
    changed(["theme", "dark", "accent"], "url(//x.at)"), changed(["theme", "dark", "accent"], "#111111"), changed(["theme", "light", "background"], "#000000"),
    BASE | {"tiles": [{"title": "X", "value": "db.secret"}]}, BASE | {"tiles": [{"title": "X", "value": "cash", "divide": 0}]},
])
def test_wrong_files_are_refused(data):
    with pytest.raises(plugins.Invalid):
        plugins.install(data)
    assert plugins.installed() == []


@pytest.mark.parametrize("text", ["", "kein json", "[" * 50_000, " " * 70_000])
def test_wrong_texts_are_refused(text):
    with pytest.raises(plugins.Invalid):
        plugins.read(text)


def test_theme_is_used_and_can_be_switched():
    plugins.install(load("sunrise"))
    plugins.install(load("haystacks"))
    assert plugins.theme() == load("haystacks")["theme"]
    plugins.use_theme("sunrise")
    assert plugins.theme() == load("sunrise")["theme"]
    plugins.remove("sunrise")
    assert plugins.theme() is None and [p["id"] for p in plugins.installed()] == ["haystacks"]
    plugins.use_theme("gibt-es-nicht")
    assert plugins.theme() is None


def test_rules_sort_old_and_new_transactions_but_not_own_choices():
    spending.add("tr", [tx(1, 5, -9, "Kletterhalle Nord"), tx(2, 4, -9, "Kletterhalle Sued"), tx(3, 3, 9, "Kletterhalle Nord"), tx(4, 2, -5, "Nordkletterhallen")])
    spending.set_category("tr:2", "health", True)
    plugins.install(rules("Kletterhalle"))
    spending.add("tr", [tx(5, 1, -9, "KLETTERHALLE WEST 12")])
    found = {r["id"]: r["category"] for r in db.q("SELECT id, category FROM tx")}
    assert (found["tr:1"], found["tr:2"], found["tr:4"], found["tr:5"]) == ("fun", "health", "other", "fun") and found["tr:3"] != "fun"


SCALABLE = """date;time;status;reference;description;assetType;type;isin;shares;price;amount;fee;tax;currency
2026-03-02;10:00:00;Executed;"C";Beispiel AG;Security;Sell;DE0007164600;1;210,00;210,00;0,99;0,00;EUR
2026-02-02;10:00:00;Cancelled;"D";Beispiel AG;Security;Buy;DE0007164600;9;1,00;-9,00;0,00;0,00;EUR
2026-01-15;10:00:00;Executed;"B";iShares Core MSCI World;Security;Savings plan;IE00B4L5Y983;0,5;100,00;-50,00;0,00;0,00;EUR
2026-01-10;10:00:00;Executed;"X";Einzahlung;Cash;Deposit;;;;1.000,00;0,00;0,00;EUR
2026-01-02;10:00:00;Executed;"A";Beispiel AG;Security;Buy;DE0007164600;3;1.200,50;-3.601,50;0,99;0,00;EUR
"""


def test_template_reads_an_export():
    with pytest.raises(importer.ImportFailed, match="Plugin"):
        importer.run(SCALABLE.encode())
    plugins.install(load("scalable-capital"))
    for _ in range(2):
        assert importer.run(SCALABLE.encode()) == "Scalable Capital: 3 Käufe und Verkäufe übernommen, 2 andere Zeilen ausgelassen."
    held = {p["isin"]: p for p in db.q("SELECT p.isin, p.qty, p.cost, i.kind FROM positions p JOIN instruments i USING (isin)")}
    assert held["DE0007164600"]["qty"] == 2 and held["DE0007164600"]["cost"] == pytest.approx(1200.5)
    assert held["IE00B4L5Y983"]["kind"] == "etf"
    with pytest.raises(importer.ImportFailed, match="Zeile 2"):
        importer.run(SCALABLE.replace("210,00;210", "??;210").encode())
    assert len(db.q("SELECT * FROM positions")) == 2


def test_tiles_calculate(monkeypatch):
    for name in ("rainy-day", "savings-rate", "passive-income"):
        plugins.install(load(name))
    assert all(t["value"] is None or isinstance(t["value"], (int, float)) for t in plugins.tiles())
    values = {"bank_and_cash": 6000, "average_spending": 1500, "income_last_month": 2000, "spent_last_month": 1500, "dividends_year": 120}
    for k, v in values.items():
        monkeypatch.setitem(plugins.NUMBERS, k, lambda p, v=v: v)
    found = {t["title"]["en"]: t["value"] for t in plugins.tiles()}
    assert (found["Rainy day fund lasts"], found["Savings rate last month"], found["Dividends per month"]) == (4, 25, 10)


@pytest.mark.parametrize("name", plugins.NUMBERS)
def test_every_number_exists(name):
    value = plugins.NUMBERS[name](engine.portfolio())
    assert value is None or isinstance(value, (int, float))


def test_directory_loads_only_what_changed(monkeypatch):
    asked, files = [], {"a.json": "1", "neu.json": "2", "README.md": "3", "../x.json": "4"}

    def fetch(url):
        asked.append(url.rsplit("/", 1)[1])
        if url.startswith("https://api.github.com/"):
            return json.dumps([{"name": n, "sha": s} for n, s in files.items()])
        return json.dumps(rules("Kino") if url.endswith("/a.json") else {"format": 2})
    monkeypatch.setattr(plugins, "_fetch", fetch)
    monkeypatch.setattr(plugins, "_listed", {"ts": 0, "files": {}})
    assert [p["id"] for p in plugins.listing()] == ["test"] and sorted(asked) == ["a.json", "neu.json", "plugins"]
    plugins.listing()
    assert len(asked) == 3
    plugins._listed["ts"] = 0
    files["a.json"] = "5"
    plugins.listing()
    assert asked[3:] == ["plugins", "a.json"]


@pytest.mark.parametrize("url", ["http://localhost/x.json", "https://github.com.example.com/a/b/blob/main/x.json", "file:///etc/passwd", "https://github.com/a/b", "https://x@169.254.169.254/x", "//", "https://[x"])
def test_links_only_to_github(url, monkeypatch):
    monkeypatch.setattr(plugins, "_fetch", lambda u: pytest.fail(u))
    with pytest.raises(plugins.Invalid):
        plugins.from_link(url)


def test_link_to_a_github_page(monkeypatch):
    asked = []
    monkeypatch.setattr(plugins, "_fetch", lambda u: asked.append(u) or json.dumps(rules("Kino")))
    assert plugins.from_link("https://github.com/a/b/blob/main/p/x.json?plain=1")["id"] == "test"
    assert asked == ["https://raw.githubusercontent.com/a/b/main/p/x.json"]
