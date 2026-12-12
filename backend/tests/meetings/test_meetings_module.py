"""The meetings module's functions through the API: the calendar, opening rules, attendance with
reasons, dues and the agenda, turns (one per device, paid through another member, corrected
after "haan"), group transactions, close with closing balances, and practice meetings.

Every test keeps the module's promise: nothing posts to the books before "haan".
"""

import pytest
from fastapi.testclient import TestClient

from app.core.settings import Settings
from app.main import create_app
from tests.helpers import Bearers, member_ids, start_meeting


@pytest.fixture
def c(fresh_db):
    with TestClient(create_app(Settings(database_url=fresh_db, dev_sign_in=True, seed_on_start=True))) as client:
        client.bearers = Bearers(client)          # Sunita, Kamla and Rekha
        client.ids = member_ids(client)
        client.group_id = client.get("/api/group").json()["id"]
        yield client


def error(r) -> str:
    return r.json()["error"]["code"]


def entries(c) -> int:
    return len(c.get("/api/ledger/entries").json())


def set_rules(c, **rules) -> None:
    r = c.post(f"/api/groups/{c.group_id}/bylaws",
               json={"rules": {"compulsory_savings": 100, "loan_interest_percent_per_month": 1, **rules},
                     "effective_from": "2026-01-01", "resolution": "Baithak mein tay hua"})
    assert r.status_code == 200, r.text


def turn(c, meeting_id: str, name: str, *, paid_by: str | None = None, expect: int = 200) -> dict:
    body = {"member_id": c.ids[name]} | ({"paid_by_member_id": c.ids[paid_by]} if paid_by else {})
    r = c.post(f"/api/meetings/{meeting_id}/turns", json=body)
    assert r.status_code == expect, r.text
    return r.json()


def pay(c, meeting_id: str, name: str, **amounts) -> dict:
    t = turn(c, meeting_id, name)
    assert c.post(f"/api/turns/{t['id']}/record", json=amounts).status_code == 200
    done = c.post(f"/api/turns/{t['id']}/confirm", json={"said": "haan"})
    assert done.status_code == 200, done.text
    return t


def close(c, meeting_id: str) -> dict:
    expected = c.get(f"/api/meetings/{meeting_id}/summary").json()["expected_cash"]
    r = c.post(f"/api/meetings/{meeting_id}/cash-count", json={"counted": expected})
    assert r.status_code == 200 and r.json()["closed"], r.text
    return r.json()


# ---- open_meeting, plan_meetings ---------------------------------------------------------------

def test_a_meeting_cannot_be_dated_ahead_or_before_the_last_one(c):
    future = c.post("/api/meetings", json={"date": "2027-01-05"})
    assert future.status_code == 422 and error(future) == "meeting_future"
    m = start_meeting(c, c.bearers, date="2026-12-01")
    earlier = c.post("/api/meetings", json={"date": "2026-11-01", "start_new": True})
    assert earlier.status_code == 409 and error(earlier) == "meeting_before_last"
    assert c.get(f"/api/meetings/{m['id']}").json()["status"] == "open"      # refused: nothing changed
    again = c.post("/api/meetings", json={"date": "2026-12-05", "start_new": True}).json()
    assert (again["number"], again["status"]) == (2, "opening")


def test_the_calendar_shows_planned_held_and_missed_meetings(c):
    set_rules(c, meeting_day="5")
    first = start_meeting(c, c.bearers, date="2026-10-05")
    close(c, first["id"])
    plan = c.get("/api/meetings/plan", params={"start": "2026-10-01", "end": "2027-01-31"}).json()
    assert [(p["date"], p["status"]) for p in plan] == [
        ("2026-10-05", "held"), ("2026-11-05", "missed"), ("2026-12-05", "missed"), ("2027-01-05", "upcoming")]
    assert plan[0]["meeting_id"] == first["id"]
    too_long = c.get("/api/meetings/plan", params={"start": "2026-01-01", "end": "2027-06-01"})
    assert too_long.status_code == 422 and error(too_long) == "plan_range"


# ---- mark_attendance, dues_of, build_agenda ----------------------------------------------------

def test_attendance_reasons_feed_fines_and_arrears_into_the_next_meetings_dues(c):
    set_rules(c, late_fine=10, absence_fine=20)
    m1 = start_meeting(c, c.bearers, date="2026-11-05")["id"]
    bad = c.post(f"/api/meetings/{m1}/attendance/marks",
                 json={"marks": [{"member_id": c.ids["Gita"], "present": False, "late": True}]})
    assert bad.status_code == 422 and error(bad) == "late_but_absent"
    marks = c.post(f"/api/meetings/{m1}/attendance/marks", json={"marks": [
        {"member_id": c.ids["Anita"], "present": True, "late": True, "reason": "bus  der se aayi"},
        {"member_id": c.ids["Gita"], "present": False, "reason": "beemar hain"}]}).json()
    assert [(m["present"], m["late"], m["reason"]) for m in marks] == [(True, True, "bus der se aayi"),
                                                                     (False, False, "beemar hain")]

    anita = c.get(f"/api/meetings/{m1}/dues/{c.ids['Anita']}").json()
    assert (anita["savings"], anita["fines"], anita["instalment"], anita["arrears"], anita["total"]) == (100, 10, 0, 0, 110)
    assert anita["line"]["speak"] == "अनीता जी, बचत सौ रुपये, जुर्माना दस रुपये, कुल एक सौ दस रुपये।"
    sunita = c.get(f"/api/meetings/{m1}/dues/{c.ids['Sunita']}").json()
    assert (sunita["interest"], sunita["instalment"], sunita["total"]) == (50, 50, 150)   # 1% of her ₹5,000 loan

    pay(c, m1, "Anita", savings=100)
    pay(c, m1, "Sunita", savings=100, repayment=50)
    paid_here = c.post(f"/api/meetings/{m1}/attendance/marks",
                       json={"marks": [{"member_id": c.ids["Anita"], "present": False}]})
    assert paid_here.status_code == 409 and error(paid_here) == "paid_here"
    assert c.get(f"/api/meetings/{m1}/dues/{c.ids['Sunita']}").json()["left"] == 0
    close(c, m1)

    m2 = start_meeting(c, c.bearers, date="2026-12-05")["id"]
    dues = {name: c.get(f"/api/meetings/{m2}/dues/{c.ids[name]}").json()["arrears"]
            for name in ("Anita", "Gita", "Rekha", "Sunita")}
    assert dues == {"Anita": 10, "Gita": 120, "Rekha": 100, "Sunita": 0}

    agenda = c.get(f"/api/meetings/{m2}/agenda").json()["items"]
    kinds = [i["kind"] for i in agenda]
    assert kinds[:10] == ["dues"] * 10 and set(kinds[10:]) == {"reminder"}
    reminders = [i["line"]["show"] for i in agenda if i["kind"] == "reminder"]
    assert any("muhar nahi lagi" in r for r in reminders)          # meeting 1 closed but not sealed
    assert any(r.startswith("Agli baithak") for r in reminders)


# ---- start_turn, record_turn, confirm_turn, correct_turn ---------------------------------------

def test_nothing_posts_before_haan_and_one_turn_is_active_per_device(c):
    m = start_meeting(c, c.bearers, date="2026-12-01")["id"]
    before = entries(c)
    t = turn(c, m, "Anita")
    assert t["dues"]["line"]["show"].startswith("Anita ji, bachat")
    rb = c.post(f"/api/turns/{t['id']}/record", json={"savings": 100}).json()
    assert rb["turn_id"] == t["id"] and rb["read_back"]["speak"].endswith("सही है?")
    assert entries(c) == before                                       # read back, not saved
    no = c.post(f"/api/turns/{t['id']}/confirm", json={"said": "nahi"})
    assert no.status_code == 409 and error(no) == "said_no"
    unclear = c.post(f"/api/turns/{t['id']}/confirm", json={"said": "pata nahi"})
    assert unclear.status_code == 422 and error(unclear) == "say_again"
    assert entries(c) == before
    assert c.post(f"/api/turns/{t['id']}/confirm", json={"said": "haan ji"}).status_code == 200
    assert entries(c) == before + 1

    meena = turn(c, m, "Meena")
    c.post(f"/api/turns/{meena['id']}/record", json={"savings": 200})
    turn(c, m, "Kiran")                                              # the next member on the same phone
    assert c.get(f"/api/turns/{meena['id']}").json()["status"] == "left"
    late = c.post(f"/api/turns/{meena['id']}/confirm", json={"said": "haan"})
    assert late.status_code == 409 and error(late) == "turn_not_active"
    assert c.get(f"/api/meetings/{m}/totals").json()["by_member"] == {c.ids["Anita"]: 100}


def test_an_absent_member_pays_through_another_member(c):
    m = start_meeting(c, c.bearers, date="2026-12-01")["id"]
    c.post(f"/api/meetings/{m}/attendance/marks", json={"marks": [{"member_id": c.ids["Gita"], "present": False}]})
    turn(c, m, "Gita", expect=409)
    t = turn(c, m, "Gita", paid_by="Anita")
    rb = c.post(f"/api/turns/{t['id']}/record", json={"savings": 100}).json()
    assert rb["read_back"]["speak"].startswith("अनीता जी के हाथ। गीता जी,")
    c.post(f"/api/turns/{t['id']}/confirm", json={"said": "haan"})
    marks = {a["member_id"]: a for a in c.get(f"/api/meetings/{m}/attendance").json()}
    assert (marks[c.ids["Gita"]]["present"], marks[c.ids["Gita"]]["paid_by_member_id"]) == (False, c.ids["Anita"])
    assert c.get(f"/api/meetings/{m}/totals").json()["paid_by"] == {c.ids["Gita"]: c.ids["Anita"]}
    c.post(f"/api/meetings/{m}/attendance/marks", json={"marks": [{"member_id": c.ids["Kiran"], "present": False}]})
    away = turn(c, m, "Savitri", paid_by="Kiran", expect=409)
    assert away["error"]["code"] == "payer_absent"


def test_a_turn_is_corrected_after_haan_only_through_two_office_bearers(c):
    m = start_meeting(c, c.bearers, date="2026-12-01")["id"]
    t = pay(c, m, "Anita", savings=100)
    same = c.post(f"/api/turns/{t['id']}/correct", json={"field": "savings", "amount": 100, "reason": "x"})
    assert same.status_code == 422 and error(same) == "correct_same"
    silent = c.post(f"/api/turns/{t['id']}/correct", json={"field": "savings", "amount": 150})
    assert silent.status_code == 422 and error(silent) == "reason_needed"
    asked = c.post(f"/api/turns/{t['id']}/correct",
                   json={"field": "savings", "amount": 150, "reason": "galat sun liya"}).json()["proposal"]
    assert (asked["kind"], asked["required_count"]) == ("correction", 2)
    assert asked["read_back"]["show"].startswith("Anita ji ki ₹100 ki entry badal kar ₹150 karen?")
    agenda = c.get(f"/api/meetings/{m}/agenda").json()["items"]
    assert [i["proposal_id"] for i in agenda if i["kind"] == "request"] == [asked["id"]]
    assert c.get(f"/api/meetings/{m}/totals").json()["by_member"] == {c.ids["Anita"]: 100}   # not yet

    done = c.bearers.approve(asked["id"], "president", "secretary")
    assert done["status"] == "executed"
    assert c.get(f"/api/meetings/{m}/totals").json()["by_member"] == {c.ids["Anita"]: 150}
    anita = next(x for x in c.get("/api/group").json()["members"] if x["id"] == c.ids["Anita"])
    assert anita["savings_total"] == 2550
    close(c, m)
    seal = c.post(f"/api/meetings/{m}/seal").json()
    c.bearers.approve(seal["id"])
    assert c.get("/api/books/check").json()["ok"] is True


# ---- add_group_transaction, close_meeting, meeting_summary, seal ------------------------------

def test_group_money_in_posts_on_haan_and_money_out_waits_for_the_office_bearers(c):
    m = start_meeting(c, c.bearers, date="2026-12-01")["id"]
    before = entries(c)
    nameless = c.post(f"/api/meetings/{m}/group-transactions", json={"kind": "grant", "amount": 5000})
    assert nameless.status_code == 422 and error(nameless) == "purpose_needed"
    grant = c.post(f"/api/meetings/{m}/group-transactions",
                   json={"kind": "grant", "amount": 5000, "purpose": "Revolving fund", "institution": "SRLM"}).json()
    assert grant["status"] == "pending" and grant["read_back"]["show"] == "Samooh ko ₹5,000 mile: Revolving fund. Sahi hai?"
    assert entries(c) == before
    grant = c.post(f"/api/group-transactions/{grant['id']}/confirm", json={"said": "haan"}).json()
    assert grant["status"] == "posted" and entries(c) == before + 1

    no_loan = c.post(f"/api/meetings/{m}/group-transactions",
                     json={"kind": "vo_repayment", "amount": 1000, "interest": 100, "institution": "VO"})
    assert no_loan.status_code == 409 and error(no_loan) == "no_group_loan"
    too_much = c.post(f"/api/meetings/{m}/group-transactions",
                      json={"kind": "expense", "amount": 50000, "purpose": "kuch"})
    assert too_much.status_code == 409 and error(too_much) == "not_enough"

    expense = c.post(f"/api/meetings/{m}/group-transactions",
                     json={"kind": "expense", "amount": 300, "purpose": "register aur pen"}).json()
    expense = c.post(f"/api/group-transactions/{expense['id']}/confirm", json={"said": "haan"}).json()
    assert expense["status"] == "proposed" and entries(c) == before + 1
    deposit = c.post(f"/api/meetings/{m}/group-transactions", json={"kind": "bank_deposit", "amount": 4000}).json()
    deposit = c.post(f"/api/group-transactions/{deposit['id']}/confirm", json={"said": "haan"}).json()
    dropped = c.post(f"/api/meetings/{m}/group-transactions",
                     json={"kind": "other_receipt", "amount": 50, "purpose": "byaaj"}).json()
    c.post(f"/api/group-transactions/{dropped['id']}/confirm", json={"said": "nahi"})
    forgotten = c.post(f"/api/meetings/{m}/group-transactions",
                       json={"kind": "other_receipt", "amount": 70, "purpose": "kiraya"}).json()

    # 5,000 in, 300 out for the expense, 4,000 to the bank: 700 should be in the box.
    waiting = c.post(f"/api/meetings/{m}/cash-count", json={"counted": 5000}).json()
    assert (waiting["closed"], waiting["waiting_proposals"]) == (False, 2)
    for p in (expense["proposal_id"], deposit["proposal_id"]):
        assert c.bearers.approve(p, "president", "secretary")["status"] == "executed"
    closed = c.post(f"/api/meetings/{m}/cash-count", json={"counted": 700}).json()
    assert closed["closed"] is True and closed["expected"] == 700

    rows = {g["id"]: g["status"] for g in c.get(f"/api/meetings/{m}/group-transactions").json()}
    assert rows == {grant["id"]: "posted", expense["id"]: "posted", deposit["id"]: "posted",
                    dropped["id"]: "cancelled", forgotten["id"]: "cancelled"}
    totals = c.get(f"/api/meetings/{m}/totals").json()
    assert totals["cash"] == {"in": 5000, "out": 4300} and totals["bank"] == {"in": 4000, "out": 0}
    assert sorted(g["kind"] for g in totals["group_transactions"]) == ["bank_deposit", "expense", "grant"]
    meeting = c.get(f"/api/meetings/{m}").json()
    assert (meeting["closing_cash"], meeting["closing_bank"]) == (8000 + 700, 4000)   # the demo's ₹8,000 fund
    seal = c.post(f"/api/meetings/{m}/seal").json()
    assert seal["payload"]["bank"] == {"in": 4000, "out": 0}
    c.bearers.approve(seal["id"])
    assert c.get("/api/books/check").json()["ok"] is True


def test_close_is_refused_until_the_cash_is_counted(c):
    m = start_meeting(c, c.bearers, date="2026-12-01")["id"]
    pay(c, m, "Anita", savings=100)
    early = c.post(f"/api/meetings/{m}/close")
    assert early.status_code == 409 and error(early) == "cash_unexplained"
    c.post(f"/api/meetings/{m}/cash-count", json={"counted": 90})           # short, no reason yet
    out = c.post(f"/api/meetings/{m}/cash-count", json={"counted": 90, "reason": "das rupaye ka sikka kho gaya"})
    assert out.json()["closed"] is True
    again = c.post(f"/api/meetings/{m}/close")
    assert again.status_code == 409 and error(again) == "meeting_closed"


# ---- start_practice_meeting ---------------------------------------------------------------------

def test_a_practice_meeting_never_reaches_the_books(c):
    before = entries(c)
    pm = c.post("/api/practice-meetings").json()
    assert pm["line"]["show"].startswith("Abhyaas baithak shuru")
    said = c.post(f"/api/practice-meetings/{pm['id']}/turns", json={"member_id": c.ids["Anita"], "savings": 100}).json()
    assert said["line"]["speak"].startswith("अभ्यास: अनीता जी, बचत")
    c.post(f"/api/practice-meetings/{pm['id']}/confirm", json={"said": "nahi"})
    assert c.get(f"/api/practice-meetings/{pm['id']}").json()["turns"] == 0
    c.post(f"/api/practice-meetings/{pm['id']}/turns", json={"member_id": c.ids["Anita"], "savings": 100})
    done = c.post(f"/api/practice-meetings/{pm['id']}/confirm", json={"said": "haan"}).json()
    assert (done["turns"], done["collected"], done["members"][c.ids["Anita"]]["savings"]) == (1, 100, 2500)

    assert entries(c) == before
    assert c.get("/api/meetings").json() == []
    real = next(x for x in c.get("/api/group").json()["members"] if x["id"] == c.ids["Anita"])
    assert real["savings_total"] == 2400
    c.post(f"/api/practice-meetings/{pm['id']}/end")
    ended = c.post(f"/api/practice-meetings/{pm['id']}/turns", json={"member_id": c.ids["Anita"], "savings": 100})
    assert ended.status_code == 409 and error(ended) == "practice_ended"
