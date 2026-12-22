"""X-Ray: zerlegt ETFs in ihre Firmen und rechnet sie mit den direkt gehaltenen Aktien zusammen."""
import csv
import io
import json
import logging
import re
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from curl_cffi import requests

from . import db, quotes

log = logging.getLogger("xray")
_ISHARES = "https://www.ishares.com/uk/individual/en/products/{}/fund/1506575576011.ajax?fileType=csv&fileName=holdings&dataType=fund"
FUNDS = {"IE00B4L5Y983": _ISHARES.format(251882), "IE00BKM4GZ66": _ISHARES.format(264659)}
# Größte Firmen und Branchensummen, falls die Fondsdatei noch nie geladen werden konnte.
FALLBACK = json.loads((Path(__file__).parent / "fallback.json").read_text("utf-8"))
SECTORS = {
    "Information Technology": "Technologie", "Financials": "Finanzen", "Industrials": "Industrie",
    "Health Care": "Gesundheit", "Consumer Discretionary": "Zyklischer Konsum", "Communication": "Kommunikation",
    "Communication Services": "Kommunikation", "Consumer Staples": "Basiskonsum", "Energy": "Energie",
    "Materials": "Rohstoffe", "Utilities": "Versorger", "Real Estate": "Immobilien",
}
COUNTRIES = {
    "United States": "USA", "Japan": "Japan", "United Kingdom": "Großbritannien", "Canada": "Kanada",
    "France": "Frankreich", "Germany": "Deutschland", "Switzerland": "Schweiz", "Netherlands": "Niederlande",
    "Australia": "Australien", "Sweden": "Schweden", "Italy": "Italien", "Spain": "Spanien", "Denmark": "Dänemark",
    "Hong Kong": "Hongkong", "Singapore": "Singapur", "Ireland": "Irland", "Belgium": "Belgien", "Austria": "Österreich",
    "Finland": "Finnland", "Norway": "Norwegen", "China": "China", "Taiwan": "Taiwan", "India": "Indien",
    "Korea (South)": "Südkorea", "Brazil": "Brasilien", "Israel": "Israel",
}
# Direkt gehaltene Aktien, die der ETF unter anderem Namen führt oder gar nicht enthält.
KNOWN = {
    "US76206K1079": ("RHEINMETALL", "Industrie", "Deutschland"),
    "DE000BEAU1Y4": ("DOUGLAS", "Zyklischer Konsum", "Deutschland"),
    "DE0007037129": ("RWE", "Versorger", "Deutschland"),
    "DE000A1EWWW0": ("ADIDAS", "Zyklischer Konsum", "Deutschland"),
    "DE000ZAL1111": ("ZALANDO", "Zyklischer Konsum", "Deutschland"),
    "AT0000743059": ("OMV", "Energie", "Österreich"),
    "AT0000652011": ("ERSTE", "Finanzen", "Österreich"),
    "AT0000746409": ("VERBUND", "Versorger", "Österreich"),
}
_NOISE = re.compile(r"\b(INC|CORP|CORPORATION|PLC|AG|SA|SE|NV|LTD|CO|COM|COMPANY|CLASS|CL|A|B|C|THE|GROUP|HOLDINGS?|"
                    r"TECHNOLOGIES|PLATFORMS|ADR|REG|SHS|ORD)\b")


def key(name: str) -> str:
    """„NVIDIA CORP“ und „NVIDIA“ sollen dieselbe Firma sein, ebenso Alphabet A und C."""
    clean = re.sub(r"[^A-Z0-9 ]", " ", name.upper().replace("'", "").replace(".COM", ""))
    return " ".join(_NOISE.sub(" ", clean).split()) or clean.strip()


def pretty(name: str) -> str:
    """„ALPHABET INC CLASS A“ wird zu „Alphabet“."""
    words = re.split(r"\b(?:INC|CORP|CORPORATION|PLC|AG|SA|SE|NV|LTD|CLASS)\b", name.upper())[0].strip(" ,.-")
    return " ".join(w if len(w) <= 3 else w.capitalize() for w in (words or name.upper()).split())


def parse(text: str) -> tuple[str | None, list[dict]]:
    lines = text.lstrip("\ufeff").splitlines()
    start = next((i for i, l in enumerate(lines) if l.replace('"', "").startswith("Ticker,Name,")), None)
    if start is None:
        raise ValueError("Unbekanntes Format der Fondsdatei")
    as_of = None
    if m := re.search(r"(\d{1,2})[/ -]([A-Za-z]{3})[/ -](\d{4})", " ".join(lines[:start])):
        as_of = datetime.strptime(" ".join(m.groups()), "%d %b %Y").date().isoformat()
    out = []
    for r in csv.DictReader(io.StringIO("\n".join(lines[start:]))):
        if (r.get("Asset Class") or "").strip() != "Equity":
            continue
        try:
            weight = float(r["Weight (%)"].replace(",", ""))
        except (KeyError, ValueError, AttributeError):
            continue
        out.append({"name": r["Name"].strip(), "weight": weight / 100,
                    "sector": SECTORS.get((r.get("Sector") or "").strip(), "Andere"),
                    "country": COUNTRIES.get((r.get("Location") or "").strip(), (r.get("Location") or "Andere").strip())})
    if not 0.8 < sum(h["weight"] for h in out) < 1.05:
        raise ValueError("Die Gewichte der Fondsdatei ergeben kein Ganzes")
    return as_of, out


@quotes.shared(86400)
def _load(isin: str) -> tuple[str | None, list[dict]]:
    r = requests.get(FUNDS[isin], impersonate="chrome", timeout=30)
    r.raise_for_status()
    return parse(r.text)


def refresh() -> None:
    """Einmal pro Woche neu laden. Schlägt es fehl, gilt der letzte Stand weiter."""
    held = {r["isin"] for r in db.q("SELECT DISTINCT isin FROM positions")}
    for isin in held & FUNDS.keys():
        old = db.get(f"fund_{isin}")
        tried = db.get(f"fund_try_{isin}", 0)
        if (old and old["loaded"] > time.time() - 7 * 86400) or tried > time.time() - 6 * 3600:
            continue
        db.put(f"fund_try_{isin}", int(time.time()))
        try:
            as_of, holdings = _load(isin)
            db.put(f"fund_{isin}", {"loaded": int(time.time()), "as_of": as_of, "holdings": holdings})
        except Exception as e:
            log.warning("Fondsinhalt %s nicht geladen: %s", isin, e)


def analyse(portfolio: dict, top: int = 25) -> dict:
    total = portfolio["total"]
    firms: dict[str, dict] = {}
    sectors, countries = defaultdict(float), defaultdict(float)
    opened, closed, book = [], [], {}
    stocks = [p for p in portfolio["positions"] if p["kind"] == "stock"]
    names = {(KNOWN[p["isin"]][0] if p["isin"] in KNOWN else key(p["name"])): p["name"] for p in stocks}

    def add(k, name, direct, via):
        f = firms.setdefault(k, {"name": names.get(k, name), "direct": 0.0, "via": 0.0})
        f["direct"] += direct
        f["via"] += via

    for p in portfolio["positions"]:
        if p["kind"] != "etf":
            continue
        fund = db.get(f"fund_{p['isin']}") or FALLBACK.get(p["isin"])
        if not fund:
            closed.append({"name": p["name"], "value": p["value"]})
            continue
        opened.append({"name": p["name"], "as_of": fund["as_of"], "complete": "rest" not in fund})
        covered = 0.0
        for h in fund["holdings"]:
            value, k = p["value"] * h["weight"], key(h["name"])
            book[k] = (h["sector"], h["country"])
            add(k, pretty(h["name"]), 0.0, value)
            sectors[h["sector"]] += value
            countries[h["country"]] += value
            covered += value
        for sector, weight in fund.get("rest", {}).items():
            sectors[sector] += p["value"] * weight
        sectors["Andere"] += p["value"] * (1 - sum(fund.get("rest", {}).values())) - covered
        countries["Übrige Länder"] += p["value"] - covered
    for p in stocks:
        k = KNOWN[p["isin"]][0] if p["isin"] in KNOWN else key(p["name"])
        sector, country = KNOWN[p["isin"]][1:] if p["isin"] in KNOWN else book.get(k, ("Andere", "Andere"))
        add(k, p["name"], p["value"], 0.0)
        sectors[sector] += p["value"]
        countries[country] += p["value"]
    rest = {"Cash": portfolio["cash"], "Nicht zerlegte ETFs": sum(c["value"] for c in closed),
            "Krypto und Sonstiges": sum(p["value"] for p in portfolio["positions"] if p["kind"] not in ("etf", "stock"))}
    for name, value in rest.items():
        if value > 0:
            sectors[name] += value
            countries[name] += value

    def share(d):
        return [{"name": n, "share": v / total} for n, v in sorted(d.items(), key=lambda x: -x[1]) if v / total > 1e-5] if total else []

    ranked = sorted(firms.values(), key=lambda f: -(f["direct"] + f["via"]))
    return {"firms": [{"name": f["name"], "direct": f["direct"] / total, "via": f["via"] / total,
                       "value": f["direct"] + f["via"]} for f in ranked[:top]] if total else [],
            "count": len(firms), "sectors": share(sectors), "countries": share(countries),
            "opened": opened, "closed": [c["name"] for c in closed]}
