"""The meetings module's acceptance check (docs/PRODUCT_SPEC.md, Quality): a full 20-member
meeting through the API, and nothing posts before "haan".

A new group with twenty members: three fingerprints open the meeting, attendance with a late
member and one away whose money another member brings, each member's dues from the agenda,
every turn read back and confirmed one by one, group money in and out, the cash count with the
note counter, close, three fingerprints seal it, and "Hisaab jaanchiye" passes.
(The other half of the check, finishing within 30 minutes, needs a field trial.)
"""

import pytest
from fastapi.testclient import TestClient

from app.core.settings import Settings
from app.main import create_app
from tests.helpers import WITH_CONSENT, Bearers, start_meeting

NAMES = ("Asha", "Bimla", "Chanda", "Durga", "Geeta", "Hema", "Indu", "Jaya", "Kamla", "Lata", "Mala", "Neelam",
         "Pooja", "Rani", "Sarla", "Tara", "Usha", "Vimla", "Yamuna", "Zarina")
LOANS = {"Chanda": 4000, "Indu": 2500, "Mala": 6000, "Sarla": 1500}


@pytest.fixture
def c(fresh_db):
    with TestClient(create_app(Settings(database_url=fresh_db, dev_sign_in=True))) as client:
        yield client


def entries(c) -> int:
    return len(c.get("/api/ledger/entries").json())


def test_a_twenty_member_meeting_runs_through_the_api_and_nothing_posts_before_haan(c):
    assert c.post("/api/group", json={"name": "Ujala SHG", "savings_per_meeting": 100,
                                      "interest_rate_percent_per_month": 1}).status_code == 200
    ids = {}
    for name in NAMES:
        r = c.post("/api/members", json={**WITH_CONSENT, "name_roman": name, "savings_total": 2000,
                                         "loan_principal": LOANS.get(name, 0)})
        assert r.status_code == 200, r.text
        ids[name] = r.json()["id"]
    bearers = Bearers(c, {"president": "Asha", "secretary": "Bimla", "treasurer": "Chanda"})

    m = start_meeting(c, bearers, date="2026-12-05")
    assert (m["status"], m["verified"]) == ("open", True)
    marks = c.post(f"/api/meetings/{m['id']}/attendance/marks", json={"marks": [
        {"member_id": ids["Yamuna"], "present": True, "late": True, "reason": "khet se der hui"},
        {"member_id": ids["Zarina"], "present": False, "reason": "mayke gayi hain"}]})
    assert marks.status_code == 200, marks.text

    agenda = c.get(f"/api/meetings/{m['id']}/agenda").json()["items"]
    order = [i["member_id"] for i in agenda if i["kind"] == "dues"]
    dues = {i["member_id"]: i["dues"] for i in agenda if i["kind"] == "dues"}
    assert len(dues) == 20 and order[-1] == ids["Zarina"]                    # those here first, then those away

    collected = 0
    for name in NAMES:
        d = dues[ids[name]]
        paid_by = {"paid_by_member_id": ids["Durga"]} if name == "Zarina" else {}
        t = c.post(f"/api/meetings/{m['id']}/turns", json={"member_id": ids[name], **paid_by})
        assert t.status_code == 200, t.text
        before = entries(c)
        amounts = {"savings": d["savings"], "repayment": d["instalment"] + (500 if name == "Mala" else 0),
                   "fine": d["fines"]}
        rb = c.post(f"/api/turns/{t.json()['id']}/record", json=amounts)
        assert rb.status_code == 200, rb.text
        assert rb.json()["read_back"]["speak"].endswith("सही है?")
        assert entries(c) == before, f"{name}: posted before haan"
        done = c.post(f"/api/turns/{t.json()['id']}/confirm", json={"said": "haan"})
        assert done.status_code == 200, done.text
        assert entries(c) == before + 1
        collected += sum(amounts.values())

    rent = c.post(f"/api/meetings/{m['id']}/group-transactions",
                  json={"kind": "other_receipt", "amount": 200, "purpose": "tent ka kiraya"}).json()
    assert c.post(f"/api/group-transactions/{rent['id']}/confirm", json={"said": "haan"}).json()["status"] == "posted"
    tea = c.post(f"/api/meetings/{m['id']}/group-transactions",
                 json={"kind": "expense", "amount": 150, "purpose": "chai"}).json()
    tea = c.post(f"/api/group-transactions/{tea['id']}/confirm", json={"said": "haan"}).json()
    assert bearers.approve(tea["proposal_id"], "president", "secretary")["status"] == "executed"

    totals = c.get(f"/api/meetings/{m['id']}/totals").json()
    assert totals["collected"] == collected and len(totals["by_member"]) == 20
    assert totals["late"] == [ids["Yamuna"]] and totals["paid_by"] == {ids["Zarina"]: ids["Durga"]}
    expected = collected + 200 - 150
    assert totals["cash"]["in"] - totals["cash"]["out"] == expected

    notes = {"500": expected // 500, "100": expected % 500 // 100, "50": expected % 100 // 50,
             "coins": expected % 50}
    count = c.post(f"/api/meetings/{m['id']}/cash-count", json={"notes": notes}).json()
    assert (count["matches"], count["closed"]) == (True, True)
    seal = c.post(f"/api/meetings/{m['id']}/seal").json()
    assert seal["payload"]["collected"] == collected
    assert bearers.approve(seal["id"])["status"] == "executed"

    check = c.get("/api/books/check").json()
    assert (check["ok"], check["seals"]) == (True, 1)
    members = {x["id"]: x for x in c.get("/api/group").json()["members"]}
    assert members[ids["Mala"]]["loan_principal"] == 6000 - 500
    assert all(members[ids[n]]["savings_total"] == 2100 for n in NAMES)
