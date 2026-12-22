"""Bereiche, die jeder Nutzer für sich ein- oder ausschaltet. Übersicht, Depot und Analyse gibt es immer.

Aus heißt nur: nicht zu sehen, und die KI bekommt daraus nichts. Vorhandene Daten bleiben und zählen zum Gesamtvermögen.
"""
from . import db

ALL = ("daily", "things", "friends")


def on() -> list[str]:
    """Ohne eigene Auswahl ist alles an. Neue Nutzer außer dem Besitzer beginnen nur mit dem Depot."""
    chosen = db.get("areas")
    return list(ALL) if chosen is None else [a for a in ALL if a in chosen]


def choose(areas: list[str]) -> None:
    db.put("areas", [a for a in ALL if a in areas])


def turn_on(area: str) -> None:
    choose([*on(), area])
