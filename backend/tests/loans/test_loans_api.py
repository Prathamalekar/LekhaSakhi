"""The loans routes on the demo group: a request read back and decided, paid out only after two
office bearers sign, then a real meeting turn that pays by her schedule; and a VO loan."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.settings import Settings
from app.core.time import today
from app.main import create_app
from tests.helpers import OFFICE_BEARERS, bearers_of, start_meeting
from tests.test_api_flow import _members


@pytest.fixture
def client(fresh_db):
    with TestClient(create_app(Settings(database_url=fresh_db, dev_sign_in=True, seed_on_start=True))) as c:
        yield c


def _ok(r):
    assert r.status_code == 200, r.text
    return r.json()


def test_a_loan_from_request_to_a_turn_by_its_schedule(client):
    meeting = start_meeting(client)
    members = _members(client)
    name, her = next((n, m) for n, m in members.items()
                     if m["loan_principal"] == 0 and n not in OFFICE_BEARERS.values())

    asked = _ok(client.post("/api/loans/requests", json={"member_id": her["id"], "amount": 6000, "period_months": 6,
                                                         "purpose": "silai machine", "utterance": "chhe hazaar"}))
    assert asked["request"]["status"] == "draft" and "सही है?" in asked["line"]["speak"]
    request_id = asked["request"]["id"]
    assert _ok(client.post(f"/api/loans/requests/{request_id}/answer", json={"said": "haan"}))["status"] == "requested"
    appraisal = _ok(client.post(f"/api/loans/requests/{request_id}/appraise"))
    assert {c["key"] for c in appraisal["checks"]} >= {"fund", "bylaw_limit", "overdue", "repayment_capacity"}
    decided = _ok(client.post(f"/api/loans/requests/{request_id}/decision",
                              json={"meeting_id": meeting["id"], "decision": "approved", "yes": 8, "no": 1}))
    assert "मंज़ूर" in decided["line"]["speak"]
    assert client.get("/api/loans/credit-plan").json()["total"] == 6000

    p = _ok(client.post(f"/api/loans/requests/{request_id}/disbursement", json={"meeting_id": meeting["id"]}))
    assert p["kind"] == "loan" and client.get("/api/loans").json() == []        # nothing paid before approval
    bearers_of(client).approve(p["id"], "president", "secretary")
    assert _ok(client.post(f"/api/proposals/{p['id']}/execute"))["status"] == "executed"
    loan = client.get("/api/loans", params={"member_id": her["id"]}).json()[0]
    assert (loan["amount"], loan["outstanding"], loan["status"]) == (6000, 6000, "active")
    detail = _ok(client.get(f"/api/loans/{loan['id']}"))
    first = detail["schedules"][0]["instalments"][0]
    assert first["principal"] == 1000 and len(detail["schedules"][0]["instalments"]) == 6

    # Nothing is due on the day it is paid out: her kisht today all goes to principal, paid ahead.
    tx = _ok(client.post("/api/transactions", json={"meeting_id": meeting["id"], "member_id": her["id"],
                                                    "savings": 100, "repayment": 500}))
    assert (tx["split"]["interest"], tx["split"]["principal"]) == (0, 500)
    _ok(client.post(f"/api/transactions/{tx['id']}/confirm"))
    current = _ok(client.get(f"/api/loans/{loan['id']}"))["current"]
    assert current[0]["paid_principal"] == 500 and _members(client)[name]["loan_principal"] == 5500

    later = (today() + timedelta(days=70)).isoformat()
    late = _ok(client.get(f"/api/loans/{loan['id']}/overdue", params={"day": later}))
    assert late["amount"] > 0 and late["bucket"] in ("1_30", "31_90")
    split = _ok(client.get(f"/api/loans/{loan['id']}/split", params={"amount": 50, "day": later}))
    assert (split["interest"], split["principal"]) == (50, 0)          # the oldest instalment's interest first
    r = client.post(f"/api/loans/{loan['id']}/close")
    assert r.status_code == 409 and r.json()["error"]["code"] == "loan_not_repaid" and r.json()["error"]["speak"]
    p = _ok(client.post(f"/api/loans/{loan['id']}/reschedule", json={"months": 10, "reason": "beemari"}))
    assert p["kind"] == "loan_reschedule" and p["read_back"]["speak"]
    p = _ok(client.post(f"/api/loans/{loan['id']}/write-off", json={"meeting_id": meeting["id"], "resolution": "x"}))
    assert p["kind"] == "loan_write_off" and p["required_count"] == 3

    assert {x["product"] for x in client.get("/api/loans/products").json()} == {"internal"}
    preview = _ok(client.post("/api/loans/schedule-preview", json={"amount": 1000, "months": 3,
                                                                  "rate_percent_per_month": 1,
                                                                  "starts_on": today().isoformat()}))
    assert preview["principal"] == 1000 and preview["total"] == 1000 + preview["interest"]


def test_a_vo_loan_comes_in_after_haan_and_goes_back_by_proposal(client):
    meeting = start_meeting(client)
    made = _ok(client.post("/api/group-loans", json={
        "meeting_id": meeting["id"], "institution": "VO", "loan_type": "cif", "amount": 24_000,
        "rate_bp_per_year": 1200, "period_months": 12, "disbursed_on": today().isoformat(), "mode": "cash",
        "account_number": "00123456789"}))
    assert made["group_loan"]["account_last4"] == "6789" and "सही है?" in made["line"]["speak"]
    gl = _ok(client.post(f"/api/group-loans/{made['group_loan']['id']}/answer", json={"said": "haan"}))
    assert gl["status"] == "active"
    month = (today() + timedelta(days=31)).isoformat()
    dues = _ok(client.get("/api/group-loans/dues", params={"day": month}))
    assert dues["by_lender"]["VO"] == 2000 + 240
    p = _ok(client.post(f"/api/group-loans/{gl['id']}/repayment", json={"meeting_id": meeting["id"], "amount": 1000}))
    assert p["kind"] == "group_loan_repayment" and p["required_count"] == 2
    bearers_of(client).approve(p["id"], "president", "treasurer")
    assert _ok(client.post(f"/api/proposals/{p['id']}/execute"))["status"] == "executed"
    assert client.get("/api/group-loans").json()[0]["status"] == "active"
    assert client.get("/api/group-loans/subvention").json()["label"] == "estimate"
    r = client.get(f"/api/group-loans/{gl['id']}/cash-credit")
    assert r.status_code == 409 and r.json()["error"]["code"] == "not_cash_credit"
    assert client.get("/api/ledger/trial-balance").json()["balanced"]
    assert client.get("/api/ledger/rebuild").json()["matches"] is True
