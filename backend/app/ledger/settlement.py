"""`settle_member`: a leaving member's final account.

When she leaves (or dies), registry marks her settlement as due. The settlement is her savings of
every type plus her declared dividend, less her loan, the interest due on it and the fines she
has not paid. If that is more than zero, the group pays it to her (or her nominee) from the cash
box; if it is less, she must repay first and the app says how much. Surplus of a year not yet
closed is not part of it: it is shared at the year end.

It is a proposal of two office bearers. When it executes, the figures are checked again: if
anything changed since they were read out, nothing moves and it must be proposed again.
"""

from __future__ import annotations

from typing import Any

from sqlmodel import Session, select

from ..approvals.models import APPROVED, DRAFT, WAITING, Proposal
from ..approvals.proposals import _member_name, create_proposal, executor, payload_of
from ..core.errors import api_error, fail
from ..core.phrases import Line, say
from .accounts import CASH, FINE, INTEREST, accounts_by_code, dividend_code, loan_code, savings_code
from .dates import entry_day
from .positions import balance_of, position_of
from .postings import SETTLEMENT, Line as LedgerLine, credit, debit, post


def figures(session: Session, group_id: str, member_id: str) -> dict[str, Any]:
    """Her settlement figures, as they stand now."""
    pos = position_of(session, group_id, member_id, with_dues=True)
    savings = {kind: amount for kind, amount in sorted(pos.savings.items()) if amount}
    net = sum(savings.values()) + pos.dividend - pos.loan - pos.interest_due - pos.fines_due
    return {"savings": savings, "dividend": pos.dividend, "loan": pos.loan, "interest_due": pos.interest_due,
            "fines_due": pos.fines_due, "net": net}


def settle_member(session: Session, group_id: str, member_id: str, *, requested_by: str,
                  meeting_id: str | None) -> Proposal:
    """`settle_member`: the settlement proposal for a member who has left."""
    from ..models import Member

    member = session.get(Member, member_id)
    if member is None or member.group_id != group_id:
        raise api_error("unknown_member", "ledger_unknown_member", 404)
    if not member.settlement_pending:
        fail("not_leaving", "ledger_settlement_not_due", 409)
    if session.exec(select(Proposal).where(Proposal.group_id == group_id, Proposal.kind == "settlement",
                                           Proposal.for_member_id == member_id,
                                           Proposal.status.in_((DRAFT, WAITING, APPROVED)))).first():  # type: ignore[attr-defined]
        fail("settlement_exists", "ledger_settlement_exists", 409)
    data = figures(session, group_id, member_id)
    if data["net"] < 0:
        fail("settlement_owes", "ledger_settlement_owes", 409, name=_member_name(session, member_id),
             amount=-data["net"])
    return create_proposal(session, group_id, "settlement", data, requested_by=requested_by, meeting_id=meeting_id,
                           for_member_id=member_id)


def describe_settlement(session: Session, p: Proposal) -> Line:
    data = payload_of(p)
    return say("proposal_settlement", name=_member_name(session, p.for_member_id),
               savings=sum(data["savings"].values()) + data["dividend"],
               owed=data["loan"] + data["interest_due"] + data["fines_due"], net=data["net"])


def settlement_lines(member_id: str, data: dict[str, Any]) -> list[LedgerLine]:
    lines = [debit(savings_code(member_id, kind), amount) for kind, amount in data["savings"].items() if amount > 0]
    if data["dividend"] > 0:
        lines.append(debit(dividend_code(member_id), data["dividend"]))
    for code, amount in ((loan_code(member_id), data["loan"]), (INTEREST, data["interest_due"]),
                         (FINE, data["fines_due"]), (CASH, data["net"])):
        if amount > 0:
            lines.append(credit(code, amount))
    return lines


@executor("settlement")
def _run(session: Session, p: Proposal) -> dict[str, Any]:
    from ..registry.members import settlement_done

    data = payload_of(p)
    if figures(session, p.group_id, p.for_member_id) != data:
        fail("settlement_changed", "ledger_settlement_changed", 409)
    if data["net"] > balance_of(session, accounts_by_code(session, p.group_id)[CASH]):
        fail("not_enough_cash", "ledger_not_enough_cash", 409, amount=data["net"])
    lines = settlement_lines(p.for_member_id, data)
    entry = None
    if len(lines) >= 2:
        entry = post(session, p.group_id, lines, key=f"proposal:{p.id}", kind=SETTLEMENT, created_by=p.requested_by,
                     narration="Final settlement", meeting_id=p.meeting_id, member_id=p.for_member_id,
                     proposal_id=p.id)
    if entry is not None and data["loan"]:
        from ..loans.repayment import refresh_status
        refresh_status(session, p.group_id, p.for_member_id, entry_day(entry.created_at))
    settlement_done(session, p.for_member_id)
    return {"entry_id": entry.id if entry else None, "paid": data["net"]}
