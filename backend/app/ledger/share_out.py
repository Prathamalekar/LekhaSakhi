"""`propose_share_out`: the year-end dividend.

After a financial year is closed, its income less expenses sits in "surplus carried forward".
The share-out divides that surplus by the bylaw rule in force at the year end: in proportion to
each member's savings on the last day ("proportional"), or the same for every member with savings
("equal"). Shares are whole rupees: each gets her share rounded down, and the rupees left over go
one by one to the largest remainders, so the shares add up to the surplus exactly.

It is a proposal of three office bearers. When it executes, one entry declares each member's
dividend (surplus -> dividend payable, LokOS's dividend) and a second pays it, in cash from the
cash box or into her voluntary savings.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from sqlmodel import Session, select

from ..approvals.models import APPROVED, DRAFT, EXECUTED, WAITING, Proposal
from ..approvals.proposals import create_proposal, executor, payload_of
from ..core.errors import api_error, fail
from ..core.phrases import Line, count_line, say
from .accounts import CASH, SURPLUS, VOLUNTARY, accounts_by_code, dividend_code, savings_code
from .models import Period
from .positions import balance_of, positions
from .postings import DIVIDEND, credit, debit, post

PAID_IN = ("cash", "savings")
LIVE = (DRAFT, WAITING, APPROVED, EXECUTED)


def split(total: int, basis: dict[str, int]) -> dict[str, int]:
    """Whole-rupee shares of `total` in proportion to `basis`, adding up to `total` exactly."""
    weight = sum(basis.values())
    if total <= 0 or weight <= 0:
        return {}
    shares = {m: total * b // weight for m, b in basis.items()}
    left = total - sum(shares.values())
    by_remainder = sorted(basis, key=lambda m: (-(total * basis[m] % weight), m))
    for m in by_remainder[:left]:
        shares[m] += 1
    return shares


def _surplus(session: Session, group_id: str) -> int:
    account = accounts_by_code(session, group_id).get(SURPLUS)
    return balance_of(session, account) if account else 0


def propose_share_out(session: Session, group_id: str, year_start: date, *, requested_by: str,
                      meeting_id: str | None, paid_in: str = "cash") -> Proposal:
    """`propose_share_out`: the proposal with each member's share, for a closed year."""
    from ..registry.bylaws import Rules, bylaws_on, history

    if paid_in not in PAID_IN:
        fail("bad_paid_in", "ledger_share_out_paid_in", 422)
    year = session.exec(select(Period).where(Period.group_id == group_id, Period.kind == "year",
                                             Period.start == year_start)).first()
    if year is None:
        raise api_error("year_not_closed", "ledger_year_not_closed", 409)
    for p in session.exec(select(Proposal).where(Proposal.group_id == group_id, Proposal.kind == "share_out",
                                                 Proposal.status.in_(LIVE))).all():  # type: ignore[attr-defined]
        if payload_of(p)["year_start"] == year_start.isoformat():
            fail("share_out_exists", "ledger_share_out_exists", 409)
    total = _surplus(session, group_id)
    if total <= 0:
        fail("no_surplus", "ledger_no_surplus", 409)
    rule = (bylaws_on(session, group_id, year.end).rules if history(session, group_id) else Rules()).share_out
    savings = {m: p.savings_total for m, p in positions(session, group_id, year.end).items() if p.savings_total > 0}
    if not savings:
        fail("no_surplus", "ledger_no_surplus", 409)
    basis = savings if rule == "proportional" else dict.fromkeys(savings, 1)
    shares = split(total, basis)
    payload = {"year_start": year.start.isoformat(), "year_end": year.end.isoformat(), "total": total,
               "rule": rule, "paid_in": paid_in,
               "shares": [[m, shares[m], basis[m]] for m in sorted(shares) if shares[m]]}
    return create_proposal(session, group_id, "share_out", payload, requested_by=requested_by, meeting_id=meeting_id)


def describe_share_out(p: Proposal) -> Line:
    data = payload_of(p)
    return say("proposal_share_out", total=data["total"], members=count_line(len(data["shares"])))


@executor("share_out")
def _run(session: Session, p: Proposal) -> dict[str, Any]:
    data = payload_of(p)
    total, shares = int(data["total"]), [(m, int(a)) for m, a, _ in data["shares"]]
    if _surplus(session, p.group_id) < total:
        fail("surplus_changed", "ledger_share_out_changed", 409)
    declared = post(session, p.group_id, [debit(SURPLUS, total), *(credit(dividend_code(m), a) for m, a in shares)],
                    key=f"proposal:{p.id}:declare", kind=DIVIDEND, created_by=p.requested_by,
                    narration=f"Dividend declared for {data['year_start'][:4]}", meeting_id=p.meeting_id,
                    proposal_id=p.id)
    if data["paid_in"] == "cash":
        cash = accounts_by_code(session, p.group_id)[CASH]
        if balance_of(session, cash) < total:
            fail("not_enough_cash", "ledger_not_enough_cash", 409, amount=total)
        pay = [*(debit(dividend_code(m), a) for m, a in shares), credit(CASH, total)]
    else:
        pay = [*(debit(dividend_code(m), a) for m, a in shares),
               *(credit(savings_code(m, VOLUNTARY), a) for m, a in shares)]
    paid = post(session, p.group_id, pay, key=f"proposal:{p.id}:pay", kind=DIVIDEND, created_by=p.requested_by,
                narration=f"Dividend paid ({data['paid_in']})", meeting_id=p.meeting_id, proposal_id=p.id)
    return {"declared_entry_id": declared.id, "paid_entry_id": paid.id, "total": total, "members": len(shares)}
