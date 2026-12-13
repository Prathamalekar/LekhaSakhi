"""A meeting the stage-2 way: three fingerprints open it, turns post to the books, the treasurer's
note count closes it, three fingerprints seal it, and "Hisaab jaanchiye" passes.

Quality rows: nothing counts before the opening quorum; two can open only with a reason; a cash
difference needs its reason; a meeting cannot close while a proposal waits; a seal covers
exactly what was signed; after the first seal, opening balances are refused.
"""

import pytest
from fastapi.testclient import TestClient

from app.core.settings import Settings
from app.main import create_app
from tests.helpers import WITH_CONSENT, Bearers, member_ids, start_meeting


@pytest.fixture
def c(fresh_db):
    with TestClient(create_app(Settings(database_url=fresh_db, dev_sign_in=True, seed_on_start=True))) as client:
        client.bearers = Bearers(client)
        client.ids = member_ids(client)
        yield client


def error(r) -> str:
    return r.json()["error"]["code"]


def pay(c, meeting_id: str, name: str, savings: int = 100) -> dict:
    tx = c.post("/api/transactions", json={"meeting_id": meeting_id, "member_id": c.ids[name], "savings": savings})
    assert tx.status_code == 200, tx.text
    done = c.post(f"/api/transactions/{tx.json()['id']}/confirm")
    assert done.status_code == 200, done.text
    return done.json()


def meeting(c, meeting_id: str) -> dict:
    return c.get(f"/api/meetings/{meeting_id}").json()


def test_a_full_meeting_runs_with_three_fingerprints_and_the_books_check_passes(c):
    m = c.post("/api/meetings", json={}).json()
    assert (m["status"], m["number"], m["verified"]) == ("opening", 1, False)

    # Nothing counts before the opening quorum.
    r = c.post("/api/transactions", json={"meeting_id": m["id"], "member_id": c.ids["Anita"], "savings": 100})
    assert r.status_code == 409 and error(r) == "meeting_not_opened"
    opening = c.get(f"/api/proposals/{m['opening_proposal_id']}").json()
    assert (opening["kind"], opening["required_count"]) == ("meeting_open", 3)
    assert opening["read_back"]["speak"].endswith("की बैठक नंबर एक शुरू करें।") and "2026" not in opening["read_back"]["speak"]

    c.bearers.approve(m["opening_proposal_id"], "president", "secretary")
    assert meeting(c, m["id"])["status"] == "opening"
    c.bearers.approve(m["opening_proposal_id"], "treasurer")
    m = meeting(c, m["id"])
    assert (m["status"], m["verified"], m["opening_proposal_id"]) == ("open", True, None)
    assert set(m["present_member_ids"]) == {c.ids[n] for n in ("Sunita", "Kamla", "Rekha")}

    pay(c, m["id"], "Anita", 100)
    pay(c, m["id"], "Meena", 200)
    summary = c.get(f"/api/meetings/{m['id']}/summary").json()
    assert summary["expected_cash"] == 300
    assert {s["name_roman"]: s["status"] for s in summary["members"]}["Pushpa"] == "waiting"   # not marked: here

    # The note counter: one 200, one 50, two 20s and 10 rupees in coins.
    count = c.post(f"/api/meetings/{m['id']}/cash-count",
                   json={"notes": {"200": 1, "50": 1, "20": 2, "coins": 10}}).json()
    assert (count["matches"], count["counted"], count["closed"]) == (True, 300, True)
    assert count["line"]["speak"] == "हिसाब मिल गया।"
    late = c.post("/api/transactions", json={"meeting_id": m["id"], "member_id": c.ids["Anita"], "savings": 100})
    assert late.status_code == 409 and error(late) == "meeting_closed"

    seal = c.post(f"/api/meetings/{m['id']}/seal").json()
    assert (seal["kind"], seal["required_count"]) == ("meeting_seal", 3)
    assert (seal["payload"]["collected"], seal["payload"]["counted_cash"], seal["payload"]["verified"]) == (300, 300, True)
    assert seal["payload"]["by_member"] == {c.ids["Anita"]: 100, c.ids["Meena"]: 200}
    assert c.post(f"/api/meetings/{m['id']}/seal").json()["id"] == seal["id"]     # asking again: the same seal
    assert meeting(c, m["id"])["seal_proposal_id"] == seal["id"]
    done = c.bearers.approve(seal["id"])
    assert done["status"] == "executed" and done["result"]["seq"] == 1
    assert meeting(c, m["id"])["status"] == "sealed"

    check = c.get("/api/books/check").json()
    assert (check["ok"], check["seals"], check["problem"]) == (True, 1, None)
    assert check["line"]["speak"].startswith("हिसाब सही है।")
    listed = c.get("/api/meetings").json()[0]
    assert (listed["number"], listed["status"], listed["verified"], listed["confirmed_total"]) == (1, "sealed", True, 300)

    # After the first seal, balances from before the app cannot be slipped in.
    late_opening = c.post("/api/members", json={**WITH_CONSENT, "name_roman": "Gauri", "savings_total": 500})
    assert late_opening.status_code == 409 and error(late_opening) == "books_sealed"
    assert c.post("/api/members", json={**WITH_CONSENT, "name_roman": "Gauri"}).status_code == 200     # a new member, no money


def test_a_demonstration_can_open_with_one_thumb_and_nothing_else_changes(fresh_db):
    settings = Settings(database_url=fresh_db, dev_sign_in=True, seed_on_start=True, meeting_open_signatures=1)
    with TestClient(create_app(settings)) as c:
        c.bearers = Bearers(c)
        m = c.post("/api/meetings", json={}).json()
        assert c.get(f"/api/proposals/{m['opening_proposal_id']}").json()["required_count"] == 1
        why = c.get(f"/api/proposals/{m['opening_proposal_id']}/why").json()["speak"]
        assert "प्रदर्शन के लिए अभी एक पदाधिकारी" in why        # "kyun?" never says three when one is asked
        c.bearers.approve(m["opening_proposal_id"], "president")
        assert meeting(c, m["id"])["status"] == "open"


def test_two_office_bearers_open_it_only_with_a_spoken_reason(c):
    m = c.post("/api/meetings", json={}).json()
    c.bearers.sign(m["opening_proposal_id"], "president")
    one = c.post(f"/api/meetings/{m['id']}/open-with-reason", json={"reason": "Rekha ji bimaar hain"})
    assert one.status_code == 409 and error(one) == "too_few"
    c.bearers.sign(m["opening_proposal_id"], "secretary")
    blank = c.post(f"/api/meetings/{m['id']}/open-with-reason", json={"reason": "   "})
    assert blank.status_code == 422 and error(blank) == "reason_needed"

    opened = c.post(f"/api/meetings/{m['id']}/open-with-reason", json={"reason": "  Rekha ji   bimaar hain "}).json()
    assert (opened["status"], opened["verified"], opened["opening_reason"]) == ("open", False, "Rekha ji bimaar hain")
    assert c.get(f"/api/proposals/{m['opening_proposal_id']}").json()["status"] == "cancelled"
    assert c.get("/api/meetings").json()[0]["verified"] is False
    again = c.post(f"/api/meetings/{m['id']}/open-with-reason", json={"reason": "phir se"})
    assert again.status_code == 409 and error(again) == "not_opening"


def test_a_cash_difference_needs_its_reason_before_the_meeting_closes(c):
    m = start_meeting(c, c.bearers)
    pay(c, m["id"], "Anita", 100)

    short = c.post(f"/api/meetings/{m['id']}/cash-count", json={"counted": 90}).json()
    assert (short["matches"], short["difference"], short["explained"], short["closed"]) == (False, 10, False, False)
    assert short["line"]["speak"] == "सौ होना चाहिए, आपने नब्बे बताया। अंतर दस रुपये।"
    not_closed = c.post(f"/api/meetings/{m['id']}/seal")
    assert not_closed.status_code == 409 and error(not_closed) == "not_closed"

    mismatch = c.post(f"/api/meetings/{m['id']}/cash-count", json={"counted": 100, "notes": {"50": 1, "20": 2}})
    assert mismatch.status_code == 422 and error(mismatch) == "count_mismatch"
    assert c.post(f"/api/meetings/{m['id']}/cash-count", json={"notes": {"2000": 1}}).status_code == 422
    assert c.post(f"/api/meetings/{m['id']}/cash-count", json={}).status_code == 422

    explained = c.post(f"/api/meetings/{m['id']}/cash-count",
                       json={"notes": {"50": 1, "20": 2}, "reason": "das rupaye ka sikka gir gaya"}).json()
    assert (explained["explained"], explained["closed"]) == (True, True)
    assert explained["line"]["show"] == "₹10 ke antar ka kaaran likh liya."
    closed = meeting(c, m["id"])
    assert (closed["status"], closed["counted_cash"], closed["cash_reason"]) == ("closed", 90, "das rupaye ka sikka gir gaya")
    seal = c.post(f"/api/meetings/{m['id']}/seal").json()
    assert seal["payload"]["cash_reason"] == "das rupaye ka sikka gir gaya"


def test_a_meeting_cannot_close_while_a_proposal_waits(c):
    m = start_meeting(c, c.bearers)
    c.put(f"/api/meetings/{m['id']}/attendance", json={"present_member_ids": list(c.ids.values())})
    asked = c.post("/api/assistant/ask", json={"question": "अनिता को पाँच सौ का लोन दो"}).json()
    pid = asked["pending_action"]["id"]
    c.post(f"/api/assistant/actions/{pid}/answer", json={"decision": "yes"})

    waiting = c.post(f"/api/meetings/{m['id']}/cash-count", json={"counted": 0}).json()
    assert (waiting["matches"], waiting["closed"], waiting["waiting_proposals"]) == (True, False, 1)
    assert waiting["line"]["show"].startswith("Nakad gin liya. Kuch prastaav")
    assert meeting(c, m["id"])["waiting_proposals"] == 1

    assert c.bearers.approve(pid, "president", "secretary")["status"] == "executed"
    # The loan was paid out from the cash box: nothing from this meeting is left to count.
    done = c.post(f"/api/meetings/{m['id']}/cash-count", json={"counted": 0}).json()
    assert (done["expected"], done["closed"]) == (0, True)


def test_a_new_meeting_moves_the_books_so_an_old_seal_must_be_asked_again(c):
    first = start_meeting(c, c.bearers)
    pay(c, first["id"], "Anita", 100)
    c.post(f"/api/meetings/{first['id']}/cash-count", json={"counted": 100})
    old_seal = c.post(f"/api/meetings/{first['id']}/seal").json()

    second = start_meeting(c, c.bearers)
    assert second["number"] == 2
    pay(c, second["id"], "Meena", 100)
    failed = c.bearers.approve(old_seal["id"])
    assert failed["status"] == "failed" and failed["result"]["reason_show"].startswith("Muhar ke baad")
    assert meeting(c, first["id"])["status"] == "closed"

    fresh = c.post(f"/api/meetings/{first['id']}/seal").json()
    assert fresh["id"] != old_seal["id"]
    assert c.bearers.approve(fresh["id"])["status"] == "executed"
    assert c.get("/api/books/check").json()["ok"] is True


def test_a_wrong_entry_is_corrected_by_two_office_bearers(c):
    m = start_meeting(c, c.bearers)
    before = c.get("/api/group").json()
    pay(c, m["id"], "Anita", 1000)
    turn = next(e for e in c.get("/api/ledger/entries").json() if e["kind"] == "turn")
    assert (turn["amount"], turn["member_id"], turn["reversed_by"]) == (1000, c.ids["Anita"], None)

    p = c.post("/api/corrections", json={"entry_id": turn["id"], "reason": "sau tha, hazaar likh gaya"}).json()
    assert (p["kind"], p["required_count"], p["for_member_id"]) == ("correction", 2, c.ids["Anita"])
    assert c.bearers.approve(p["id"], "president", "secretary")["status"] == "executed"

    after = c.get("/api/group").json()
    savings = {m["name_roman"]: m["savings_total"] for m in after["members"]}
    assert savings["Anita"] == {m["name_roman"]: m["savings_total"] for m in before["members"]}["Anita"]
    entries = c.get("/api/ledger/entries").json()
    assert entries[0]["kind"] == "reversal"
    assert next(e for e in entries if e["id"] == turn["id"])["reversed_by"] == entries[0]["id"]
    statuses = {s["name_roman"]: s["status"] for s in c.get(f"/api/meetings/{m['id']}/summary").json()["members"]}
    assert statuses["Anita"] == "waiting"                     # her turn no longer counts: she can pay again
    pay(c, m["id"], "Anita", 100)
    assert c.get(f"/api/meetings/{m['id']}/summary").json()["expected_cash"] == 100

    twice = c.post("/api/corrections", json={"entry_id": entries[0]["id"], "reason": "phir se"})
    assert twice.status_code == 409 and error(twice) == "cannot_reverse"
