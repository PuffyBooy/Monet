"""Kurse und Tagesschlusskurse von Yahoo Finance, umgerechnet in Euro.

Das ist die Reserve, solange Trade Republic nicht verbunden ist oder einen Titel nicht kennt,
und die Quelle für den Verlauf.
"""
import functools
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.parse import quote
from zoneinfo import ZoneInfo

from curl_cffi import requests

log = logging.getLogger("quotes")
BASE = "https://query1.finance.yahoo.com"
VIENNA = ZoneInfo("Europe/Vienna")

# Handelsplätze in Euro, wo es sie gibt. Unbekannte ISINs werden über die Suche aufgelöst.
SYMBOLS = {
    "IE00B4L5Y983": "EUNL.DE", "IE00BK5BQT80": "VWCE.DE", "IE00BKM4GZ66": "IS3N.DE",
    "US67066G1040": "NVD.DE", "US0231351067": "AMZ.DE", "US0378331005": "APC.DE",
    "XF000XRP0018": "XRP-EUR", "XF000SOL0012": "SOL-EUR", "XF000BTC0017": "BTC-EUR", "XF000ETH0019": "ETH-EUR",
}


def shared(seconds: int):
    """Mehrere Nutzer mit demselben Titel fragen nur einmal nach."""
    def wrap(fn):
        kept: dict[tuple, tuple[float, object]] = {}

        def ask(*args):
            now = time.time()
            if args in kept and kept[args][0] > now:
                return kept[args][1]
            value = fn(*args)
            if value is not None:
                for old in [k for k, v in list(kept.items()) if v[0] <= now]:
                    kept.pop(old, None)
                kept[args] = (now + seconds, value)
            return value
        ask.forget = kept.clear
        return functools.wraps(fn)(ask)
    return wrap


def _get(path: str, **params) -> dict:
    r = requests.get(BASE + path, params=params, impersonate="chrome", timeout=15)
    r.raise_for_status()
    return r.json()


@shared(86400)
def find_symbol(isin: str) -> str | None:
    if isin in SYMBOLS:
        return SYMBOLS[isin]
    hits = [h["symbol"] for h in _get("/v1/finance/search", q=isin, quotesCount=6, newsCount=0).get("quotes", [])
            if h.get("symbol")]
    return next((h for h in hits if h.endswith(".DE")), hits[0] if hits else None)


@shared(86400)
def describe(isin: str) -> dict | None:
    """Name und Art eines Titels."""
    hits = [h for h in _get("/v1/finance/search", q=isin, quotesCount=6, newsCount=0).get("quotes", []) if h.get("symbol")]
    hit = next((h for h in hits if h["symbol"].endswith(".DE")), hits[0] if hits else None)
    name = hit and (hit.get("longname") or hit.get("shortname"))
    return {"name": " ".join(name.split())[:80], "type": hit.get("quoteType")} if name else None


@shared(120)
def chart(symbol: str, span: str) -> dict:
    """Aktueller Kurs und Tagesschlüsse in der Handelswährung."""
    res = _get(f"/v8/finance/chart/{quote(symbol, safe='=')}", range=span, interval="1d")["chart"]["result"][0]
    meta = res["meta"]
    tz = ZoneInfo(meta.get("exchangeTimezoneName") or "UTC")
    closes = {}
    raw = res["indicators"]["quote"][0].get("close") or []
    for ts, c in zip(res.get("timestamp") or [], raw):
        if c is not None:
            closes[datetime.fromtimestamp(ts, tz).date().isoformat()] = float(c)
    ts = int(meta.get("regularMarketTime") or time.time())
    today = datetime.fromtimestamp(ts, tz).date().isoformat()
    before = [d for d in closes if d < today]
    currency, factor = meta.get("currency") or "EUR", 1.0
    if currency in ("GBp", "GBX"):
        currency, factor = "GBP", 0.01
    return {
        "price": float(meta["regularMarketPrice"]) * factor,
        "prev": closes[max(before)] * factor if before else None,
        "closes": {d: c * factor for d, c in closes.items()}, "ts": ts, "currency": currency,
    }


@shared(86400)
def months(symbol: str) -> dict[str, float]:
    """Schlusskurse der fertigen Monate in Euro, Ausschüttungen eingerechnet: JJJJ-MM -> Kurs. So weit zurück, wie es Kurse gibt."""
    # Mit range=max wählt Yahoo die Abstände selbst, mal Wochen und mal Quartale. Mit festem Anfang bleibt es bei Monaten.
    res = _get(f"/v8/finance/chart/{quote(symbol, safe='=')}", period1=0, period2=int(time.time()), interval="1mo")["chart"]["result"][0]
    tz, currency = ZoneInfo(res["meta"].get("exchangeTimezoneName") or "UTC"), res["meta"].get("currency") or "EUR"
    raw = (res["indicators"].get("adjclose") or [{}])[0].get("adjclose") or res["indicators"]["quote"][0].get("close") or []
    out = {datetime.fromtimestamp(ts, tz).strftime("%Y-%m"): float(c) for ts, c in zip(res.get("timestamp") or [], raw) if c and c > 0}
    out.pop(vienna_day()[:7], None)
    if currency != "EUR" and not symbol.endswith("=X"):
        # Pence statt Pfund ist hier egal, es zählen nur Veränderungen.
        rates = months(f"EUR{'GBP' if currency in ('GBp', 'GBX') else currency}=X")
        out = {m: c / rates[m] for m, c in out.items() if m in rates}
    return out


@shared(43200)
def dividends(symbol: str) -> dict[str, float]:
    """Ausschüttungen der letzten zwei Jahre: Ex-Tag -> Euro je Stück, umgerechnet zum heutigen Kurs."""
    res = _get(f"/v8/finance/chart/{quote(symbol, safe='=')}", range="2y", interval="1d", events="div")["chart"]["result"][0]
    meta = res["meta"]
    tz, currency, factor = ZoneInfo(meta.get("exchangeTimezoneName") or "UTC"), meta.get("currency") or "EUR", 1.0
    found = (res.get("events") or {}).get("dividends") or {}
    if found and currency in ("GBp", "GBX"):
        currency, factor = "GBP", 0.01
    if found and currency != "EUR":
        factor /= chart(f"EUR{currency}=X", "5d")["price"]
    return {datetime.fromtimestamp(int(d.get("date") or ts), tz).date().isoformat(): float(d["amount"]) * factor for ts, d in found.items()}


def _rate_on(rates: dict[str, float], days: list[str], day: str) -> float:
    earlier = [d for d in days if d <= day]
    return rates[earlier[-1] if earlier else days[0]]


def in_eur(c: dict, span: str, fx_cache: dict) -> dict:
    if c["currency"] == "EUR":
        return c
    fx = fx_cache.get(c["currency"]) or chart(f"EUR{c['currency']}=X", span)
    fx_cache[c["currency"]] = fx
    days = sorted(fx["closes"])
    out = dict(c, price=c["price"] / fx["price"], currency="EUR")
    out["prev"] = c["prev"] / (fx["prev"] or fx["price"]) if c["prev"] else None
    out["closes"] = {d: v / _rate_on(fx["closes"], days, d) for d, v in c["closes"].items()} if days else {}
    return out


def fetch(symbols: dict[str, str], span: str = "5d") -> tuple[dict[str, dict], dict[str, str]]:
    """symbols: ISIN -> Kürzel. Liefert Ergebnisse und Fehler je ISIN, einer reißt die anderen nicht mit."""
    out, errors, fx = {}, {}, {}
    with ThreadPoolExecutor(6) as pool:
        asked = {isin: pool.submit(chart, symbol, span) for isin, symbol in symbols.items()}
    for isin, answer in asked.items():
        try:
            out[isin] = in_eur(answer.result(), span, fx)
        except Exception as e:
            log.warning("Kein Kurs für %s: %s", symbols[isin], type(e).__name__)
            errors[isin] = type(e).__name__
    return out, errors


def vienna_day(ts: float | None = None) -> str:
    return datetime.fromtimestamp(ts or time.time(), timezone.utc).astimezone(VIENNA).date().isoformat()
