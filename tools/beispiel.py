"""Erzeugt eine Startdatei mit frei erfundenen Zahlen zum Ausprobieren: python tools/beispiel.py > beispiel.json"""
import json
import random
import sys
import time
from datetime import date, timedelta

TITLES = [
    ("IE00B4L5Y983", "MSCI World", "etf", 95.0), ("DE0007164600", "SAP", "stock", 190.0),
    ("DE0007236101", "Siemens", "stock", 175.0), ("US5949181045", "Microsoft", "stock", 370.0),
    ("US1912161007", "Coca-Cola", "stock", 58.0), ("XF000BTC0017", "Bitcoin", "crypto", 61000.0),
]
SINGLE = [("DE0007164600", 6, 640), ("DE0007236101", 5, 520), ("US5949181045", 4, 430), ("US1912161007", 20, 300), ("XF000BTC0017", .02, 210)]
SHOPS = [("Billa", "food", 9, 48), ("Spar", "food", 6, 35), ("Pizzeria Beispiel", "eat", 11, 27), ("Café Muster", "eat", 4, 12),
         ("Tankstelle", "move", 35, 62), ("Kino", "fun", 12, 24), ("Apotheke", "health", 5, 22), ("Zalando", "shop", 25, 90)]
FIXED = [(1, 2450, "Gehalt", "income"), (2, -780, "Miete", "home"), (3, -19.9, "Handytarif", "digital"), (5, -12.99, "Musik-Abo", "digital"),
         (8, -54.3, "Strom", "home"), (12, -38.5, "Versicherung", "insure"), (15, -29.9, "Fitnessstudio", "fun")]


def build(today: date) -> dict:
    rnd, start = random.Random(7), today - timedelta(days=730)
    price = {isin: p for isin, _, _, p in TITLES}
    trades = [{"day": (today - timedelta(days=ago)).isoformat(), "isin": i, "qty": q, "price": price[i]} for i, q, ago in SINGLE]
    spending, day = [], start
    while day <= today:
        if day.day == 2:
            rate = price["IE00B4L5Y983"] * (1 + (day - start).days / 730 * .28)
            trades.append({"day": day.isoformat(), "isin": "IE00B4L5Y983", "qty": round(300 / rate, 4), "price": round(rate, 2)})
        if (today - day).days <= 240:
            rows = [(a, n, c) for d, a, n, c in FIXED if d == day.day]
            if rnd.random() < .62:
                name, category, low, high = rnd.choice(SHOPS)
                rows.append((-round(rnd.uniform(low, high), 2), name, category))
            spending += [{"id": f"beispiel-{day}-{n}", "day": day.isoformat(), "amount": a, "name": f"{name}", "category": c} for n, (a, name, c) in enumerate(rows)]
        day += timedelta(days=1)
    now = int(time.time())
    return {
        "instruments": [{"isin": i, "name": n, "kind": k} for i, n, k, _ in TITLES],
        "accounts": [
            {"id": "beispiel-depot", "name": "Beispieldepot", "cash": 1500, "as_of": now, "trades": sorted(trades, key=lambda t: t["day"]),
             "cash_days": {start.isoformat(): 1500}},
            {"id": "beispiel-giro", "name": "Beispielkonto", "kind": "giro", "cash": 3240.5, "as_of": now, "trades": [], "cash_days": {}},
        ],
        "spending": {"beispiel-giro": spending},
        "goals": [{"name": "Eigene Wohnung", "target": 60000, "source": "depot", "monthly": 300, "rate": 5}],
    }


if __name__ == "__main__":
    json.dump(build(date.today()), sys.stdout, ensure_ascii=False, indent=1)
