"""Logos der Wertpapiere. Der Server holt sie einmal bei Trade Republic, der Browser lädt nichts von fremden Adressen."""
import logging
import re
import time

from curl_cffi import requests

from . import config, db

log = logging.getLogger("logos")
URL = "https://assets.traderepublic.com/img/logos/{}/v2/dark.min.svg"
ISIN = re.compile(r"[A-Z]{2}[A-Z0-9]{9}[0-9]")
RETRY_SECONDS = 7 * 86400


def path(isin: str):
    return config.DATA_DIR / "logos" / f"{isin}.svg"


def color(svg: str) -> str | None:
    """Kräftigste Farbe im Logo. Reines Schwarz, Weiß und Grau zählen nicht."""
    best, strength = None, 40
    for c in re.findall(r"#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b", svg):
        c = c if len(c) == 6 else "".join(x * 2 for x in c)
        rgb = [int(c[i:i + 2], 16) for i in (0, 2, 4)]
        if max(rgb) - min(rgb) > strength:
            best, strength = f"#{c.lower()}", max(rgb) - min(rgb)
    return best


def known() -> dict[str, str | None]:
    """ISIN -> Farbe aller Logos, die schon am Server liegen."""
    return {i: x["color"] for i, x in db.get("logos", {}).items() if x["ok"]}


def refresh() -> None:
    logos, now = db.get("logos", {}), int(time.time())
    for r in db.q("SELECT DISTINCT isin FROM positions"):
        isin, old = r["isin"], logos.get(r["isin"])
        if not ISIN.fullmatch(isin) or (old and (old["ok"] or now - old["ts"] < RETRY_SECONDS)):
            continue
        svg = None
        try:
            answer = requests.get(URL.format(isin), timeout=15, impersonate="chrome")
            if answer.ok and len(answer.content) < 300_000 and "<svg" in answer.text[:1000]:
                svg = answer.text
        except requests.RequestsError:
            log.warning("Logo gerade nicht erreichbar.")
            return
        if svg:
            path(isin).parent.mkdir(exist_ok=True)
            path(isin).write_text(svg)
        logos[isin] = {"ok": bool(svg), "color": color(svg) if svg else None, "ts": now}
        db.put("logos", logos)
