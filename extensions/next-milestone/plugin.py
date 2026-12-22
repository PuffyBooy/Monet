"""Beispiel für ein Code-Plugin: Kachel, Hintergrundarbeit und eigene Seite."""
from datetime import date


def _next(value: float) -> float:
    """1.000, 2.000, 5.000, 10.000, 20.000, 50.000 und so weiter."""
    step = 1000
    while True:
        for factor in (1, 2, 5):
            if step * factor > value:
                return step * factor
        step *= 10


def tiles(app):
    net = app.portfolio()["net"]
    return [{"title": {"de": "Bis zum nächsten Meilenstein", "en": "To the next milestone"}, "show": "money", "value": _next(net) - net}]


def update(app):
    """Merkt sich, wann eine runde Summe zum ersten Mal erreicht war."""
    net, reached = app.portfolio()["net"], app.get("reached", {})
    goal = 1000
    while goal <= net:
        reached.setdefault(str(int(goal)), date.today().isoformat())
        goal = _next(goal)
    app.put("reached", reached)


def answer(app, action, data):
    if action != "list":
        raise ValueError("Unknown action")
    net = app.portfolio()["net"]
    return {"net": net, "next": _next(net), "reached": app.get("reached", {})}
