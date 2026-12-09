"""Proposals and signatures: nothing that moves money or changes the rules happens without them.

The life of a proposal:

    draft ──"haan"──▶ waiting ──enough signatures──▶ approved ──executor──▶ executed
      │                  │  └──one signed "no"──▶ rejected                 └──▶ failed (a rule refused it now)
      └──"nahi"──▶ cancelled      └──too late──▶ expired

Each proposal has a hash over its full content (`document`), made when it is created. A
signature is a passkey assertion over that hash (identity.passkeys), so it cannot be moved
to another proposal or to changed content. An approved proposal executes exactly once: the
executor's ledger postings use the proposal's id as their idempotency key, and a retry of an
executed proposal returns the stored result.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from sqlmodel import Session, select

from ..core.errors import ApiError, fail
from ..core.hashing import canonical_json, sha256_hex
from ..core.phrases import Line, say
from ..core.settings import Settings
from ..core.time import now
from ..identity.passkeys import begin_signature, verify_signature
from ..identity.roles import signing_role
from ..identity.models import Role
from ..ledger.chain import stamp
from .models import (APPROVE, APPROVED, CANCELLED, DRAFT, EXECUTED, EXPIRED, FAILED, OPEN_STATUSES, REJECT,
                     REJECTED, WAITING, Proposal, Signature)
from .policy import MONEY_KINDS, RULES_VERSION, approved_by, required_approvals, rule_for, still_needed

Executor = Callable[[Session, Proposal], dict[str, Any]]
EXECUTORS: dict[str, Executor] = {}
# Modules whose executors register themselves when imported.
EXECUTOR_MODULES = ("app.ledger.fund_actions", "app.approvals.pause", "app.identity.approval_executors",
                    "app.meetings.lifecycle", "app.meetings.turns", "app.meetings.seal",
                    "app.meetings.group_transactions", "app.registry.approval_executors",
                    "app.ledger.share_out", "app.ledger.settlement", "app.loans.disburse", "app.loans.changes",
                    "app.loans.group_loans")


def executor(kind: str) -> Callable[[Executor], Executor]:
    """Register the function that does an approved proposal of this kind. Owned by its module."""
    def register(fn: Executor) -> Executor:
        EXECUTORS[kind] = fn
        return fn
    return register


def _load_executors() -> None:
    import importlib
    for name in EXECUTOR_MODULES:
        importlib.import_module(name)


def payload_of(p: Proposal) -> dict[str, Any]:
    return json.loads(p.payload)


def document(p: Proposal) -> dict[str, Any]:
    """Everything a signature covers."""
    return {"v": 1, "id": p.id, "group_id": p.group_id, "meeting_id": p.meeting_id, "kind": p.kind,
            "payload": payload_of(p), "for_member_id": p.for_member_id, "requested_by": p.requested_by,
            "required_count": p.required_count, "rules_version": p.rules_version, "expires_at": stamp(p.expires_at)}


def document_hash(p: Proposal) -> str:
    return sha256_hex(canonical_json(document(p)))


# ---- Pause ------------------------------------------------------------------------------------

def is_paused(session: Session, group_id: str) -> bool:
    """True after an executed pause, until an executed resume."""
    last = session.exec(select(Proposal).where(Proposal.group_id == group_id, Proposal.status == EXECUTED,
                                               Proposal.kind.in_(("pause_money", "resume_money")))  # type: ignore[attr-defined]
                        .order_by(Proposal.executed_at.desc())).first()  # type: ignore[union-attr]
    return last is not None and last.kind == "pause_money"


# ---- Making and deciding ----------------------------------------------------------------------

def create_proposal(session: Session, group_id: str, kind: str, payload: dict[str, Any], *, requested_by: str,
                    meeting_id: str | None = None, for_member_id: str | None = None,
                    submit: bool = True) -> Proposal:
    """Ask for approval. Money needs an open meeting, and a group whose money is not paused."""
    from ..models import Meeting

    rule = rule_for(kind)
    if kind in MONEY_KINDS:
        meeting = session.get(Meeting, meeting_id) if meeting_id else None
        if meeting is None or meeting.status != "open" or meeting.group_id != group_id:
            fail("needs_meeting", "approval_needs_meeting", 409)
        if is_paused(session, group_id):
            fail("money_paused", "money_paused", 423)
    requirement = required_approvals(kind, payload)
    proposal = Proposal(group_id=group_id, meeting_id=meeting_id, kind=kind,
                        payload=canonical_json(payload).decode("utf-8"), payload_hash="",
                        for_member_id=for_member_id, requested_by=requested_by, required_count=requirement.count,
                        required_roles=json.dumps(list(requirement.roles)), rules_version=RULES_VERSION,
                        status=WAITING if submit else DRAFT, expires_at=now() + rule.lasts)
    proposal.payload_hash = document_hash(proposal)
    session.add(proposal)
    session.flush()
    return proposal


def get_proposal(session: Session, proposal_id: str) -> Proposal:
    p = session.get(Proposal, proposal_id)
    if p is None:
        fail("unknown_proposal", "proposal_unknown", 404)
    return refresh(session, p)


def refresh(session: Session, p: Proposal) -> Proposal:
    """Mark an unsigned proposal expired once its time has passed."""
    if p.status in (DRAFT, WAITING) and p.expires_at < now():
        p.status, p.decided_at = EXPIRED, now()
        session.add(p)
        session.flush()
    return p


def expire_old(session: Session, group_id: str) -> list[Proposal]:
    """Clear stale proposals (a job will run this every few minutes; reads also do it)."""
    stale = session.exec(select(Proposal).where(Proposal.group_id == group_id,
                                                Proposal.status.in_((DRAFT, WAITING)),  # type: ignore[attr-defined]
                                                Proposal.expires_at < now())).all()
    return [refresh(session, p) for p in stale]


def submit(session: Session, p: Proposal) -> Proposal:
    """Her "haan" to the read-back: the proposal now waits for the office bearers."""
    refresh(session, p)
    if p.status != DRAFT:
        fail("not_draft", "proposal_already_decided", 409)
    p.status = WAITING
    session.add(p)
    session.flush()
    return p


def cancel(session: Session, p: Proposal, reason: str = "") -> Proposal:
    """Her "nahi", or the requester withdrawing it, before anyone has approved it."""
    refresh(session, p)
    if p.status not in (DRAFT, WAITING):
        fail("not_open", "proposal_already_decided", 409)
    p.status, p.reason, p.decided_at = CANCELLED, reason.strip(), now()
    session.add(p)
    session.flush()
    return p


def signatures_of(session: Session, p: Proposal) -> list[Signature]:
    return list(session.exec(select(Signature).where(Signature.proposal_id == p.id).order_by(Signature.signed_at)).all())


def _signer_role(session: Session, p: Proposal, person_id: str) -> Role:
    """The role that lets this person sign this proposal, or a spoken refusal."""
    role_name = signing_role(session, person_id, p.group_id, json.loads(p.required_roles))
    if role_name is None:
        fail("not_office_bearer", "approval_not_office_bearer", 403)
    if person_id == p.requested_by or payload_of(p).get("person_id") == person_id:
        fail("own_request", "approval_own_request", 403)
    role = session.exec(select(Role).where(Role.person_id == person_id, Role.group_id == p.group_id,
                                           Role.role == role_name, Role.ended_at.is_(None))).one()  # type: ignore[union-attr]
    if p.for_member_id is not None and role.member_id == p.for_member_id:
        fail("own_request", "approval_own_request", 403)
    if any(s.person_id == person_id for s in signatures_of(session, p)):
        fail("signed_already", "approval_signed_already", 409)
    return role


def _needs_presence(session: Session, p: Proposal) -> bool:
    """Signers must be at the meeting, except a cut-off meeting's: it is the paper books brought
    in (registry.cutoff_import), not a gathering, so it has no attendance."""
    from ..models import Meeting

    meeting = session.get(Meeting, p.meeting_id) if p.meeting_id else None
    return meeting is not None and meeting.type != "cutoff"


def _check_present(session: Session, p: Proposal, role: Role) -> None:
    """A signer must be at the meeting. Signing the opening is how she says she is here."""
    from ..models import Attendance

    if not _needs_presence(session, p) or role.member_id is None:
        return
    mark = session.get(Attendance, (p.meeting_id, role.member_id))
    if p.kind == "meeting_open":
        if mark is None:
            session.add(Attendance(meeting_id=p.meeting_id, member_id=role.member_id, present=True))
        elif not mark.present:
            mark.present = True
            session.add(mark)
        return
    if mark is None or not mark.present:
        fail("not_present", "approval_not_present", 403)


def begin_proposal_signature(session: Session, proposal_id: str, person_id: str, settings: Settings) -> dict:
    """Her fingerprint request for this exact proposal, after checking she may sign it at all."""
    p = get_proposal(session, proposal_id)
    if p.status != WAITING:
        fail("not_waiting", "proposal_already_decided", 409)
    _signer_role(session, p, person_id)
    return begin_signature(session, person_id, p.payload_hash, settings)


def add_signature(session: Session, proposal_id: str, credential: dict, settings: Settings, *,
                  decision: str = APPROVE, reason: str = "") -> Proposal:
    """Accept one office bearer's signed yes or no. Enough yeses approve and execute it; one no rejects it."""
    if decision not in (APPROVE, REJECT):
        raise ValueError("decision is approve or reject")
    p = get_proposal(session, proposal_id)
    if p.status != WAITING:
        fail("not_waiting", "proposal_already_decided", 409)
    if document_hash(p) != p.payload_hash:          # its stored content no longer matches its hash
        fail("proposal_changed", "proposal_changed", 409)
    signed = verify_signature(session, credential, p.payload_hash, settings)
    role = _signer_role(session, p, signed.person_id)
    _check_present(session, p, role)
    session.add(Signature(proposal_id=p.id, person_id=signed.person_id, role=role.role, decision=decision,
                          reason=" ".join(reason.split())[:500], passkey_id=signed.passkey_id,
                          challenge=signed.challenge, authenticator_data=signed.authenticator_data,
                          client_data_json=signed.client_data_json, signature=signed.signature))
    session.flush()
    if decision == REJECT:
        p.status, p.reason, p.decided_at = REJECTED, " ".join(reason.split())[:500], now()
    elif approved_by(p.kind, payload_of(p), _approver_roles(session, p)):
        p.status, p.decided_at = APPROVED, now()
    session.add(p)
    session.flush()
    if p.status == APPROVED:
        execute(session, p)
    return p


def _approver_roles(session: Session, p: Proposal) -> list[str]:
    return [s.role for s in signatures_of(session, p) if s.decision == APPROVE]


def execute(session: Session, p: Proposal) -> Proposal:
    """Do the approved thing, once. Safe to retry: an executed proposal is returned as it is."""
    if p.status == EXECUTED:
        return p
    if p.status != APPROVED:
        fail("not_approved", "proposal_not_approved", 409)
    if p.kind in MONEY_KINDS and is_paused(session, p.group_id):
        p.result = json.dumps({"waiting": "money_paused"})
        session.add(p)
        session.flush()
        return p
    _load_executors()
    run = EXECUTORS.get(p.kind)
    if run is None:
        raise RuntimeError(f"no executor for {p.kind!r}")
    try:
        with session.begin_nested():
            result = run(session, p)
    except ApiError as refused:                     # a rule refuses it now: nothing moved
        p.status, p.reason = FAILED, refused.speak or refused.message      # said aloud; the screen's form is kept too
        p.result = json.dumps({"code": refused.code, "reason_show": refused.show or refused.message},
                              ensure_ascii=False)
    else:
        p.status, p.executed_at = EXECUTED, now()
        p.result = json.dumps(result, ensure_ascii=False, sort_keys=True, default=str)
    session.add(p)
    session.flush()
    return p


def open_proposals(session: Session, group_id: str, meeting_id: str | None = None) -> list[Proposal]:
    expire_old(session, group_id)
    query = select(Proposal).where(Proposal.group_id == group_id,
                                   Proposal.status.in_(OPEN_STATUSES))  # type: ignore[attr-defined]
    if meeting_id is not None:
        query = query.where(Proposal.meeting_id == meeting_id)
    return list(session.exec(query.order_by(Proposal.created_at)).all())


# ---- What she hears --------------------------------------------------------------------------

def _count(n: int) -> Line:
    from ..voice.readback import to_hindi_words
    return Line(to_hindi_words(n), str(n))


def _member_name(session: Session, member_id: str | None) -> tuple[str, str]:
    from ..voice.parse.names import person_from_row
    from ..models import Member

    member = session.get(Member, member_id) if member_id else None
    if member is None:
        return ("सदस्य", "Sadasya")
    return person_from_row(member).name_devanagari, member.name_roman


def _person_name(session: Session, person_id: str | None) -> tuple[str, str]:
    from ..identity.models import PersonRecord

    person = session.get(PersonRecord, person_id) if person_id else None
    return (person.name, person.name) if person else ("सदस्य", "Sadasya")


def describe(session: Session, p: Proposal) -> Line:
    """The read-back of what is being decided, said before anyone signs."""
    data = payload_of(p)
    kind = p.kind
    if kind in ("loan", "withdrawal", "deposit"):
        return say(f"proposal_{kind}", name=_member_name(session, p.for_member_id), amount=data["amount"])
    if kind == "correction":
        from ..meetings.turns import describe_correction
        return describe_correction(session, p, _member_name(session, p.for_member_id))
    if kind == "group_payment":
        from ..meetings.group_transactions import describe_payment
        return describe_payment(p)
    if kind in ("loan_reschedule", "loan_write_off"):
        from ..loans.changes import describe_change
        return describe_change(session, p, _member_name(session, p.for_member_id))
    if kind == "group_loan_repayment":
        from ..loans.group_loans import describe_repayment
        return describe_repayment(p)
    if kind == "share_out":
        from ..ledger.share_out import describe_share_out
        return describe_share_out(p)
    if kind == "settlement":
        from ..ledger.settlement import describe_settlement
        return describe_settlement(session, p)
    if kind == "meeting_open":
        from ..voice.readback import date_line
        return say("proposal_meeting_open", number=_count(data["number"]), date=date_line(data["date"]))
    if kind == "meeting_seal":
        return say("proposal_meeting_seal", number=_count(data["number"]), total=data["collected"],
                   counted=data["counted_cash"])
    if kind == "cutoff":
        from ..voice.readback import date_line

        totals = data["totals"]
        return say("proposal_cutoff", members=_count(totals["members"]), savings=totals["savings"],
                   loan=totals["loan_outstanding"], earnings=totals["earnings"],
                   date=date_line(data["cutoff_date"]))
    if kind in ("revoke_device", "recovery"):
        return say(f"proposal_{kind}", name=_person_name(session, data.get("person_id")),
                   reason=Line(data.get("reason", ""), data.get("reason", "")))
    if kind == "office_bearers":
        names = [_member_name(session, data[r]) for r in ("president", "secretary", "treasurer")]
        return say("proposal_office_bearers", president=Line(*names[0]), secretary=Line(*names[1]),
                   treasurer=Line(*names[2]))
    return say(f"proposal_{kind}")


def needs_line(session: Session, p: Proposal) -> Line:
    left = still_needed(p.kind, payload_of(p), _approver_roles(session, p))
    return say("approval_needs", count=_count(left)) if left else say("approval_complete")


def status_line(session: Session, p: Proposal) -> Line:
    """Spoken on every phone involved: where the proposal stands now."""
    if p.status == WAITING:
        return needs_line(session, p)
    if p.status in (REJECTED, FAILED) and p.reason:
        shown = json.loads(p.result or "{}").get("reason_show", p.reason)
        return say(f"proposal_status_{p.status}_because", reason=Line(p.reason, shown))
    return say(f"proposal_status_{p.status}")


def explain(p: Proposal) -> Line:
    """"Kyun?": why the rules ask for this many signatures."""
    requirement = required_approvals(p.kind, payload_of(p))
    return say(requirement.reason, count=_count(requirement.count))


def who_can_sign(session: Session, p: Proposal) -> list[tuple[Any, str | None]]:
    """Each office bearer with the reason she cannot sign this proposal now (None: she can)."""
    from ..identity.roles import signers
    from ..models import Attendance

    out = []
    for ob in signers(session, p.group_id, json.loads(p.required_roles)):
        reason = None
        try:
            if p.status != WAITING:
                reason = "not_waiting"
            elif not ob.has_passkey:
                reason = "no_passkey"
            else:
                role = _signer_role(session, p, ob.person_id)
                if _needs_presence(session, p) and role.member_id and p.kind != "meeting_open":
                    mark = session.get(Attendance, (p.meeting_id, role.member_id))
                    if mark is None or not mark.present:
                        reason = "not_present"
        except ApiError as refused:
            reason = refused.code
        out.append((ob, reason))
    return out
