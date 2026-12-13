"""approvals, through the API with three office bearers on their own (software) phones.

Quality rows: a proposal cannot pass with too few signers, with the requester signing, or with
one woman signing twice; an approved proposal executes exactly once, even when retried.
"""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlmodel import select

from app.approvals import proposals as proposals_module
from app.approvals.models import Proposal, Signature
from app.approvals.policy import POLICY
from app.core.database import SYSTEM, scoped_session
from app.core.phrases import phrases
from app.core.settings import Settings
from app.core.time import now
from app.identity.models import Passkey
from app.identity.passkeys import recheck_signature
from app.ledger.models import JournalEntry
from app.main import create_app
from tests.helpers import OFFICE_BEARERS, Bearers, member_ids, start_meeting


@pytest.fixture
def c(fresh_db):
    app = create_app(Settings(database_url=fresh_db, dev_sign_in=True, seed_on_start=True))
    with TestClient(app) as client:
        client.bearers = Bearers(client)
        meeting = start_meeting(client, client.bearers)
        client.meeting_id = meeting["id"]
        client.put(f"/api/meetings/{meeting['id']}/attendance",
                   json={"present_member_ids": list(member_ids(client).values())})
        yield client


def loan(c, name="Anita", amount=500) -> dict:
    """A loan request read back and accepted with her "haan": a waiting proposal."""
    words = {500: "पाँच सौ", 200: "दो सौ", 12000: "बारह हज़ार"}[amount]
    out = c.post("/api/assistant/ask", json={"question": f"{name} को {words} का लोन दो"}).json()
    pid = out["pending_action"]["id"]
    assert c.post(f"/api/assistant/actions/{pid}/answer", json={"decision": "yes"}).json()["status"] == "waiting"
    return c.get(f"/api/proposals/{pid}").json()


def entries(c) -> int:
    with scoped_session(c.app.state.engine, SYSTEM) as s:
        return len(s.exec(select(JournalEntry)).all())


def test_a_proposal_says_what_it_is_and_who_can_sign(c):
    p = loan(c)
    assert p["read_back"]["speak"] == "अनीता जी को पाँच सौ रुपये का लोन।"
    assert p["status_line"]["speak"] == "अभी दो पदाधिकारी की मंज़ूरी बाकी है।"
    assert [(s["role"], s["can_sign"]) for s in p["signers"]] == [("president", True), ("secretary", True),
                                                                   ("treasurer", True)]
    why = c.get(f"/api/proposals/{p['id']}/why").json()
    assert why["speak"].startswith("लोन के लिए दो पदाधिकारी की मंज़ूरी चाहिए")
    assert [x["id"] for x in c.get("/api/proposals").json()] == [p["id"]]


def test_too_few_signatures_move_nothing(c):
    p = loan(c)
    before = entries(c)
    out = c.bearers.sign(p["id"], "treasurer")
    assert (out["status"], out["approvals"]) == ("waiting", 1) and entries(c) == before
    assert out["status_line"]["speak"] == "अभी एक पदाधिकारी की मंज़ूरी बाकी है।"


def test_one_woman_cannot_sign_twice(c):
    p = loan(c)
    c.bearers.sign(p["id"], "treasurer")
    assert c.bearers.sign(p["id"], "treasurer", expect=409)["error"]["code"] == "signed_already"


def test_a_large_loan_needs_all_three(c):
    p = loan(c, amount=200)
    assert p["required_count"] == 2
    with scoped_session(c.app.state.engine, SYSTEM) as s:      # 12,000: more than the fund has, but the rule shows
        from app.approvals.policy import required_approvals
        assert required_approvals("loan", {"amount": 12000}).count == 3


def test_a_large_loan_to_an_office_bearer_needs_the_other_two(c):
    """All three must sign a large loan, but the treasurer never signs her own: the other two are
    enough, and "kyun?" says so. Never fewer than a loan's two."""
    treasurer = member_ids(c)[OFFICE_BEARERS["treasurer"]]
    with scoped_session(c.app.state.engine, SYSTEM) as s:
        group_id = c.get("/api/group").json()["id"]
        own = proposals_module.create_proposal(s, group_id, "loan", {"amount": 12000}, requested_by="dev-local",
                                               meeting_id=c.meeting_id, for_member_id=treasurer, consent="haan")
        hers = proposals_module.create_proposal(s, group_id, "loan", {"amount": 12000}, requested_by="dev-local",
                                                meeting_id=c.meeting_id, for_member_id=member_ids(c)["Anita"],
                                                consent="haan")
        s.commit()
        own_id, counts = own.id, (own.required_count, hers.required_count)
    assert counts == (2, 3)
    why = c.get(f"/api/proposals/{own_id}/why").json()
    assert "बाकी दो की मंज़ूरी काफ़ी है" in why["speak"]
    assert c.bearers.sign(own_id, "treasurer", expect=403)["error"]["code"] == "own_request"


def test_the_requester_cannot_sign(c):
    """An office bearer who asks for something cannot approve it herself."""
    with scoped_session(c.app.state.engine, SYSTEM) as s:
        p = proposals_module.create_proposal(s, c.get("/api/group").json()["id"], "pause_money", {},
                                             requested_by=c.bearers.person["president"])
        s.commit()
        pid = p.id
    assert c.bearers.sign(pid, "president", expect=403)["error"]["code"] == "own_request"
    assert c.bearers.sign(pid, "secretary")["status"] == "executed"


def test_an_absent_office_bearer_cannot_sign(c):
    ids = member_ids(c)
    c.put(f"/api/meetings/{c.meeting_id}/attendance",
          json={"present_member_ids": [v for k, v in ids.items() if k != "Kamla"]})
    p = loan(c)
    assert {s["role"]: s["why_not"] for s in p["signers"]}["secretary"] == "not_present"
    assert c.bearers.sign(p["id"], "secretary", expect=403)["error"]["code"] == "not_present"


def test_one_signed_no_rejects_with_its_reason(c):
    p = loan(c)
    out = c.bearers.sign(p["id"], "secretary", decision="reject", reason="pichla loan baaki hai")
    assert out["status"] == "rejected" and out["status_line"]["speak"] == "मंज़ूर नहीं हुआ। कारण: pichla loan baaki hai"
    assert c.bearers.sign(p["id"], "president", expect=409)["error"]["code"] == "not_waiting"


def test_an_approved_proposal_executes_exactly_once(c):
    p = loan(c)
    c.bearers.approve(p["id"], "president", "secretary")
    count = entries(c)
    again = c.post(f"/api/proposals/{p['id']}/execute").json()
    assert again["status"] == "executed" and entries(c) == count
    with scoped_session(c.app.state.engine, SYSTEM) as s:
        proposal = s.get(Proposal, p["id"])
        assert proposals_module.execute(s, proposal).status == "executed"
        s.commit()
        assert len(s.exec(select(JournalEntry).where(JournalEntry.proposal_id == p["id"])).all()) == 1


def test_stored_signatures_can_be_checked_again(c):
    p = loan(c)
    c.bearers.approve(p["id"], "president", "secretary")
    with scoped_session(c.app.state.engine, SYSTEM) as s:
        for sig in s.exec(select(Signature).where(Signature.proposal_id == p["id"])).all():
            key = s.get(Passkey, sig.passkey_id)
            assert recheck_signature(key.public_key, challenge=sig.challenge, payload_hash=p["payload_hash"],
                                     authenticator_data=sig.authenticator_data, client_data_json=sig.client_data_json,
                                     signature=sig.signature, rp_id="localhost")


def test_an_unsigned_proposal_expires(c, monkeypatch):
    p = loan(c)
    later = now() + timedelta(days=8)
    monkeypatch.setattr(proposals_module, "now", lambda: later)
    assert c.get(f"/api/proposals/{p['id']}").json()["status"] == "expired"
    assert c.get("/api/proposals").json() == []


def test_pause_stops_money_and_two_must_resume(c):
    p = loan(c)
    pause = c.post("/api/money/pause", json={"reason": "kuch gadbad lagti hai"}).json()
    assert pause["required_count"] == 1
    assert c.bearers.sign(pause["id"], "treasurer")["status"] == "executed"
    assert c.get("/api/money").json() == {"paused": True}
    # Approved while paused: it waits, nothing moves.
    waiting = c.bearers.approve(p["id"], "president", "secretary")
    assert (waiting["status"], waiting["result"]) == ("approved", {"waiting": "money_paused"})
    refused = c.post("/api/assistant/ask", json={"question": "अनिता को दो सौ का लोन दो"}).json()
    assert refused["pending_action"] is None
    resume = c.post("/api/money/resume").json()
    assert resume["required_count"] == 2
    c.bearers.approve(resume["id"], "president", "secretary")
    assert c.get("/api/money").json() == {"paused": False}
    assert c.post(f"/api/proposals/{p['id']}/execute").json()["status"] == "executed"


def test_changing_office_bearers_once_locked_needs_two_of_them(c):
    ids = member_ids(c)
    body = {"president": ids["Kamla"], "secretary": ids["Sunita"], "treasurer": ids["Meena"], "resolution": "Naya chunaav"}
    p = c.post("/api/office-bearers/proposals", json=body).json()
    assert p["read_back"]["speak"].startswith("नए पदाधिकारी: अध्यक्ष कमला")
    c.bearers.approve(p["id"], "president", "treasurer")
    obs = c.get("/api/office-bearers").json()["office_bearers"]
    assert [(o["role"], o["name"], o["has_passkey"]) for o in obs] == [
        ("president", "Kamla", True), ("secretary", "Sunita", True), ("treasurer", "Meena", False)]


def test_a_proposals_content_cannot_change(c):
    p = loan(c)
    with scoped_session(c.app.state.engine, SYSTEM) as s, pytest.raises(DBAPIError):
        s.execute(text("UPDATE proposal SET payload = '{}'"))
    with c.app.state.engine.begin() as conn:            # the owner, trigger switched off
        conn.execute(text("ALTER TABLE proposal DISABLE TRIGGER USER"))
        conn.execute(text("UPDATE proposal SET payload = replace(payload, :old, :new)"),
                     {"old": '"amount":500', "new": '"amount":5000'})
        conn.execute(text("ALTER TABLE proposal ENABLE TRIGGER USER"))
    assert c.bearers.sign(p["id"], "president", expect=409)["error"]["code"] == "proposal_changed"


def test_every_kind_can_be_said_and_explained():
    known = phrases()
    for kind in POLICY:
        assert f"why_{kind}" in known
    for status in ("draft", "approved", "executed", "rejected", "failed", "expired", "cancelled"):
        assert f"proposal_status_{status}" in known
    for kind in ("loan", "withdrawal", "deposit", "correction", "meeting_open", "meeting_seal", "office_bearers",
                 "pause_money", "resume_money"):
        assert f"proposal_{kind}" in known
