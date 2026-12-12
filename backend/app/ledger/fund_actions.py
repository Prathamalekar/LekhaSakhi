"""Money paid out of, or into, a member's accounts outside her turn: savings handed back, or
savings added; and the fund checks a loan shares (a loan itself is paid out by loans.disburse).
Only the approvals executor runs these, after the office bearers have signed; the rules are
checked again with today's balances at that moment.
"""

from __future__ import annotations

from typing import Any

from sqlmodel import Session

from ..approvals.models import Proposal
from ..approvals.proposals import create_proposal, executor, payload_of
from ..core.errors import ApiError, fail
from ..core.money import rupees
from ..core.phrases import Line, say
from .accounts import COMPULSORY
from .engine import LOAN, WITHDRAWAL, Balance, FundPlan, plan_fund_action
from .positions import group_totals, position_of
from .postings import fund_action_lines, post

# The savings a member may take back, each with its spoken name (savings_type_<type>).
WITHDRAWABLE = ("compulsory", "voluntary", "health_savings", "food_security_savings")


def refusal(plan: FundPlan, name: tuple[str, str]) -> Line:
    """Why a fund action cannot be done, said with its reason."""
    if "above_max" in plan.problems:
        return say("action_too_big")
    if "zero_amount" in plan.problems:
        return say("action_need_amount")
    if "not_enough_savings" in plan.problems:
        return say("action_not_enough_savings", name=name, savings=plan.balance_before.savings_total)
    return say("action_not_enough_fund", fund=max(plan.fund_before, 0), amount=plan.amount)


def plan_for(session: Session, group_id: str, member_id: str, kind: str, amount: int,
             savings_type: str | None = None) -> FundPlan:
    """A withdrawal from one type of savings is checked against that type's balance only."""
    position = position_of(session, group_id, member_id)
    savings = position.savings.get(savings_type, 0) if savings_type else position.savings_total
    return plan_fund_action(kind, amount, Balance(savings, position.loan), group_totals(session, group_id).cash)


def savings_name(savings_type: str) -> Line:
    if savings_type not in WITHDRAWABLE:
        fail("savings_type_unknown", "savings_type_unknown", 422)
    return say(f"savings_type_{savings_type}")


def _refuse(plan: FundPlan, name: tuple[str, str], savings_type: str | None) -> Line:
    if savings_type and "not_enough_savings" in plan.problems and "above_max" not in plan.problems:
        return say("action_not_enough_typed_savings", name=name, savings=savings_name(savings_type),
                   amount=plan.balance_before.savings_total)
    return refusal(plan, name)


def propose_withdrawal(session: Session, group_id: str, member_id: str, amount: int, savings_type: str, *,
                       meeting_id: str, requested_by: str, id: str | None = None) -> Proposal:
    """`propose_withdrawal`: savings handed back from one type of her savings. A draft until she
    says "haan" herself (her consent), then two office bearers sign; the executor checks again."""
    from ..approvals.proposals import _member_name

    rupees(amount, "amount")
    savings_name(savings_type)
    plan = plan_for(session, group_id, member_id, WITHDRAWAL, amount, savings_type)
    if plan.problems:
        line = _refuse(plan, _member_name(session, member_id), savings_type)
        raise ApiError(409, plan.problems[0], line.show, speak=line.speak, show=line.show)
    return create_proposal(session, group_id, WITHDRAWAL,
                           {"member_id": member_id, "amount": amount, "savings_type": savings_type},
                           requested_by=requested_by, meeting_id=meeting_id, for_member_id=member_id, id=id)


def _run(session: Session, p: Proposal) -> dict[str, Any]:
    from ..approvals.proposals import _member_name

    data = payload_of(p)
    amount = int(data["amount"])
    savings_type = data.get("savings_type") if p.kind == WITHDRAWAL else None
    plan = plan_for(session, p.group_id, p.for_member_id, p.kind, amount, savings_type)
    if plan.problems:
        line = _refuse(plan, _member_name(session, p.for_member_id), savings_type)
        raise ApiError(409, plan.problems[0], line.show, speak=line.speak, show=line.show)
    lines = fund_action_lines(p.kind, p.for_member_id, amount, savings_type or COMPULSORY)
    entry = post(session, p.group_id, lines, key=f"proposal:{p.id}",
                 kind=p.kind, created_by=p.requested_by, narration=f"Approved {p.kind}", meeting_id=p.meeting_id,
                 member_id=p.for_member_id, proposal_id=p.id)
    after = plan.balance_after
    return {"entry_id": entry.id, "savings_after": after.savings_total, "loan_after": after.loan_principal,
            "fund_after": plan.fund_after, "loan": p.kind == LOAN}


for _kind in ("withdrawal", "deposit"):
    executor(_kind)(_run)
