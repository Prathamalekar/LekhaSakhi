"""Money paid out of, or into, a member's accounts outside her turn: savings handed back, or
savings added; and the fund checks a loan shares (a loan itself is paid out by loans.disburse).
Only the approvals executor runs these, after the office bearers have signed; the rules are
checked again with today's balances at that moment.
"""

from __future__ import annotations

from typing import Any

from sqlmodel import Session

from ..approvals.models import Proposal
from ..approvals.proposals import executor, payload_of
from ..core.errors import ApiError
from ..core.phrases import Line, say
from .engine import LOAN, Balance, FundPlan, plan_fund_action
from .positions import group_totals, position_of
from .postings import fund_action_lines, post


def refusal(plan: FundPlan, name: tuple[str, str]) -> Line:
    """Why a fund action cannot be done, said with its reason."""
    if "above_max" in plan.problems:
        return say("action_too_big")
    if "zero_amount" in plan.problems:
        return say("action_need_amount")
    if "not_enough_savings" in plan.problems:
        return say("action_not_enough_savings", name=name, savings=plan.balance_before.savings_total)
    return say("action_not_enough_fund", fund=max(plan.fund_before, 0), amount=plan.amount)


def plan_for(session: Session, group_id: str, member_id: str, kind: str, amount: int) -> FundPlan:
    position = position_of(session, group_id, member_id)
    return plan_fund_action(kind, amount, Balance(position.savings_total, position.loan),
                            group_totals(session, group_id).cash)


def _run(session: Session, p: Proposal) -> dict[str, Any]:
    from ..approvals.proposals import _member_name

    amount = int(payload_of(p)["amount"])
    plan = plan_for(session, p.group_id, p.for_member_id, p.kind, amount)
    if plan.problems:
        line = refusal(plan, _member_name(session, p.for_member_id))
        raise ApiError(409, plan.problems[0], line.show, speak=line.speak, show=line.show)
    entry = post(session, p.group_id, fund_action_lines(p.kind, p.for_member_id, amount), key=f"proposal:{p.id}",
                 kind=p.kind, created_by=p.requested_by, narration=f"Approved {p.kind}", meeting_id=p.meeting_id,
                 member_id=p.for_member_id, proposal_id=p.id)
    after = plan.balance_after
    return {"entry_id": entry.id, "savings_after": after.savings_total, "loan_after": after.loan_principal,
            "fund_after": plan.fund_after, "loan": p.kind == LOAN}


for _kind in ("withdrawal", "deposit"):
    executor(_kind)(_run)
