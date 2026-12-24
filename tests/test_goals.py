import json
from datetime import date, timedelta

import pytest
from fastapi import HTTPException

from app import actions, analysis, assets, config, cutout, db, engine, goals, quotes, transfer
from test_cutout import CUT, photo
from test_review import closes, own, trade
from test_users import Device, passkeys  # noqa: F401


@pytest.fixture(autouse=True)
def signed_in(passkeys):  # noqa: F811
    db.enter(db.OWNER)


def day(back: int) -> str:
    return (date.fromisoformat(quotes.vienna_day()) - timedelta(days=back)).isoformat()


def accounts():
    """Depot tr mit 500 in Titeln und 100 Cash, dazu ein Girokonto mit 200."""
    own(price=50, prev=50)
    db.q("UPDATE accounts SET cash=100 WHERE id='tr'")
    db.q("INSERT INTO accounts(id,name,cash,kind) VALUES('g','Giro',200,'giro')")


def goal(name="Motorrad", target=1000, source="pick", parts=(), **more) -> int:
    return actions.save_goal(None, actions.Goal(name=name, target=target, source=source, parts=[{"account": a, "part": p, "amount": n} for a, p, n in parts], **more))


def have() -> dict:
    return {g["name"]: g["have"] for g in goals.listing(engine.value_now()["value"])}


def twice():
    return goals.doubled(goals.listing(engine.value_now()["value"]), goals.accounts())


def test_only_the_chosen_money_counts():
    accounts()
    for name, part, amount in (("all", "all", None), ("cash", "cash", None), ("titles", "titles", None), ("some", "amount", 250), ("too much", "amount", 9999)):
        goal(name, parts=[("tr", part, amount)])
    goal("two", parts=[("tr", "cash", None), ("g", "all", None)], saved=30)
    goal("gone", parts=[("tr", "cash", None), ("weg", "all", None)])
    assert have() == {"all": 600, "cash": 100, "titles": 500, "some": 250, "too much": 600, "two": 330, "gone": 100}


def test_same_money_for_two_goals_is_noticed():
    accounts()
    first = goal("A", parts=[("tr", "cash", None)])
    goal("B", parts=[("tr", "titles", None), ("g", "all", None)])
    assert twice() is None
    third = goal("C", parts=[("tr", "amount", 40)])
    assert twice()["amount"] == 40 and twice()["accounts"] == ["TR"]
    goals.remove(third)
    fourth = goal("D", source="depot")
    assert twice()["amount"] == 600 and first in twice()["goals"] and fourth in twice()["goals"]


def test_an_account_can_be_split():
    accounts()
    goal("A", parts=[("tr", "amount", 350)])
    goal("B", parts=[("tr", "amount", 250)])
    assert twice() is None


@pytest.mark.parametrize("wrong", [
    dict(steps=[{"amount": 900}]), dict(parts=[]), dict(parts=[("tr", "amount", None)]), dict(parts=[("tr", "all", None), ("tr", "cash", None)])])
def test_wrong_goals_are_refused(wrong):
    accounts()
    with pytest.raises(HTTPException):
        goal(**{"parts": [("tr", "all", None)]} | wrong)
    assert have() == {}


def test_steps_are_sorted_and_kept():
    goal(source="own", steps=[{"name": "Mit Koffern", "amount": 1500}, {"amount": 1200}])
    assert goals.listing(0)[0]["steps"] == [{"name": "", "amount": 1200}, {"name": "Mit Koffern", "amount": 1500}]


def test_history_goes_back_through_purchases_until_values_are_measured():
    own(qty=10, price=50, prev=50)
    trade("A", day(200), 4)
    trade("A", day(40), 6)
    closes("A", {day(300): 20, day(100): 30, day(20): 50})
    db.q("INSERT INTO account_days VALUES('tr',?,7,400)", day(10))
    goal(parts=[("tr", "all", None)])
    g = goals.view(engine.value_now()["value"])["goals"][0]
    values = {p["t"]: p["value"] for p in g["series"]}
    assert g["series"][0]["t"] > day(201) and values[day(60)] == 4 * 30 and values[day(30)] == 10 * 30
    assert values[day(8)] == 407 and g["series"][-1] == {"t": day(0), "value": g["have"]} and g["measured"] == day(10)


def test_own_amount_remembers_what_was_saved_when():
    one = goal(source="own", saved=100)
    db.q("UPDATE goal_saved SET day=?", day(20))
    actions.save_goal(one, actions.Goal(name="Motorrad", target=1000, source="own", saved=300))
    series = goals.view(0)["goals"][0]["series"]
    assert series[0] == {"t": day(20), "value": 100} and series[-1] == {"t": day(0), "value": 300}


def test_daily_snapshot_keeps_cash_and_titles_apart():
    accounts()
    engine._snapshot()
    assert tuple(db.one("SELECT account, cash, titles FROM account_days")) == ("tr", 100, 500)


def test_older_databases_get_the_new_columns(tmp_path):
    old = db.Store(tmp_path / "alt.db", "CREATE TABLE IF NOT EXISTS goals(id INTEGER PRIMARY KEY, name TEXT)", "00" * 32)
    old.q("INSERT INTO goals(name) VALUES('Rad')")
    for _ in range(2):
        old.add_columns("goals", db.GOAL_COLUMNS)
    assert tuple(old.one("SELECT name, steps, parts FROM goals")) == ("Rad", "[]", "[]")
    old.close()


def test_claude_does_not_see_bank_accounts_while_they_are_off():
    accounts()
    db.put("areas", [])
    goal("Depot", parts=[("tr", "all", None)])
    goal("Giro", parts=[("g", "all", None)])
    found = analysis._goals()
    assert [g["name"] for g in found["goals"]] == ["Depot"] and [a["id"] for a in found["accounts"]] == ["tr"]


def test_goals_move_to_another_app(tmp_path):
    accounts()
    one = goal(parts=[("tr", "cash", None)], steps=[{"amount": 1300}])
    goals.set_photo(one, CUT, True)
    data = json.loads(json.dumps(transfer.export(db.OWNER)))
    for table in ("accounts", "goals", "goal_saved", "goal_photos"):
        db.q(f"DELETE FROM {table}")
    column = data["tables"]["goals"]["columns"].index("parts")
    good, data["tables"]["goals"]["rows"][0][column] = data["tables"]["goals"]["rows"][0][column], '[{"account": "tr", "part": "amount", "amount": "viel"}]'
    with pytest.raises(transfer.ImportFailed):
        transfer.restore(data)
    data["tables"]["goals"]["rows"][0][column] = good
    transfer.restore(data)
    g = goals.listing(0)[0]
    assert g["have"] == 100 and g["steps"][0]["amount"] == 1300 and g["photo"]["cut"]


def test_whole_photo_stays_a_photo():
    kept = cutout.keep(photo())
    assert (kept["width"], kept["height"]) == (800, 600) and len(kept["image"]) > 100
    with pytest.raises(cutout.Unavailable, match="nicht verwenden"):
        cutout.keep(b"kein Bild")


def test_goal_photos_belong_to_one_person(monkeypatch):
    anna = Device("anna")
    anna.set_up("geheim")
    url = f"/goals/{anna('POST', '/goals', {'name': 'Reise', 'target': 900, 'source': 'own'})['id']}"
    monkeypatch.setattr(cutout, "ready", lambda: True)
    monkeypatch.setattr(cutout, "cut", lambda _: CUT)

    def send(to=url, **data):
        return anna.http.post(f"/api{to}/photo", files={"file": ("a.jpg", photo(), "image/jpeg")}, data=data, headers={"origin": config.ORIGIN})
    assert send().json()["cut"] is True and send(whole="true").json()["cut"] is False

    def nothing(_):
        raise cutout.Nothing("nichts")
    monkeypatch.setattr(cutout, "cut", nothing)
    assert send().json()["cut"] is False and anna("GET", url + "/photo")["image"].startswith("data:image/webp;base64,")
    assert send("/goals/99").status_code == 404
    Device("fremd")("GET", url + "/photo", status=401)
    anna("DELETE", url)
    anna("GET", url + "/photo", status=404)


def thing(price=1000, value=800, days=365, estimate=None) -> str:
    aid = assets.save(None, "Rad", "other", "", day(days), price)
    db.q("INSERT INTO asset_values VALUES(?,?,?,'own')", aid, day(0), value)
    if estimate:
        db.q("UPDATE assets SET estimate=? WHERE id=?", json.dumps(estimate), aid)
    return f"asset:{aid}"


def test_belongings_count_with_their_history():
    accounts()
    aid = thing()
    goal(parts=[(aid, "all", None), ("tr", "cash", None)])
    goal("B", parts=[(aid, "amount", 300)])
    goal("Depot", source="all")
    assert have() == {"Motorrad": 900, "B": 300, "Depot": 800}
    found = goals.view(engine.value_now()["value"])
    assert 100 + 800 < next(p["value"] for p in found["goals"][0]["series"] if p["t"] > day(200)) < 1100
    assert found["doubled"]["amount"] == 300 + 100


def test_loss_in_value_comes_from_the_estimate_or_from_the_past():
    guess = {"value": 1000, "low": 900, "high": 1200, "in_12_months": 850}
    for made, keeps, low in ((thing(estimate=guess), .85, .9), (thing(), .8, None), (thing(days=30), None, None)):
        found = next(a for a in goals.accounts() if a["id"] == made)
        assert (found["keeps"], found["low"]) == (keeps, low)


def test_deleted_belongings_leave_the_goal():
    accounts()
    aid = thing()
    goal(parts=[(aid, "all", None), ("tr", "cash", None)])
    assets.remove(int(aid[6:]))
    assert goals.listing(0)[0]["parts"] == [{"account": "tr", "part": "cash", "amount": None}]


def test_claude_does_not_see_belongings_while_they_are_off():
    accounts()
    goal("Rad", parts=[(thing(), "all", None)])
    db.put("areas", ["daily"])
    found = analysis._goals()
    assert found["goals"] == [] and {a["kind"] for a in found["accounts"]} == {"broker", "giro"}


def test_crypto_with_weekend_prices_does_not_push_out_shares():
    own(price=50, prev=50)
    own("B", "Bitcoin", "crypto", price=50, prev=50)
    closes("A", {day(n): 50 * (1.01 if n % 2 else 1) for n in range(300) if n % 7 < 5})
    closes("B", {day(n): 50 for n in range(300)})
    assert analysis.risk()["part_of_portfolio_covered"] == pytest.approx(1)


def test_return_comes_from_the_securities_unless_someone_chose_one():
    made = {rate: goal(f"Ziel {rate}", source="depot", rate=rate) for rate in (0, 5, 3)}
    own = goal("Eigene", source="depot", rate=5, auto=False)
    found = {g["id"]: g["auto"] for g in goals.listing(0)}
    assert found == {made[0]: True, made[5]: True, made[3]: False, own: False}


def test_accounts_say_what_to_expect_of_their_securities():
    accounts()
    found = next(a for a in goals.accounts() if a["id"] == "tr")["outlook"]
    assert found["titles"] and found["titles"][0]["years"] == 0 and found["swing"] > 0
