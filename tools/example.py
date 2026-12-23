"""Startdatei mit frei erfundenen Zahlen zum Ausprobieren. Starter file with made-up numbers for trying out the app.

python3 tools/example.py > example.json        English
python3 tools/example.py de > example.json     Deutsch
"""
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
ENGLISH = {
    "Pizzeria Beispiel": "Pizza Place", "Café Muster": "Corner Café", "Tankstelle": "Petrol Station", "Kino": "Cinema", "Apotheke": "Pharmacy",
    "Gehalt": "Salary", "Miete": "Rent", "Handytarif": "Phone Plan", "Musik-Abo": "Music Subscription", "Strom": "Electricity",
    "Versicherung": "Insurance", "Fitnessstudio": "Gym", "Beispieldepot": "Example broker", "Beispielkonto": "Example bank", "Eigene Wohnung": "My own flat",
}


def build(today: date, lang: str = "de") -> dict:
    def name(german: str) -> str:
        return ENGLISH.get(german, german) if lang == "en" else german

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
                shop, category, low, high = rnd.choice(SHOPS)
                rows.append((-round(rnd.uniform(low, high), 2), shop, category))
            spending += [{"id": f"example-{day}-{n}", "day": day.isoformat(), "amount": a, "name": name(who), "category": c} for n, (a, who, c) in enumerate(rows)]
        day += timedelta(days=1)
    now = int(time.time())
    return {
        "instruments": [{"isin": i, "name": n, "kind": k} for i, n, k, _ in TITLES],
        "accounts": [
            {"id": "example-depot", "name": name("Beispieldepot"), "cash": 1500, "as_of": now, "trades": sorted(trades, key=lambda t: t["day"]),
             "cash_days": {start.isoformat(): 1500}},
            {"id": "example-giro", "name": name("Beispielkonto"), "kind": "giro", "cash": 3240.5, "as_of": now, "trades": [], "cash_days": {}},
        ],
        "spending": {"example-giro": spending},
        "goals": [{"name": name("Eigene Wohnung"), "target": 60000, "steps": [{"name": "", "amount": 70000}], "source": "depot", "monthly": 300, "rate": 5}],
    }


if __name__ == "__main__":
    json.dump(build(date.today(), "de" if sys.argv[1:] == ["de"] else "en"), sys.stdout, ensure_ascii=False, indent=1)
