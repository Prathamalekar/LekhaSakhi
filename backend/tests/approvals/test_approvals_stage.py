"""The approvals module's table (state 8): the rules table with the group's bylaws, her own consent,
resolutions, a spoken reason for every no, where a proposal stands for every phone involved, the
expiry job, and "kyun?". Quality row: an approved proposal executes exactly once, even when retried
at the same moment.
"""

from __future__ import annotations

import asyncio
import threading
import time
from datetime import timedelta

import pytest
from sqlmodel import select

from app.approvals import expiry as expiry_module
from app.approvals import proposals as proposals_module
from app.approvals.models import APPROVED, Proposal
from app.approvals.policy import left_to_sign, required_approvals
from app.approvals.proposals import (EXECUTORS, _load_executors, create_proposal, execute, involving, run_expiry,
                                     submit)
from app.core.database import SYSTEM, scoped_session
from app.core.errors import ApiError
from app.core.time import now, today
from app.identity.models import Role
from app.registry.bylaws import Rules, set_bylaws
from tests.approvals.test_proposals import c, loan  # noqa: F401  (the fixture and the loan helper)
from tests.helpers import member_ids


def _group_id(c) -> str:
    return c.get("/api/group").json()["id"]


def _set_large_loan(c, limit: int) -> None:
    with scoped_session(c.app.state.engine, SYSTEM) as s:
        set_bylaws(s, _group_id(c), {"large_loan_from": limit, "loan_interest_percent_per_month": 1},
                   effective_from=today(), resolution=f"Bada loan {limit} se", set_by="test")
        s.commit()


# ---- The rules table --------------------------------------------------------------------------

def test_the_rules_table_reads_the_bylaws_limit():
    assert required_approvals("loan", {"amount": 9999}).count == 2
    big = required_approvals("loan", {"amount": 10_000})
    assert (big.count, big.reason, big.large_loan_from) == (3, "why_large_loan", 10_000)
    own = Rules(large_loan_from=3000)
    assert required_approvals("loan", {"amount": 3000}, own, 4).count == 3
    assert required_approvals("loan", {"amount": 2999}, own, 4).count == 2
    assert required_approvals("loan", {"amount": 50_000}, Rules(large_loan_from=0)).count == 2   # 0: no limit
    loan_rule = required_approvals("loan", {"amount": 500})
    assert loan_rule.member_consent and not loan_rule.resolution
    assert required_approvals("withdrawal", {}).member_consent and required_approvals("loan_reschedule", {}).member_consent
    assert required_approvals("loan_write_off", {}).resolution and required_approvals("office_bearers", {}).resolution
    assert not required_approvals("meeting_seal", {}).member_consent
    assert left_to_sign(3, ("crp",), ["president", "secretary"]) == 1
    assert left_to_sign(3, ("crp",), ["crp", "president", "secretary"]) == 0


def test_the_group_bylaws_set_the_count_and_a_later_change_does_not_move_it(c):
    _set_large_loan(c, 300)
    p = loan(c)                                            # ₹500: large by these bylaws
    assert (p["required_count"], p["bylaws_version"], p["rules_version"]) == (3, 2, "2026-12-09.7")
    why = c.get(f"/api/proposals/{p['id']}/why").json()["speak"]
    assert why.startswith("बड़े लोन के लिए तीनों पदाधिकारी") and "समूह के नियम में तीन सौ रुपये" in why
    assert "अनीता जी को भी खुद हाँ कहना है" in why
    _set_large_loan(c, 10_000)
    assert c.bearers.approve(p["id"], "president", "secretary")["status"] == "waiting"     # still three
    assert c.bearers.sign(p["id"], "treasurer")["status"] == "executed"


# ---- Her own consent and the group's resolution ------------------------------------------------

def test_her_own_money_waits_for_her_haan(c):
    meeting_id, anita = c.meeting_id, member_ids(c)["Anita"]
    with scoped_session(c.app.state.engine, SYSTEM) as s:
        p = create_proposal(s, _group_id(c), "deposit", {"member_id": anita, "amount": 200}, requested_by="test",
                            meeting_id=meeting_id, for_member_id=anita)
        assert (p.status, p.needs_consent, p.consent) == ("draft", True, "")
        with pytest.raises(ApiError) as refused:
            submit(s, p)
        assert refused.value.code == "needs_consent"
        s.commit()
        pid = p.id
    out = c.get(f"/api/proposals/{pid}").json()
    assert out["status_line"]["speak"] == "अनीता जी की अपनी हाँ का इंतज़ार है।" and out["needs_consent"]
    assert c.bearers.sign(pid, "president", expect=409)["error"]["code"] == "not_waiting"
    assert c.post(f"/api/proposals/{pid}/consent", json={"said": "shayad"}).json()["error"]["code"] == "say_again"
    yes = c.post(f"/api/proposals/{pid}/consent", json={"said": "haan"}).json()
    assert (yes["status"], yes["consented"]) == ("waiting", True)
    assert c.bearers.sign(pid, "treasurer")["status"] == "executed"

    with scoped_session(c.app.state.engine, SYSTEM) as s:
        p = create_proposal(s, _group_id(c), "withdrawal", {"member_id": anita, "amount": 100}, requested_by="test",
                            meeting_id=meeting_id, for_member_id=anita)
        s.commit()
        pid = p.id
    assert c.post(f"/api/proposals/{pid}/consent", json={"said": "nahi"}).json()["status"] == "cancelled"


def test_a_resolution_is_needed_where_the_rules_say(c):
    ids = member_ids(c)
    with scoped_session(c.app.state.engine, SYSTEM) as s:
        with pytest.raises(ApiError) as refused:
            create_proposal(s, _group_id(c), "office_bearers",
                            {"president": ids["Kamla"], "secretary": ids["Sunita"], "treasurer": ids["Meena"],
                             "resolution": "   "}, requested_by="test")
        assert refused.value.code == "resolution_required"


# ---- No, with a reason; where it stands; who is involved --------------------------------------

def test_a_no_needs_its_reason_and_every_phone_hears_where_it_stands(c):
    p = loan(c)
    refused = c.bearers.sign(p["id"], "secretary", decision="reject", reason="  ", expect=422)
    assert refused["error"]["code"] == "reason_needed" and refused["error"]["speak"]
    st = c.get(f"/api/proposals/{p['id']}/status").json()
    assert (st["status"], st["approvals"], st["left"], st["consented"]) == ("waiting", 0, 2, True)
    assert st["line"]["speak"] == "अभी दो पदाधिकारी की मंज़ूरी बाकी है।"
    c.bearers.sign(p["id"], "president")
    assert c.get(f"/api/proposals/{p['id']}/status").json()["left"] == 1
    c.bearers.sign(p["id"], "secretary", decision="reject", reason="pichla loan baaki hai")
    st = c.get(f"/api/proposals/{p['id']}/status").json()
    assert st["status"] == "rejected" and st["line"]["speak"].endswith("pichla loan baaki hai")
    assert c.get(f"/api/proposals/{p['id']}/why").json()["speak"].endswith("कारण: pichla loan baaki hai")


def test_each_person_sees_the_proposals_she_is_part_of(c):
    p = loan(c)
    mine = c.get("/api/proposals/mine").json()
    assert [(x["proposal"]["id"], x["as"]) for x in mine] == [(p["id"], "requester")]    # the dev user asked
    kamla = member_ids(c)["Kamla"]
    with scoped_session(c.app.state.engine, SYSTEM) as s:
        group_id = _group_id(c)
        own = create_proposal(s, group_id, "deposit", {"member_id": kamla, "amount": 100}, requested_by="test",
                              meeting_id=c.meeting_id, for_member_id=kamla, consent="said:haan")
        secretary = s.exec(select(Role).where(Role.group_id == group_id, Role.role == "secretary",
                                              Role.ended_at.is_(None))).one()      # type: ignore[union-attr]
        assert dict((x.id, how) for x, how in involving(s, group_id, secretary.person_id)) == {
            p["id"]: "signer", own.id: "member"}
        s.rollback()


# ---- Expiry, as a job --------------------------------------------------------------------------

def test_the_expiry_job_marks_every_stale_proposal(c, monkeypatch):
    p = loan(c)
    assert run_expiry(c.app.state.engine) == 0
    later = now() + timedelta(days=8)
    monkeypatch.setattr(proposals_module, "now", lambda: later)
    assert run_expiry(c.app.state.engine) == 1
    with scoped_session(c.app.state.engine, SYSTEM) as s:
        assert s.get(Proposal, p["id"]).status == "expired"


def test_the_expiry_loop_runs_and_survives_a_failed_run(monkeypatch):
    runs = []

    def fake(engine):
        runs.append(engine)
        if len(runs) == 1:
            raise RuntimeError("database restarting")
        return 0

    monkeypatch.setattr(expiry_module, "run_expiry", fake)

    async def drive():
        job = asyncio.create_task(expiry_module.expiry_loop("engine", 0.01))
        await asyncio.sleep(0.1)
        job.cancel()
        with pytest.raises(asyncio.CancelledError):
            await job

    asyncio.run(drive())
    assert len(runs) >= 2


# ---- Exactly once, even at the same moment -----------------------------------------------------

def test_two_executes_at_once_run_it_once(c, monkeypatch):
    _load_executors()
    calls = []
    real = EXECUTORS["pause_money"]
    monkeypatch.setitem(EXECUTORS, "pause_money", lambda s, p: calls.append(p.id) or real(s, p))
    engine = c.app.state.engine
    with scoped_session(engine, SYSTEM) as s:
        p = create_proposal(s, _group_id(c), "pause_money", {"reason": "jaanch"}, requested_by="test")
        p.status = APPROVED
        s.commit()
        pid = p.id

    second: dict = {}

    def retry():
        with scoped_session(engine, SYSTEM) as s2:
            second["status"] = execute(s2, s2.get(Proposal, pid)).status
            s2.commit()

    worker = threading.Thread(target=retry)
    with scoped_session(engine, SYSTEM) as first:
        assert execute(first, first.get(Proposal, pid)).status == "executed"    # holds the row, not committed
        worker.start()
        time.sleep(0.3)
        assert worker.is_alive()                                                 # waiting for the lock
        first.commit()
    worker.join(5)
    assert second == {"status": "executed"} and calls == [pid]
