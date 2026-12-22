"""Freunde: verbinden, freigeben, zurücknehmen. Nichts darf ohne Freigabe zu sehen oder abgelegt sein."""
import json
import re
import time

import pytest

from app import areas, db, friends, main
from tests.test_review import ago, closes, own, trade
from tests.test_users import Device, passkeys  # noqa: F401


@pytest.fixture
def two():
    """Der Besitzer und Ben, der streng verschlüsselt."""
    a, b = Device("a"), Device("b")
    a.set_up("geheim")
    b.set_up(a("POST", "/invites", {"name": "Ben"})["url"].split("#")[1], password="ein langes Datenpasswort")
    a("PUT", "/friends/me", {"name": "Anna", "picture": "punk"})
    for user, kurse in ((1, (100, 110, 121)), (2, (100, 90, 99))):
        with db.as_user(user):
            own(name=f"Aktie {user}")
            trade("A", ago(20), 10)
            closes("A", dict(zip((ago(5), ago(4), ago(3)), kurse)))
    return a, b


def connect(a, b, mine=("pct",), theirs=("pct",)):
    code = a("POST", "/friends/link", {"show": list(mine)})["url"].split("#")[1]
    b("POST", "/friends/accept", {"code": code, "show": list(theirs)})
    assert b("GET", "/friends")["friends"][0]["waiting"] == bool(mine and theirs)
    a("GET", "/friends"), b("GET", "/friends")
    return code


def test_both_have_to_agree_and_the_link_works_once(two):
    a, b = two
    code = a("POST", "/friends/link", {"show": ["pct"]})["url"].split("#")[1]
    assert not a("GET", "/friends")["friends"] and not b("GET", "/friends")["friends"]
    a("POST", "/friends/look", {"code": code}, 400)
    seen = b("POST", "/friends/look", {"code": code})
    assert seen["friend"] == {"name": "Anna", "picture": "punk"} and seen["shows"] == ["pct"] and seen["me"]["name"] == "Ben"
    b("POST", "/friends/accept", {"code": code, "show": ["pct"]})
    b("POST", "/friends/accept", {"code": code, "show": ["pct"]}, 404)
    assert "friends" in b("GET", "/portfolio")["areas"]
    again = a("POST", "/friends/link", {"show": []})["url"].split("#")[1]
    b("POST", "/friends/look", {"code": again}, 400)


def test_only_what_is_shared_is_stored(two):
    a, b = two
    connect(a, b)
    seen = b("GET", "/friends")["friends"][0]
    assert [d["pct"] for d in seen["days"]] == [10, 10] and seen["names"] is None and seen["at"]
    stored = db.login.one("SELECT data FROM shared WHERE user=1")["data"]
    assert "eur" not in stored and "Aktie" not in stored
    a("PUT", "/friends/2", {"show": ["eur", "names"]})
    seen = b("GET", "/friends")["friends"][0]
    assert seen["days"][0]["eur"] == 100 and seen["names"] == ["Aktie 1"] and "pct" in seen["days"][0]


def test_nothing_shared_means_nothing_seen(two):
    a, b = two
    connect(a, b)
    assert a("GET", "/friends")["friends"][0]["days"]
    a("PUT", "/friends/2", {"show": []})
    assert not db.login.one("SELECT 1 FROM shared WHERE user=1")
    assert not a("GET", "/friends")["friends"][0]["days"] and not b("GET", "/friends")["friends"][0]["days"]


def test_values_stay_readable_while_the_data_is_locked(two):
    a, b = two
    connect(a, b)
    db.lock(2)
    with pytest.raises(db.Locked), db.as_user(2):
        db.get("x")
    assert [round(d["pct"]) for d in a("GET", "/friends")["friends"][0]["days"]] == [-10, 10]


def test_hiding_removing_and_deleting_clean_up(two):
    a, b = two
    connect(a, b)
    a("PUT", "/areas", {"on": ["daily"]})
    assert not db.login.one("SELECT 1 FROM shared WHERE user=1") and not b("GET", "/friends")["friends"][0]["days"]
    b("DELETE", "/friends/1")
    b("DELETE", "/friends/1", status=404)
    assert not db.login.q("SELECT * FROM friends") and not db.login.q("SELECT * FROM shared")
    connect(a, b)
    db.remove_user(2)
    assert not db.login.q("SELECT * FROM friends") and not db.login.q("SELECT * FROM shared") and not db.login.q("SELECT * FROM profiles WHERE user=2")


def test_strangers_are_out_of_reach(two):
    a, b = two
    a("PUT", "/friends/2", {"show": ["pct"]}, 404)
    a("PUT", "/friends/me", {"name": " ", "picture": "punk"}, 400)
    a("PUT", "/friends/me", {"name": "Anna", "picture": "../x"}, 422)
    a("POST", "/friends/link", {"show": ["alles"]}, 422)


def test_old_links_end(two):
    a, b = two
    code = a("POST", "/friends/link", {"show": ["pct"]})["url"].split("#")[1]
    db.login.q("UPDATE friend_links SET until=?", int(time.time()) - 1)
    b("POST", "/friends/look", {"code": code}, 404)
    for _ in range(12):
        a("POST", "/friends/link", {"show": ["pct"]})
    assert db.login.one("SELECT COUNT(*) n FROM friend_links")["n"] == 10


def test_every_figure_has_a_picture():
    listed = re.findall(r'^  (\w+): \["#[0-9a-f]{6}"', (main.STATIC / "figures.js").read_text("utf-8"), re.M)
    assert sorted(listed) == list(friends.FIGURES)
    friends.set_profile(db.OWNER, "Anna", "oma")
    db.login.q("UPDATE profiles SET picture='weg'")
    assert friends.profile(db.OWNER)["picture"] in friends.FIGURES and friends.profile(db.OWNER)["name"] == "Anna"


def test_background_update_publishes(two):
    a, b = two
    connect(a, b)
    db.login.q("DELETE FROM shared")
    with db.as_user(1):
        assert "friends" in areas.on()
        friends.publish()
    assert len(json.loads(db.login.one("SELECT data FROM shared")["data"])["days"]) == 2
