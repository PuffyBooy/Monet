"""Nimmt die Antworten der App für die Vorschau auf der Website auf. Alle Zahlen sind frei erfunden (example.py).

python3 tools/demo.py        schreibt site/demo/data-de.js und data-en.js

Die Vorschau zeigt die echte Oberfläche aus app/static, nur kommen die Antworten aus diesen Dateien statt vom Server.
Neu aufnehmen, wenn sich ändert, was die App vom Server bekommt. tests/test_demo.py sagt Bescheid.
"""
import json
import logging
import math
import os
import random
import re
import subprocess
import sys
import tempfile
import time
from contextlib import ExitStack
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).parent.parent
OUT = ROOT / "site" / "demo"
if __name__ == "__main__":
    os.environ.update(DATA_DIR=tempfile.mkdtemp(), DOMAIN="localhost", SETUP_CODE="demo")
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

import example  # noqa: E402
import pyotp  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import analysis, auth, config, db, engine, main, quotes, review, valuation, xray  # noqa: E402

# Die Zeiträume, die die Oberfläche anbietet
SPANS = json.loads(re.search(r"RANGES = (\[.*?\])", (ROOT / "app" / "static" / "app.js").read_text("utf-8"))[1])
# Kürzel: Kurs heute, Änderung heute in Prozent, Ausschüttungen als (Monat, Tag, Betrag)
PRICES = {
    "EUNL.DE": (131.13, .8, ()), "SAP.DE": (212.4, 1.1, ((5, 7, 2.5),)), "SIE.DE": (228.6, -.7, ((2, 13, 5.35),)),
    "MSF.DE": (421.3, .9, ((2, 19, .78), (5, 21, .78), (8, 20, .78), (11, 19, .83))),
    "CCC3.DE": (61.2, -.3, ((3, 13, .45), (6, 12, .45), (9, 15, .45), (12, 1, .45))), "BTC-EUR": (78400., 1.6, ()),
    "^GDAXI": (24350., .35, ()), "^GSPC": (6890., .2, ()),
}
SYMBOLS = {"DE0007164600": "SAP.DE", "DE0007236101": "SIE.DE", "US5949181045": "MSF.DE", "US1912161007": "CCC3.DE"}
FRIENDS = {"Mia": ("DE0007164600", "XF000BTC0017"), "Jonas": ("US5949181045", "US1912161007")}
TEXT = {
    "de": {"bike": "Fahrrad", "details": "Rennrad, 2023, guter Zustand", "reason": "Vergleichbare Räder werden gebraucht für 1.700 bis 2.050 € angeboten.",
           "headline": "Ein ruhiger Monat mit Plus im Depot.", "spending": "Am meisten ging für Wohnen auf. Essen und Einkäufe blieben im gewohnten Rahmen.",
           "depot": "Der Sparplan lief wie immer. Der MSCI World ist dein größter Posten.", "notable": ["Die Fixkosten sind gleich geblieben."],
           "question": "Was wäre, wenn die Börse um 30 % fällt?", "answer": "Dein Depot wäre dann {after} € wert, also {loss} € weniger.", "title": "Vorher und nachher",
           "why": "Gerechnet ist mit einem gleichen Rückgang für alle Titel. Dein Cash fällt dabei nicht mit.", "rows": ("Heute", "Nach dem Rückgang"), "assumed": "Rückgang in Prozent"},
    "en": {"bike": "Bicycle", "details": "Road bike, 2023, good condition", "reason": "Comparable used bikes are offered for €1,700 to €2,050.",
           "headline": "A quiet month with a gain in the portfolio.", "spending": "Most of it went on housing. Food and shopping stayed within the usual range.",
           "depot": "The savings plan ran as always. The MSCI World is your largest position.", "notable": ["Fixed costs stayed the same."],
           "question": "What if the market falls by 30%?", "answer": "Your portfolio would then be worth €{after}, which is €{loss} less.", "title": "Before and after",
           "why": "This assumes the same fall for every holding. Your cash does not fall with it.", "rows": ("Today", "After the fall"), "assumed": "Fall in percent"},
}


def yahoo(path: str, **params) -> dict:
    """Erfundene Kurse im Format von Yahoo Finance, für jedes Kürzel immer dieselben."""
    symbol = path.split("/")[-1].replace("%5E", "^")
    price, today, paid = PRICES[symbol]
    if params.get("interval") == "1mo":
        return monthly(symbol, price)
    now, days, rnd = int(time.time()), 800, random.Random(symbol)
    closes = [price, price / (1 + today / 100)]
    while len(closes) <= days:
        closes.append(closes[-1] * math.exp(-rnd.gauss(.0004, .006 if symbol[0] in "^E" else .011)))
    stamps = [now - 86400 * n for n in range(days, -1, -1)]
    always = symbol.endswith("-EUR")
    closes = [c if always or n == days or datetime.fromtimestamp(ts).weekday() < 5 else None for n, (ts, c) in enumerate(zip(stamps, reversed(closes)))]
    years = (date.today().year - 1, date.today().year)
    dividends = {str(n): {"date": int(datetime(y, m, d, 9).timestamp()), "amount": a} for n, (y, (m, d, a)) in enumerate((y, p) for y in years for p in paid) if datetime(y, m, d) < datetime.now()}
    return {"chart": {"result": [{
        "meta": {"currency": "EUR", "regularMarketPrice": price, "regularMarketTime": now, "exchangeTimezoneName": "Europe/Berlin"},
        "timestamp": stamps, "indicators": {"quote": [{"close": closes}]}, "events": {"dividends": dividends}}]}}


def monthly(symbol: str, price: float) -> dict:
    """Erfundene Monatskurse, je Titel verschieden lang. Der letzte ist der laufende Monat."""
    count, growth, spread = {"EUNL.DE": (200, .006, .042), "CCC3.DE": (230, .006, .05), "BTC-EUR": (140, .03, .2)}.get(symbol, (230, .008, .075))
    rnd, closes, now = random.Random(symbol), [price], date.today().year * 12 + date.today().month - 1
    while len(closes) < count:
        closes.append(closes[-1] * math.exp(-rnd.gauss(growth, spread)))
    stamps = [int(datetime((now - n) // 12, (now - n) % 12 + 1, 1, 12).timestamp()) for n in range(count)]
    return {"chart": {"result": [{"meta": {"currency": "EUR", "exchangeTimezoneName": "Europe/Berlin"}, "timestamp": stamps[::-1],
                                  "indicators": {"quote": [{"close": closes[::-1]}], "adjclose": [{"adjclose": closes[::-1]}]}}]}}


def answer(lang: str) -> dict:
    """Erfundenes Gespräch in der Analyse, gerechnet mit dem Depot aus example.py."""
    text, invested = TEXT[lang], sum(p["value"] for p in engine.portfolio()["positions"])
    whole = lambda v: f"{v:,.0f}".replace(",", "." if lang == "de" else ",")  # noqa: E731
    rows = [{"label": label, "value": round(value, 2), "unit": "eur"} for label, value in zip(text["rows"], (invested, invested * .7))]
    return {"headline": text["answer"].format(after=whole(invested * .7), loss=whole(invested * .3)), "next": [], "unproven": [],
            "sections": [{"title": text["title"], "text": text["why"], "rows": rows}], "assumptions": {text["assumed"]: 30}}


class Person:
    """Ein angemeldeter Nutzer. Statt eines echten Passkeys zählt nur dessen Nummer."""

    def __init__(self, name: str, code: str, path: str):
        self.http = TestClient(main.app, base_url=config.ORIGIN, headers={"origin": config.ORIGIN})
        begun = self("POST", path, {"code": code})
        self("POST", "/setup/finish", {"flow": begun["flow"], "credential": {"id": name}, "code": pyotp.TOTP(begun["secret"]).now(), "automatic": True})
        self("PUT", "/welcome")

    def __call__(self, method: str, path: str, body=None, **more):
        r = self.http.request(method, "/api" + path, json=body, **more)
        r.raise_for_status()
        return r.json()

    def get(self, path: str):
        return self("GET", path)


def record(lang: str) -> dict:
    """Richtet eine App mit erfundenen Daten ein und fragt alles ab, was die Vorschau zeigen kann."""
    text, today, estimate = TEXT[lang], date.today(), {"value": 1850, "low": 1700, "high": 2050, "in_12_months": 1620, "confidence": "mittel", "sources": []}
    with ExitStack() as stack:
        for target, name, value in (
            (quotes, "_get", yahoo), (main, "_loop", lambda: main.asyncio.sleep(0)),
            (auth, "_verify_registration", lambda c, challenge: SimpleNamespace(credential_id=c["id"].encode(), credential_public_key=b"x", sign_count=0)),
            (review, "_ask", lambda facts: {k: text[k] for k in ("headline", "spending", "depot", "notable")} | {"created": int(time.time())}),
            (analysis, "_ask", lambda *a: answer(lang)),
            (valuation, "_ask", lambda *a: estimate | {"reason": text["reason"], "ts": int(time.time())}),
        ):
            stack.enter_context(patch.object(target, name, value))
        stack.enter_context(patch.dict(quotes.SYMBOLS, SYMBOLS))
        stack.enter_context(patch.dict(xray.FUNDS, clear=True))
        stack.enter_context(patch("app.work.spawn", lambda target, *args: target(*args)))
        for asked in (quotes.chart, quotes.find_symbol, quotes.describe, quotes.dividends, xray._load):
            asked.forget()
        db.init()
        db.enter(None)

        def fill(person: Person, start: dict) -> None:
            person("POST", "/import", files={"file": ("example.json", json.dumps(start))})
            person("PUT", "/language", {"lang": lang})

        start = example.build(today, lang)
        me = Person("me", config.SETUP_CODE, "/setup/begin")
        fill(me, start)
        with db.as_user(db.OWNER):
            db.put_secret("ai_key", "x")
            db.q("UPDATE accounts SET status='live'")
        me("PUT", "/friends/me", {"name": "Du" if lang == "de" else "You", "picture": main.friends.FIGURES[0]})
        for n, (name, titles) in enumerate(FRIENDS.items()):
            friend = Person(name, me("POST", "/invites", {"name": name})["url"].split("#")[1], "/setup/begin")
            depot = start["accounts"][0]
            fill(friend, {"instruments": [i for i in start["instruments"] if i["isin"] in titles],
                          "accounts": [depot | {"trades": [t for t in depot["trades"] if t["isin"] in titles]}]})
            friend("PUT", "/friends/me", {"name": name, "picture": main.friends.FIGURES[3 + 4 * n]})
            code = me("POST", "/friends/link", {"show": ["pct", "names"]})["url"].split("#")[1]
            friend("POST", "/friends/accept", {"code": code, "show": ["pct", "names"]})
            friend.get("/friends")
        bike = me("POST", "/assets", {"name": text["bike"], "category": "other", "details": text["details"], "bought": (today - timedelta(days=600)).isoformat(), "price": 2400})["id"]
        me("POST", f"/assets/{bike}/estimate", {})
        me("PUT", "/budgets/food", {"limit": 350})
        me("POST", "/refresh", {})
        with db.as_user(db.OWNER):
            engine.sync()
        with patch("app.db.spawn", lambda target, *args: target(*args)):
            me("POST", "/analysis", {"text": text["question"]})
        return collect(me, today, bike)


def collect(me: Person, today: date, asset: int) -> dict:
    isins = [p["isin"] for p in me.get("/portfolio")["positions"]]
    last_month = (today.replace(day=1) - timedelta(days=1)).isoformat()[:7]
    me("POST", f"/review/{last_month}", {})
    paths = ["/state", "/portfolio", "/xray", "/work", "/calendar", "/goals", "/friends", "/review", f"/review/{last_month}", "/analysis", "/analysis/1", f"/assets/{asset}", "/day", "/week",
             "/plugins", "/plugins/extras", "/passkeys", "/ai", "/bank", "/privacy", "/apps", "/tr/status"]
    paths += [f"/history?span={span}&scope={scope}" for scope in ("all", "depot") for span in SPANS]
    paths += [f"/history/{isin}?span={span}" for isin in isins for span in SPANS]
    paths += [f"/spending?period={period}&offset={n}" for period, count in (("week", 9), ("month", 6)) for n in range(count)] + ["/spending?period=month"]
    paths += [f"/depots/{a['id']}" for a in me.get("/portfolio")["accounts"] if a["status"] == "file"]
    answers = {path: me.get(path) for path in paths}
    # Tage und Wochen zum Zurückblättern
    for kind, count in (("day", 12), ("week", 4)):
        got, steps = answers["/" + kind], []
        for _ in range(count):
            if not got.get("prev"):
                break
            steps.append(got["prev"])
            got = answers[f"/{kind}?date={steps[-1]}"] = me.get(f"/{kind}?date={steps[-1]}")
        got["prev"] = None  # Hier endet die Vorschau.
        newest = answers["/" + kind].get(kind)
        answers[f"/{kind}?date={newest}"] = answers["/" + kind]
    # Ohne Rechte des Betreibers, damit in den Einstellungen nur steht, was jeder sieht.
    answers["/state"] |= {"owner": False, "confirm": []}
    return answers


def short(value):
    """Beträge auf den Cent, Anteile auf vier Stellen. Mehr zeigt die App nicht."""
    if isinstance(value, float):
        return round(value, 2 if abs(value) >= 100 else 5)
    if isinstance(value, dict):
        return {k: short(v) for k, v in value.items()}
    return [short(v) for v in value] if isinstance(value, list) else value


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    logging.disable(logging.INFO)
    lang = sys.argv[1] if len(sys.argv) > 1 else None
    if not lang:  # Je Sprache ein eigener Prozess, denn die App hält ihre Datenbank offen.
        for one in TEXT:
            subprocess.run([sys.executable, __file__, one], check=True)
        sys.exit()
    answers = short(record(lang))
    body = json.dumps({"now": int(time.time() * 1000), "answers": answers}, ensure_ascii=False, separators=(",", ":"))
    assert not re.search(r"https?://(?!localhost)", body.replace("https://finance.yahoo.com", "")), "Fremde Adresse in den Daten"
    (OUT / f"data-{lang}.js").write_text(f"// Aufgenommen mit tools/demo.py, alle Zahlen sind erfunden.\nexport default {body};\n", "utf-8")
