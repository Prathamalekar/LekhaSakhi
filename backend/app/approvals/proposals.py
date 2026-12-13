"""Proposals and signatures: nothing that moves money or changes the rules happens without them.

The life of a proposal:

    draft ──"haan"──▶ waiting ──enough signatures──▶ approved ──executor──▶ executed
      │                  │  └──one signed "no", with its reason──▶ rejected └──▶ failed (a rule refused it now)
      └──"nahi"──▶ cancelled      └──too late──▶ expired (`expire_old`, and the job in `run_expiry`)

A proposal about a member's own money or terms (the rule's `consent`) stays a draft until she
says "haan" herself (`give_consent`); a rule with `resolution` needs the group's resolution in
the payload. The count is read from the rules table and the group's bylaws when it is made, and
kept on it.

Each proposal has a hash over its full content (`document`), made when it is created. A
signature is a passkey assertion over that hash (identity.passkeys), so it cannot be moved
to another proposal or to changed content. An approved proposal executes exactly once: the
executor's ledger postings use the proposal's id as their idempotency key, and a retry of an
executed proposal returns the stored result.
"""

from __future__ import annotations

import base64
import binascii
import json
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Any

from sqlmodel import Session, select

from ..core.errors import ApiError, api_error, fail
from ..core.hashing import canonical_json, sha256_hex
from ..core.ids import new_id
from ..core.phrases import Line, say
from ..core.settings import Settings
from ..core.time import now, today
from ..identity.passkeys import SignedAssertion, begin_signature, verify_offline_signature, verify_signature
from ..identity.roles import signing_role
from ..identity.models import Role
from ..ledger.chain import stamp
from .models import (APPROVE, APPROVED, CANCELLED, DRAFT, EXECUTED, EXPIRED, FAILED, OPEN_STATUSES, REJECT,
                     REJECTED, WAITING, OfflineNonce, Proposal, Signature)
from .policy import MONEY_KINDS, RULES_VERSION, Requirement, left_to_sign, required_approvals, rule_for

Executor = Callable[[Session, Proposal], dict[str, Any]]
EXECUTORS: dict[str, Executor] = {}
# Modules whose executors register themselves when imported.
EXECUTOR_MODULES = ("app.ledger.fund_actions", "app.approvals.pause", "app.identity.approval_executors",
                    "app.meetings.lifecycle", "app.meetings.turns", "app.meetings.seal",
                    "app.meetings.group_transactions", "app.registry.approval_executors",
                    "app.ledger.share_out", "app.ledger.settlement", "app.loans.disburse", "app.loans.changes",
                    "app.loans.group_loans", "app.bank.transactions", "app.trust.data_rights",
                    "app.federation.cif")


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
    """Everything a signature covers. Version 2 adds the bylaws version and whether her own consent
    is needed; a proposal with neither keeps version 1, so its stored hash still matches."""
    doc = {"v": 1, "id": p.id, "group_id": p.group_id, "meeting_id": p.meeting_id, "kind": p.kind,
           "payload": payload_of(p), "for_member_id": p.for_member_id, "requested_by": p.requested_by,
           "required_count": p.required_count, "rules_version": p.rules_version, "expires_at": stamp(p.expires_at)}
    if p.bylaws_version is not None or p.needs_consent:
        doc.update(v=2, bylaws_version=p.bylaws_version, needs_consent=p.needs_consent)
    return doc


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

def bylaws_in_force(session: Session, group_id: str, day) -> tuple[Any, int | None]:
    """The group's rules on the day and their version, or (None, None) for a group without bylaws."""
    from ..registry.bylaws import bylaws_on, history

    if not history(session, group_id):
        return None, None
    version = bylaws_on(session, group_id, day)
    return version.rules, version.version


def requirement_of(session: Session, p: Proposal) -> Requirement:
    """The requirement as it was read when the proposal was made (its bylaws version)."""
    from ..registry.bylaws import history

    rules = None
    if p.bylaws_version is not None:
        rules = next((v.rules for v in history(session, p.group_id) if v.version == p.bylaws_version), None)
    return required_approvals(p.kind, payload_of(p), rules, p.bylaws_version)


def create_proposal(session: Session, group_id: str, kind: str, payload: dict[str, Any], *, requested_by: str,
                    meeting_id: str | None = None, for_member_id: str | None = None,
                    submit: bool = True, consent: str | None = None, id: str | None = None,
                    count: int | None = None) -> Proposal:
    """`create_proposal`: ask for approval. Money needs an open meeting, and a group whose money is
    not paused. A rule needing her consent leaves it a draft until she says "haan", unless `consent`
    says how she already did (a loan request she confirmed). `count` lowers the signatures a rule needs
    where a setting allows it (MEETING_OPEN_SIGNATURES); it never raises one."""
    from ..models import Meeting

    rule = rule_for(kind)
    meeting = session.get(Meeting, meeting_id) if meeting_id else None
    if kind in MONEY_KINDS:
        if rule.in_meeting and (meeting is None or meeting.status != "open" or meeting.group_id != group_id):
            fail("needs_meeting", "approval_needs_meeting", 409)
        if is_paused(session, group_id):
            fail("money_paused", "money_paused", 423)
    day = meeting.date if meeting is not None else today()
    if kind in ("withdrawal", "deposit") and isinstance(payload.get("amount"), int):   # her savings, one amount
        from ..registry.bylaws import check_amount
        check_amount(session, group_id, payload["amount"], day=day)
    rules, version = bylaws_in_force(session, group_id, day)
    requirement = required_approvals(kind, payload, rules, version)
    if count is not None and 1 <= count < requirement.count:
        requirement = replace(requirement, count=count)
    if requirement.count > rule.count and not requirement.must_include:
        free = _free_signers(session, group_id, requirement.roles, requested_by, payload, for_member_id)
        if free < requirement.count:      # a large loan to an office bearer: those who may sign, never fewer than the rule
            requirement = replace(requirement, count=max(rule.count, free))
    if requirement.resolution and not " ".join(str(payload.get("resolution", "")).split()):
        fail("resolution_required", "bylaws_resolution_required", 422)
    needs_consent = requirement.member_consent and for_member_id is not None
    waiting = submit and (not needs_consent or bool(consent))
    proposal = Proposal(id=id or new_id(), group_id=group_id, meeting_id=meeting_id, kind=kind,
                        payload=canonical_json(payload).decode("utf-8"), payload_hash="",
                        for_member_id=for_member_id, requested_by=requested_by, required_count=requirement.count,
                        required_roles=json.dumps(list(requirement.roles)), rules_version=RULES_VERSION,
                        bylaws_version=version, needs_consent=needs_consent,
                        consent=(consent or "")[:120] if needs_consent else "",
                        consent_at=now() if needs_consent and consent else None,
                        status=WAITING if waiting else DRAFT, expires_at=now() + rule.lasts)
    proposal.payload_hash = document_hash(proposal)
    session.add(proposal)
    session.flush()
    return proposal


def _free_signers(session: Session, group_id: str, roles: tuple[str, ...], requested_by: str,
                  payload: dict[str, Any], for_member_id: str | None) -> int:
    """How many people hold a signing role and may sign this: not its requester, not the person it
    is about, not the member it is for (the same people `_signer_role` refuses)."""
    from ..identity.roles import signers

    return len({ob.person_id for ob in signers(session, group_id, roles)
                if ob.person_id not in (requested_by, payload.get("person_id"))
                and (for_member_id is None or ob.member_id != for_member_id)})


def get_proposal(session: Session, proposal_id: str) -> Proposal:
    p = session.get(Proposal, proposal_id)
    if p is None:
        raise api_error("unknown_proposal", "proposal_unknown", 404)
    return refresh(session, p)


def refresh(session: Session, p: Proposal) -> Proposal:
    """Mark an unsigned proposal expired once its time has passed."""
    if p.status in (DRAFT, WAITING) and p.expires_at < now():
        p.status, p.decided_at = EXPIRED, now()
        session.add(p)
        session.flush()
    return p


def expire_old(session: Session, group_id: str | None = None) -> list[Proposal]:
    """`expire_old`: mark unsigned proposals past their time expired, in one group or (for the job,
    `run_expiry`) in every group the session can see. Reads do it for their group too."""
    query = select(Proposal).where(Proposal.status.in_((DRAFT, WAITING)),  # type: ignore[attr-defined]
                                   Proposal.expires_at < now())
    if group_id is not None:
        query = query.where(Proposal.group_id == group_id)
    return [refresh(session, p) for p in session.exec(query).all()]


def run_expiry(engine) -> int:
    """The expiry job's one run, as the system (every group). Returns how many expired."""
    from ..core.database import SYSTEM, scoped_session

    with scoped_session(engine, SYSTEM) as session:
        expired = expire_old(session)
        session.commit()
        return len(expired)


def submit(session: Session, p: Proposal, consent: str | None = None) -> Proposal:
    """Her "haan" to the read-back: the proposal now waits for the office bearers. A proposal that
    needs her own consent records how she gave it (`consent`), or is refused without it."""
    refresh(session, p)
    if p.status != DRAFT:
        fail("not_draft", "proposal_already_decided", 409)
    if p.needs_consent and not p.consent:
        if not consent:
            fail("needs_consent", "approval_needs_consent", 409)
        p.consent, p.consent_at = consent[:120], now()
    p.status = WAITING
    session.add(p)
    session.flush()
    return p


def give_consent(session: Session, p: Proposal, said: str) -> Proposal:
    """The member it is for answers the read-back herself: "haan" sends it to the office bearers,
    "nahi" cancels it, anything else asks again."""
    from ..voice.parse.intents import NO, YES, yes_no

    answer = yes_no(said)
    if answer == YES:
        return submit(session, p, consent="said:haan")
    if answer == NO:
        return cancel(session, p, "nahi")
    fail("say_again", "turn_say_again", 422)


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
    p = _signable(session, proposal_id, decision, reason)
    signed = verify_signature(session, credential, p.payload_hash, settings)
    return _record_signature(session, p, signed, decision, reason)


OFFLINE_HOURS = 72                                  # decision D4
OFFLINE_LIFETIME = timedelta(hours=OFFLINE_HOURS)
OFFLINE_CLOCK_SKEW = timedelta(minutes=15)          # a phone's clock may run a little fast


def _nonce_ok(nonce: str) -> bool:
    try:
        return len(base64.urlsafe_b64decode(nonce + "=" * (-len(nonce) % 4))) == 16 and len(nonce) <= 24
    except (binascii.Error, ValueError):
        return False


def _aware(text: str) -> datetime | None:
    try:
        moment = datetime.fromisoformat(text)
    except (TypeError, ValueError):
        return None
    return moment if moment.tzinfo is not None else None


def add_offline_signature(session: Session, proposal_id: str, credential: dict, settings: Settings, *,
                          person_id: str, subject_event_id: str, subject_hash: str, nonce: str, issued_at: str,
                          received_at: datetime, decision: str = APPROVE, reason: str = "") -> Proposal:
    """`add_signature`, offline variant (S3): her fingerprint over the request event that made this
    proposal, passed to the group phone by QR and checked at sync. Besides every online check: the
    challenge is recomputed from the event's hash, the nonce and the time; the nonce is good once;
    and the signature is at most OFFLINE_HOURS old when the server receives it."""
    p = _signable(session, proposal_id, decision, reason)
    if not _nonce_ok(nonce):
        fail("offline_sign_bad", "offline_sign_bad", 422)
    asked = _aware(issued_at)
    if asked is None:
        fail("offline_sign_bad", "offline_sign_bad", 422)
    if asked > received_at + OFFLINE_CLOCK_SKEW:
        fail("offline_sign_future", "offline_sign_future", 422)
    if received_at - asked > OFFLINE_LIFETIME:
        fail("offline_sign_too_old", "offline_sign_too_old", 410)
    if session.exec(select(OfflineNonce).where(OfflineNonce.group_id == p.group_id,
                                               OfflineNonce.nonce == nonce)).first() is not None:
        fail("offline_nonce_used", "offline_nonce_used", 409)
    signed = verify_offline_signature(session, credential, person_id=person_id, subject_hash=subject_hash,
                                      nonce=nonce, issued_at=issued_at, settings=settings)
    session.add(OfflineNonce(group_id=p.group_id, nonce=nonce, person_id=person_id, proposal_id=p.id))
    return _record_signature(session, p, signed, decision, reason, subject_event_id=subject_event_id,
                             subject_hash=subject_hash, nonce=nonce, issued_at=issued_at)


def _signable(session: Session, proposal_id: str, decision: str, reason: str) -> Proposal:
    if decision not in (APPROVE, REJECT):
        raise ValueError("decision is approve or reject")
    if decision == REJECT and not " ".join(reason.split()):
        fail("reason_needed", "approval_reject_reason", 422)      # the group hears why
    p = get_proposal(session, proposal_id)
    if p.status != WAITING:
        fail("not_waiting", "proposal_already_decided", 409)
    if document_hash(p) != p.payload_hash:          # its stored content no longer matches its hash
        fail("proposal_changed", "proposal_changed", 409)
    return p


def _record_signature(session: Session, p: Proposal, signed: SignedAssertion, decision: str, reason: str,
                      **offline: str) -> Proposal:
    """Her role, her presence, then the signature; enough yeses approve and execute, one no rejects."""
    role = _signer_role(session, p, signed.person_id)
    _check_present(session, p, role)
    session.add(Signature(proposal_id=p.id, person_id=signed.person_id, role=role.role, decision=decision,
                          reason=" ".join(reason.split())[:500], passkey_id=signed.passkey_id,
                          challenge=signed.challenge, authenticator_data=signed.authenticator_data,
                          client_data_json=signed.client_data_json, signature=signed.signature, **offline))
    session.flush()
    if decision == REJECT:
        p.status, p.reason, p.decided_at = REJECTED, " ".join(reason.split())[:500], now()
    elif left_of(session, p) == 0:
        p.status, p.decided_at = APPROVED, now()
    session.add(p)
    session.flush()
    if p.status == APPROVED:
        execute(session, p)
    return p


def reject(session: Session, proposal_id: str, credential: dict, settings: Settings, *, reason: str) -> Proposal:
    """`reject`: one office bearer's signed no, with the reason the group hears (`status_line`)."""
    return add_signature(session, proposal_id, credential, settings, decision=REJECT, reason=reason)


def _approver_roles(session: Session, p: Proposal) -> list[str]:
    return [s.role for s in signatures_of(session, p) if s.decision == APPROVE]


def left_of(session: Session, p: Proposal) -> int:
    """How many more yeses this proposal needs, by the count kept on it when it was made."""
    return left_to_sign(p.required_count, rule_for(p.kind).must_include, _approver_roles(session, p))


def _lock(session: Session, p: Proposal) -> Proposal:
    """Hold this proposal's row until the transaction ends, and read its status afresh: a second
    execute of the same proposal waits here, then finds it executed."""
    return session.exec(select(Proposal).where(Proposal.id == p.id).with_for_update()
                        .execution_options(populate_existing=True)).one()


def execute(session: Session, p: Proposal) -> Proposal:
    """`execute`: do the approved thing, once. Safe to retry, even at the same moment: the row is
    locked first, and an executed proposal is returned as it is."""
    if p.status == EXECUTED:
        return p
    session.add(p)
    session.flush()                     # what this session already decided is kept when the row is read again
    p = _lock(session, p)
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
    from ..voice.readback import to_words
    return Line(to_words(n), str(n))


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
    if kind == "withdrawal" and data.get("savings_type"):
        from ..ledger.fund_actions import savings_name
        return say("proposal_withdrawal_typed", name=_member_name(session, p.for_member_id),
                   savings=savings_name(data["savings_type"]), amount=data["amount"])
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
    if kind in ("bank_withdrawal", "bank_transfer"):
        from ..bank.transactions import describe_proposal
        return describe_proposal(session, p)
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
                   date=date_line(data["cutoff_date"], year=True))
    if kind in ("revoke_device", "recovery"):
        return say(f"proposal_{kind}", name=_person_name(session, data.get("person_id")),
                   reason=Line(data.get("reason", ""), data.get("reason", "")))
    if kind == "data_erasure":
        from ..trust.data_rights import describe_erasure
        return describe_erasure(session, p)
    if kind == "cif_loan":
        from ..federation.cif import describe as describe_cif
        return describe_cif(session, p)
    if kind == "office_bearers":
        names = [_member_name(session, data[r]) for r in ("president", "secretary", "treasurer")]
        return say("proposal_office_bearers", president=Line(*names[0]), secretary=Line(*names[1]),
                   treasurer=Line(*names[2]))
    return say(f"proposal_{kind}")


def needs_line(session: Session, p: Proposal) -> Line:
    left = left_of(session, p)
    return say("approval_needs", count=_count(left)) if left else say("approval_complete")


def status_line(session: Session, p: Proposal) -> Line:
    """Spoken on every phone involved: where the proposal stands now."""
    if p.status == WAITING:
        return needs_line(session, p)
    if p.status == DRAFT and p.needs_consent and not p.consent:
        return say("approval_waiting_consent", name=_member_name(session, p.for_member_id))
    if p.status in (REJECTED, FAILED) and p.reason:
        shown = json.loads(p.result or "{}").get("reason_show", p.reason)
        return say(f"proposal_status_{p.status}_because", reason=Line(p.reason, shown))
    return say(f"proposal_status_{p.status}")


def explain(session: Session, p: Proposal) -> Line:
    """`explain`, "kyun?": why the rules decided this. How many must sign and why; that the
    group's bylaws set the limit; her own "haan" and the group's resolution when they are needed;
    and, once decided, what decided it."""
    requirement = requirement_of(session, p)
    lines = [say(requirement.reason, count=_count(p.required_count))]
    if requirement.large_loan_from is not None:
        key = "approval_why_bylaws" if p.bylaws_version is not None else "approval_why_default_limit"
        lines.append(say(key, amount=requirement.large_loan_from))
        if p.required_count < requirement.count:
            lines.append(say("approval_why_fewer_free", count=_count(p.required_count)))
    elif p.required_count < requirement.count:      # MEETING_OPEN_SIGNATURES, for a demonstration
        lines.append(say("approval_why_demonstration", count=_count(p.required_count)))
    if p.needs_consent:
        lines.append(say("approval_why_consent", name=_member_name(session, p.for_member_id)))
    if requirement.resolution:
        lines.append(say("approval_why_resolution"))
    if p.status not in (DRAFT, WAITING):
        lines.append(status_line(session, p))
    return Line(" ".join(x.speak for x in lines), " ".join(x.show for x in lines))


# ---- Where it stands, for every phone involved ---------------------------------------------------

@dataclass(frozen=True)
class ProposalStatus:
    id: str
    kind: str
    status: str                 # draft | waiting | approved | executed | rejected | expired | cancelled | failed
    approvals: int
    left: int                   # yeses still needed (0 once decided)
    needs_consent: bool
    consented: bool
    line: Line                  # said on every phone involved
    expires_at: Any


def proposal_status(session: Session, p: Proposal) -> ProposalStatus:
    """`proposal_status`: where it stands, with the line every phone involved says."""
    refresh(session, p)
    approvals = len(_approver_roles(session, p))
    return ProposalStatus(p.id, p.kind, p.status, approvals, left_of(session, p) if p.status == WAITING else 0,
                          p.needs_consent, bool(p.consent), status_line(session, p), p.expires_at)


def involving(session: Session, group_id: str, person_id: str, *, open_only: bool = True) -> list[tuple[Proposal, str]]:
    """The proposals this person is part of, and how: she asked (requester), it is about her own
    money (member), or she is one of those who may sign it (signer). Open ones only, by default."""
    from ..identity.roles import roles_of

    expire_old(session, group_id)
    mine = {r.member_id for r in session.exec(select(Role).where(
        Role.person_id == person_id, Role.group_id == group_id, Role.ended_at.is_(None))).all()  # type: ignore[union-attr]
        if r.member_id}
    held = roles_of(session, person_id, group_id)
    query = select(Proposal).where(Proposal.group_id == group_id)
    if open_only:
        query = query.where(Proposal.status.in_(OPEN_STATUSES))  # type: ignore[attr-defined]
    out = []
    for p in session.exec(query.order_by(Proposal.created_at)).all():
        if p.requested_by == person_id:
            out.append((p, "requester"))
        elif p.for_member_id is not None and p.for_member_id in mine:
            out.append((p, "member"))
        elif held & set(json.loads(p.required_roles)):
            out.append((p, "signer"))
    return out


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
