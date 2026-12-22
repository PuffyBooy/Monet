"""Freunde: Tagesergebnisse des Depots vergleichen, wenn beide zugestimmt haben.

Die Daten eines Nutzers öffnet nur sein eigener Schlüssel. Was er mit einem Freund teilt, legt die App darum getrennt in
login.db ab, je Freund genau die freigegebenen Werte und nicht mehr. Aktualisiert wird, wenn seine Daten ohnehin offen sind.
Wer etwas zurücknimmt, löscht damit auch die abgelegten Werte. Zu sehen bekommt nur etwas, wer selbst etwas teilt.
"""
import json
import secrets
import time
from pathlib import Path

from fastapi import HTTPException

from . import areas, auth, config, db, review

# Was ein Freund sehen darf. Ohne Prozente gibt es nichts zu vergleichen, darum gehören sie immer dazu.
SHOW = ("pct", "eur", "names")
# Wer mitspielt, bestimmen die Bilder. Name und Satz dazu stehen in static/figures.js.
FIGURES = tuple(sorted(p.stem for p in (Path(__file__).parent / "static" / "portraits").glob("*.webp")))
# Drei Wochen, damit neben den letzten fünf Handelstagen auch die ganze letzte Woche dabei ist.
DAYS = 15
LINK_DAYS = 7
MAX_FRIENDS = 30
GONE = "Dieser Link gilt nicht mehr. Lass dir einen neuen schicken."


def profile(user: int) -> dict:
    row = db.login.one("SELECT name, picture FROM profiles WHERE user=?", user)
    if not row or row["picture"] not in FIGURES:  # Neu, oder die Figur gibt es nicht mehr.
        db.login.q("INSERT INTO profiles VALUES(?,(SELECT name FROM users WHERE id=?),?) ON CONFLICT(user) DO UPDATE SET picture=excluded.picture", user, user, secrets.choice(FIGURES))
        row = db.login.one("SELECT name, picture FROM profiles WHERE user=?", user)
    return dict(row)


def set_profile(user: int, name: str, picture: str) -> None:
    if not name.strip():
        raise HTTPException(400, "Bitte einen Namen eingeben.")
    profile(user)
    db.login.q("UPDATE profiles SET name=?, picture=? WHERE user=?", name.strip(), picture, user)


def _tidy(show: list[str]) -> str:
    return ",".join(s for s in SHOW if s in show or (s == "pct" and show))


# --- Verbinden ---------------------------------------------------------------------

def invite(user: int, show: list[str]) -> dict:
    """Einmaliger Link. Mit ihm stimmt der Absender zu, der Empfänger muss selbst noch zustimmen."""
    if not profile(user)["name"]:
        raise HTTPException(400, "Bitte einen Namen eingeben.")
    _room(user)
    code, now = secrets.token_urlsafe(24), int(time.time())
    db.login.q("DELETE FROM friend_links WHERE until<? OR hash IN (SELECT hash FROM friend_links WHERE user=? ORDER BY until DESC LIMIT -1 OFFSET 9)", now, user)
    db.login.q("INSERT INTO friend_links VALUES(?,?,?,?)", auth.digest(code), user, _tidy(show), now + LINK_DAYS * 86400)
    return {"url": f"{config.ORIGIN}/friends#{code}", "days": LINK_DAYS}


def _room(user: int) -> None:
    if db.login.one("SELECT COUNT(*) n FROM friends WHERE user=?", user)["n"] >= MAX_FRIENDS:
        raise HTTPException(400, "Mehr als 30 Freunde gehen nicht.")


def _link(user: int, code: str):
    row = db.login.one("SELECT * FROM friend_links WHERE hash=? AND until>?", auth.digest(code), int(time.time()))
    if not row:
        raise HTTPException(404, GONE)
    if row["user"] == user:
        raise HTTPException(400, "Das ist dein eigener Link. Schick ihn einem Freund.")
    if db.login.one("SELECT 1 FROM friends WHERE user=? AND friend=?", user, row["user"]):
        raise HTTPException(400, "Ihr seid schon verbunden.")
    return row


def look(user: int, code: str) -> dict:
    row = _link(user, code)
    return {"friend": profile(row["user"]), "shows": [s for s in row["show"].split(",") if s], "me": profile(user)}


def accept(user: int, code: str, show: list[str]) -> None:
    with db.login.tx():
        row = _link(user, code)
        if not profile(user)["name"]:
            raise HTTPException(400, "Bitte einen Namen eingeben.")
        for one in (user, row["user"]):
            _room(one)
        now = int(time.time())
        db.login.executemany("INSERT INTO friends VALUES(?,?,?,?)", [(user, row["user"], _tidy(show), now), (row["user"], user, row["show"], now)])
        db.login.q("DELETE FROM friend_links WHERE hash=?", row["hash"])
    if "friends" not in areas.on():
        areas.turn_on("friends")


def _known(user: int, friend: int) -> None:
    if not db.login.one("SELECT 1 FROM friends WHERE user=? AND friend=?", user, friend):
        raise HTTPException(404, "Diesen Freund gibt es nicht.")


def share(user: int, friend: int, show: list[str]) -> None:
    _known(user, friend)
    with db.login.tx():
        db.login.q("UPDATE friends SET show=? WHERE user=? AND friend=?", _tidy(show), user, friend)
        db.login.q("DELETE FROM shared WHERE user=? AND friend=?", user, friend)
    publish()


def remove(user: int, friend: int) -> None:
    """Trennt beide Seiten und löscht, was sie einander gezeigt haben."""
    _known(user, friend)
    with db.login.tx():
        for table in ("friends", "shared"):
            db.login.q(f"DELETE FROM {table} WHERE (user=? AND friend=?) OR (user=? AND friend=?)", user, friend, friend, user)


# --- Werte -------------------------------------------------------------------------

def _values() -> dict:
    days = [{"day": d["day"], "pct": round(d["pct"], 3), "eur": d["change"]} for d in review.results(DAYS) if d["rows"] and d["pct"] is not None]
    # Nach dem Alphabet, damit die Reihenfolge nichts über die Größe verrät.
    names = sorted(r["name"] for r in db.q("SELECT DISTINCT i.name FROM positions p JOIN instruments i USING(isin) WHERE p.qty>0"))
    return {"days": days, "names": names}


def _only(values: dict, show: str) -> dict:
    """Schneidet alles weg, was nicht freigegeben ist, bevor es gespeichert wird."""
    allowed = show.split(",")
    days = [{k: d[k] for k in ("day", "pct", "eur") if k == "day" or k in allowed} for d in values["days"]]
    return {"days": days} | ({"names": values["names"]} if "names" in allowed else {})


def publish(values: dict | None = None) -> None:
    """Legt für jeden Freund den neuen Stand des aktuellen Nutzers ab."""
    user = db.current()
    if "friends" not in areas.on():
        db.login.q("DELETE FROM shared WHERE user=?", user)
        return
    if not db.login.one("SELECT 1 FROM friends WHERE user=? AND show<>''", user):
        return
    values, now = values or _values(), int(time.time())
    with db.login.tx():
        # Erst hier nachsehen, was erlaubt ist. In der Zwischenzeit kann jemand etwas zurückgenommen haben.
        for r in db.login.q("SELECT friend, show FROM friends WHERE user=? AND show<>''", user):
            db.login.q("INSERT OR REPLACE INTO shared VALUES(?,?,?,?)", user, r["friend"], json.dumps(_only(values, r["show"])), now)


def overview() -> dict:
    user, values = db.current(), _values()
    publish(values)
    friends = []
    for r in db.login.q("SELECT f.friend, f.show, s.data, s.at, b.show AS back FROM friends f JOIN friends b ON b.user=f.friend AND b.friend=f.user "
                        "LEFT JOIN shared s ON s.user=f.friend AND s.friend=f.user WHERE f.user=? ORDER BY f.since, f.friend", user):
        seen = json.loads(r["data"]) if r["data"] and r["show"] else {}
        friends.append({"id": r["friend"], **profile(r["friend"]), "show": [s for s in r["show"].split(",") if s], "at": r["at"] if seen else None,
                        # Freigegeben, aber seine Daten waren seither nicht offen.
                        "waiting": bool(r["show"] and r["back"] and not r["data"]), "days": seen.get("days", []), "names": seen.get("names")})
    return {"me": {**profile(user), **values}, "friends": friends}


def export(user: int) -> dict:
    return {"profile": profile(user), "friends": [{"name": profile(r["friend"])["name"], "show": r["show"], "since": r["since"]}
                                                  for r in db.login.q("SELECT * FROM friends WHERE user=?", user)]}
