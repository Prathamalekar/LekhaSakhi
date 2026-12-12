"""`data_request`: her rights over her data, all by voice.

- access: everything kept about her, in one answer: profile (her KYC number only as its last four
  digits), name variants, consents, savings and loans, disputes and earlier requests.
- correction: her profile is put right (registry.update_member), after the change is read back
  and she says "haan".
- nominee: who receives her money if she dies; read back, then her "haan".
- erasure: her personal details are removed for good, but only once she has left (or died) and
  her final account is settled, and only when two office bearers approve (proposal
  "data_erasure"). Her money records stay, under her id, as the books and the law need: journal
  entries, the signed events phones sent, approved meeting notes and seals, her consent rows.
  What goes: her profile's personal fields and name variants (registry.erase_member), her PIN,
  voiceprint and any person record that was only her (identity.erase_identity), her words in loan
  requests (loans.erase_words) and in meeting transcripts.

Every request is a data_request row: its kind, her words, what came of it and which fields it
touched (never their values).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from sqlmodel import Session, select

from ..approvals.models import OPEN_STATUSES, Proposal
from ..approvals.proposals import create_proposal, executor, payload_of
from ..core.errors import api_error, fail
from ..core.phrases import Line, say
from ..core.settings import Settings
from ..core.time import now
from ..identity.consent import erase_identity, latest
from ..ledger.positions import position_of
from ..loans.models import Loan
from ..loans.requests import erase_words
from ..models import Member, Utterance
from ..registry.members import ERASED_DEVANAGARI, LEAVING, erase_member, update_member
from .disputes import disputes_of
from .models import DataRequest

KINDS = ("access", "correction", "nominee", "erasure")
DONE, WAITING, REFUSED = "done", "waiting", "refused"
CORRECTABLE = ("relation_name", "relation_type", "gender", "date_of_birth", "age_years", "language", "phones",
               "insurance_type", "insurance_valid_until")
NOMINEE = ("nominee_name", "nominee_relation")


@dataclass(frozen=True)
class RequestResult:
    request: DataRequest
    line: Line
    data: dict[str, Any] | None = None       # access: what is kept about her
    proposal: Proposal | None = None         # erasure: what the office bearers sign


def _name(member: Member) -> tuple[str, str]:
    from ..meetings.turns import name_of
    return name_of(member)


def _said(said: str, *, must_be_yes: bool) -> str:
    from ..voice.parse.intents import YES, yes_no

    words = " ".join(said.split())[:200]
    if not words:
        fail("words_needed", "data_request_words_needed", 422)
    if must_be_yes and yes_no(words) != YES:
        fail("not_yes", "data_request_not_yes", 422)
    return words


def _record(session: Session, member: Member, kind: str, said: str, status: str, by: str,
            detail: dict | None = None, proposal_id: str | None = None) -> DataRequest:
    row = DataRequest(group_id=member.group_id, member_id=member.id, kind=kind, said=said, status=status,
                      detail=json.dumps(detail or {}, sort_keys=True), proposal_id=proposal_id, created_by=by,
                      done_at=now() if status == DONE else None)
    session.add(row)
    session.flush()
    return row


def what_is_kept(session: Session, member: Member) -> dict[str, Any]:
    """Access: what Lekha Sakhi keeps about her."""
    from ..registry.members import variants_by_member

    profile = {k: getattr(member, k) for k in (
        "name_roman", "name_devanagari", "relation_name", "relation_type", "gender", "date_of_birth", "age_years",
        "language", "kyc_document_type", "kyc_id_type", "kyc_id_last4", "insurance_type", "insurance_valid_until",
        "cadre_category", "cadre_role", "nominee_name", "nominee_relation", "joined_on", "left_on", "status",
        "lokos_code")}
    profile["phones"] = json.loads(member.phones or "[]")
    position = position_of(session, member.group_id, member.id)
    loans = session.exec(select(Loan).where(Loan.member_id == member.id).order_by(Loan.disbursed_on)).all()
    return {
        "profile": {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in profile.items()},
        "name_variants": variants_by_member(session, member.group_id).get(member.id, []),
        "consents": [{"purpose": p, "answer": c.action, "notice_version": c.notice_version,
                      "at": c.created_at.isoformat()} for p, c in sorted(latest(session, member.id).items())],
        "savings": dict(position.savings), "loan_outstanding": position.loan,
        "loans": [{"id": l.id, "amount": l.amount, "disbursed_on": l.disbursed_on.isoformat(), "status": l.status}
                  for l in loans],
        "disputes": [{"id": d.id, "status": d.status, "said": d.said, "opened_at": d.opened_at.isoformat()}
                     for d in disputes_of(session, member.group_id, member.id)],
        "requests": [{"kind": r.kind, "status": r.status, "at": r.created_at.isoformat()}
                     for r in session.exec(select(DataRequest).where(DataRequest.member_id == member.id)
                                           .order_by(DataRequest.created_at)).all()],
    }


def erasure_allowed(session: Session, member: Member) -> None:
    """Only once she has left (or died) and nothing is owed either way."""
    position = position_of(session, member.group_id, member.id)
    if member.status not in LEAVING or member.settlement_pending or position.savings_total or position.loan:
        fail("erasure_not_yet", "data_erasure_not_yet", 409)


def _changes(changes: dict[str, Any] | None, allowed: tuple[str, ...]) -> dict[str, Any]:
    clean = dict(changes or {})
    if not clean or any(k not in allowed for k in clean):
        fail("fields_not_allowed", "data_request_fields", 422)
    return clean


def data_request(session: Session, member: Member, kind: str, said: str, *, requested_by: str,
                 changes: dict[str, Any] | None = None, settings: Settings | None = None) -> RequestResult:
    """`data_request`: one of her rights, recorded with her words."""
    if kind not in KINDS:
        fail("request_unknown", "data_request_unknown", 422)
    if member.name_devanagari == ERASED_DEVANAGARI:
        fail("member_erased", "data_member_erased", 409)
    name = _name(member)
    if kind == "access":
        words = _said(said, must_be_yes=False)
        data = what_is_kept(session, member)
        row = _record(session, member, kind, words, DONE, requested_by, {"parts": sorted(data)})
        return RequestResult(row, say("data_access_ready", name=name), data=data)

    words = _said(said, must_be_yes=True)
    if kind in ("correction", "nominee"):
        clean = _changes(changes, CORRECTABLE + ("name_roman", "name_devanagari") if kind == "correction" else NOMINEE)
        if kind == "nominee" and not " ".join(str(clean.get("nominee_name", "")).split()):
            fail("nominee_needed", "data_nominee_needed", 422)
        names = {k: clean.pop(k) for k in ("name_roman", "name_devanagari") if k in clean}
        changed = update_member(session, member, clean, settings=settings, changed_by=requested_by, **names)
        row = _record(session, member, kind, words, DONE, requested_by, {"fields": changed})
        if kind == "nominee":
            nominee = member.nominee_name
            return RequestResult(row, say("data_nominee_set", name=name, nominee=Line(nominee, nominee)))
        return RequestResult(row, say("data_corrected", name=name))

    erasure_allowed(session, member)
    pending = session.exec(select(Proposal).where(Proposal.for_member_id == member.id, Proposal.kind == "data_erasure",
                                                  Proposal.status.in_(OPEN_STATUSES))).first()  # type: ignore[attr-defined]
    if pending is not None:
        fail("erasure_waiting", "data_erasure_waiting", 409)
    row = _record(session, member, kind, words, WAITING, requested_by)
    proposal = create_proposal(session, member.group_id, "data_erasure", {"member_id": member.id, "request_id": row.id},
                               requested_by=requested_by, for_member_id=member.id)
    row.proposal_id = proposal.id
    session.add(row)
    session.flush()
    return RequestResult(row, say("data_erasure_proposed", name=name), proposal=proposal)


def requests_of(session: Session, member_id: str) -> list[DataRequest]:
    return list(session.exec(select(DataRequest).where(DataRequest.member_id == member_id)
                             .order_by(DataRequest.created_at.desc())).all())  # type: ignore[attr-defined]


def _erase_transcripts(session: Session, member_id: str) -> int:
    rows = session.exec(select(Utterance).where(Utterance.member_id == member_id)).all()
    for row in rows:
        row.text, row.alternatives = "", "[]"
        session.add(row)
    session.flush()
    return len(rows)


@executor("data_erasure")
def _erase(session: Session, p: Proposal) -> dict:
    data = payload_of(p)
    member = session.get(Member, data["member_id"])
    if member is None:
        raise api_error("unknown_member", "ledger_unknown_member", 404)
    erasure_allowed(session, member)
    done = {"member": erase_member(session, member), "identity": erase_identity(session, member.id),
            "loan_requests": erase_words(session, member.id), "transcripts": _erase_transcripts(session, member.id)}
    row = session.get(DataRequest, data["request_id"])
    if row is not None:
        row.status, row.done_at = DONE, now()
        row.detail = json.dumps({"erased": ["profile", "name_variants", "pin", "voiceprint", "loan_request_words",
                                            "transcripts"]}, sort_keys=True)
        session.add(row)
    session.flush()
    return done


def describe_erasure(session: Session, p: Proposal) -> Line:
    member = session.get(Member, p.for_member_id)
    return say("proposal_data_erasure", name=_name(member) if member else ("", ""))


def row_dict(row: DataRequest) -> dict[str, Any]:
    return {"id": row.id, "member_id": row.member_id, "kind": row.kind, "said": row.said, "status": row.status,
            "detail": json.loads(row.detail), "proposal_id": row.proposal_id, "created_at": row.created_at,
            "done_at": row.done_at}
