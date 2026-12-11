"""`open_dispute`, `resolve_dispute`: a member disagrees with her record.

She says what is wrong, on her own phone or through the bookkeeper; her words are kept as said.
If she names an entry, it must be one of hers. The dispute is settled in a meeting, in front of
everyone, and the decision is read aloud:

- "correct": the group finds her right. The entry is reversed by the usual correction proposal
  (meetings.propose_correction: two office bearers sign); the dispute is "correcting" until the
  proposal is carried out ("corrected"), and opens again if it is refused or expires.
- "explain": the record stands; the group's explanation, in its words, is what she hears.

If the group cannot settle it, or she does not accept its explanation, she may send it to her VO
(`escalate_dispute`): only she, since her words go with it. The VO's office bearers advise
(federation.disputes); the group still settles it in its own meeting, with the advice read out.
"""

from __future__ import annotations

from sqlmodel import Session, select

from ..approvals.models import CANCELLED, EXECUTED, EXPIRED, FAILED, REJECTED, Proposal
from ..core.errors import api_error, fail
from ..core.phrases import Line, say
from ..core.time import now
from ..ledger.models import JournalEntry
from ..models import Group, Member
from .models import OPEN, Dispute

CORRECTING, CORRECTED, EXPLAINED = "correcting", "corrected", "explained"
DECISIONS = ("correct", "explain")
GONE = (REJECTED, EXPIRED, CANCELLED, FAILED)
WORDS = 300


def _words(said: str) -> str:
    return " ".join(said.split())[:WORDS]


def _name(member: Member) -> tuple[str, str]:
    from ..meetings.turns import name_of
    return name_of(member)


def open_dispute(session: Session, member: Member, said: str, *, opened_by: str,
                 entry_id: str | None = None) -> tuple[Dispute, Line]:
    """`open_dispute`: her words, and the entry if she knows it."""
    words = _words(said)
    if not words:
        fail("words_needed", "dispute_words_needed", 422)
    if entry_id is not None:
        entry = session.get(JournalEntry, entry_id)
        if entry is None or entry.group_id != member.group_id:
            raise api_error("unknown_entry", "ledger_unknown_entry", 404)
        if entry.member_id != member.id:
            fail("not_her_entry", "dispute_not_hers", 409)
    dispute = Dispute(group_id=member.group_id, member_id=member.id, entry_id=entry_id, said=words,
                      opened_by=opened_by)
    session.add(dispute)
    session.flush()
    return dispute, say("dispute_opened", name=_name(member))


def refresh(session: Session, dispute: Dispute) -> Dispute:
    """A correction under way: done once carried out, open again if it went nowhere."""
    if dispute.status != CORRECTING or dispute.proposal_id is None:
        return dispute
    proposal = session.get(Proposal, dispute.proposal_id)
    if proposal is not None and proposal.status == EXECUTED:
        dispute.status, dispute.resolved_at = CORRECTED, proposal.executed_at or now()
    elif proposal is None or proposal.status in GONE:
        dispute.status, dispute.proposal_id, dispute.decision = OPEN, None, ""
        dispute.meeting_id, dispute.resolved_by, dispute.resolved_at = None, None, None
    else:
        return dispute
    session.add(dispute)
    session.flush()
    return dispute


def resolve_dispute(session: Session, dispute_id: str, decision: str, said: str, *,
                    resolved_by: str) -> tuple[Dispute, Line, Proposal | None]:
    """`resolve_dispute`: the group's decision, in an open meeting, read aloud."""
    from ..meetings.lifecycle import current_meeting
    from ..meetings.turns import propose_correction

    dispute = session.get(Dispute, dispute_id)
    if dispute is None:
        raise api_error("unknown_dispute", "dispute_unknown", 404)
    refresh(session, dispute)
    if dispute.status != OPEN:
        fail("dispute_settled", "dispute_settled", 409)
    if decision not in DECISIONS:
        fail("decision_unknown", "dispute_decision_unknown", 422)
    words = _words(said)
    if not words:
        fail("words_needed", "dispute_reason_needed", 422)
    meeting = current_meeting(session, dispute.group_id)
    if meeting is None or meeting.status != "open":
        raise api_error("needs_meeting", "dispute_needs_meeting", 409)
    member = session.get(Member, dispute.member_id)
    proposal = None
    if decision == "correct":
        if dispute.entry_id is None:
            fail("entry_needed", "dispute_entry_needed", 422)
        proposal = propose_correction(session, dispute.group_id, dispute.entry_id, words, requested_by=resolved_by)
        dispute.status, dispute.proposal_id = CORRECTING, proposal.id
        line = say("dispute_correcting", name=_name(member))
    else:
        dispute.status, dispute.resolved_at = EXPLAINED, now()
        line = say("dispute_explained", name=_name(member), reason=Line(words, words))
    dispute.decision, dispute.decision_said, dispute.meeting_id, dispute.resolved_by = \
        decision, words, meeting.id, resolved_by
    session.add(dispute)
    session.flush()
    return dispute, line, proposal


def disputes_of(session: Session, group_id: str, member_id: str | None = None,
                open_only: bool = False) -> list[Dispute]:
    query = select(Dispute).where(Dispute.group_id == group_id)
    if member_id:
        query = query.where(Dispute.member_id == member_id)
    rows = [refresh(session, d) for d in session.exec(query.order_by(Dispute.opened_at.desc())).all()]  # type: ignore[attr-defined]
    return [d for d in rows if d.status in (OPEN, CORRECTING)] if open_only else rows


def escalate_dispute(session: Session, dispute_id: str, said: str, *, by: str) -> tuple[Dispute, Line]:
    """She sends her dispute to her VO, with why. An explained one opens again, to be settled anew."""
    dispute = session.get(Dispute, dispute_id)
    if dispute is None:
        raise api_error("unknown_dispute", "dispute_unknown", 404)
    refresh(session, dispute)
    if dispute.status not in (OPEN, EXPLAINED) or dispute.escalated_to is not None:
        fail("dispute_settled", "dispute_not_escalatable", 409)
    words = _words(said)
    if not words:
        fail("words_needed", "dispute_reason_needed", 422)
    group = session.get(Group, dispute.group_id)
    if group is None or group.parent_id is None:
        fail("no_vo", "dispute_no_vo", 409)
    if dispute.status == EXPLAINED:
        dispute.status, dispute.decision, dispute.decision_said = OPEN, "", ""
        dispute.meeting_id, dispute.resolved_by, dispute.resolved_at = None, None, None
    dispute.escalated_to, dispute.escalated_at, dispute.escalation_said = group.parent_id, now(), words
    session.add(dispute)
    session.flush()
    return dispute, say("dispute_escalated", name=_name(session.get(Member, dispute.member_id)))
