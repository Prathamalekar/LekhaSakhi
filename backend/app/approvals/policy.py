"""Who must sign what: one versioned rules table. The group's bylaws will override the numbers
(the approvals stage that reads registry.bylaws_on); until then these defaults apply to every group.

Most rules need office bearers (president, secretary, treasurer), each on her own passkey.
Revoking a phone, recovering a lost one and verifying a cut-off sheet need two office bearers
*and* the group's CRP: a required role counts once, the rest of the count must be office bearers.
A proposal's requester, the member it is for, and the person it is about never sign it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

from ..identity.roles import OFFICE_BEARER_ROLES

RULES_VERSION = "2026-12-09.5"
LARGE_LOAN = 10_000          # a loan above this needs all three office bearers


@dataclass(frozen=True)
class Rule:
    count: int                       # office-bearer signatures needed
    moves_money: bool                # True: needs an open meeting and a group that is not paused
    lasts: timedelta                 # unsigned after this, it expires
    roles: tuple[str, ...] = OFFICE_BEARER_ROLES
    must_include: tuple[str, ...] = ()   # roles that must be among the approvers


DAY = timedelta(days=1)
WITH_CRP = (*OFFICE_BEARER_ROLES, "crp")
POLICY: dict[str, Rule] = {
    "meeting_open": Rule(3, moves_money=False, lasts=timedelta(hours=6)),
    "meeting_seal": Rule(3, moves_money=False, lasts=7 * DAY),
    "loan": Rule(2, moves_money=True, lasts=7 * DAY),
    "withdrawal": Rule(2, moves_money=True, lasts=7 * DAY),
    "deposit": Rule(1, moves_money=True, lasts=7 * DAY),
    "correction": Rule(2, moves_money=True, lasts=7 * DAY),
    "group_payment": Rule(2, moves_money=True, lasts=7 * DAY),     # group money out of the cash box or bank
    "share_out": Rule(3, moves_money=True, lasts=14 * DAY),         # the year-end dividend (ledger.share_out)
    "settlement": Rule(2, moves_money=True, lasts=7 * DAY),         # a leaving member's final account
    "loan_reschedule": Rule(2, moves_money=False, lasts=7 * DAY),   # new terms for what she owes (loans.changes)
    "loan_write_off": Rule(3, moves_money=True, lasts=14 * DAY),    # all three office bearers and a resolution
    "group_loan_repayment": Rule(2, moves_money=True, lasts=7 * DAY),   # paying back the VO, CLF or bank
    "office_bearers": Rule(2, moves_money=False, lasts=7 * DAY),
    "pause_money": Rule(1, moves_money=False, lasts=DAY),
    "resume_money": Rule(2, moves_money=False, lasts=DAY),
    "revoke_device": Rule(3, moves_money=False, lasts=7 * DAY, roles=WITH_CRP, must_include=("crp",)),
    "recovery": Rule(3, moves_money=False, lasts=7 * DAY, roles=WITH_CRP, must_include=("crp",)),
    "cutoff": Rule(3, moves_money=False, lasts=14 * DAY, roles=WITH_CRP, must_include=("crp",)),
}
MONEY_KINDS = frozenset(k for k, r in POLICY.items() if r.moves_money)


@dataclass(frozen=True)
class Requirement:
    count: int
    roles: tuple[str, ...]
    reason: str                      # a phrase key: why this many
    must_include: tuple[str, ...] = ()


def rule_for(kind: str) -> Rule:
    if kind not in POLICY:
        raise ValueError(f"no approval rule for {kind!r}")
    return POLICY[kind]


def required_approvals(kind: str, payload: dict) -> Requirement:
    """How many office bearers must sign this proposal, and why (spoken on "kyun?")."""
    rule = rule_for(kind)
    if kind == "loan" and int(payload.get("amount", 0)) > LARGE_LOAN:
        return Requirement(3, rule.roles, "why_large_loan")
    return Requirement(rule.count, rule.roles, f"why_{kind}", rule.must_include)


def still_needed(kind: str, payload: dict, approver_roles: list[str]) -> int:
    """How many more yeses: each required role once, and the rest from the other roles."""
    need = required_approvals(kind, payload)
    missing = sum(r not in approver_roles for r in need.must_include)
    others = sum(r not in need.must_include for r in approver_roles)
    return missing + max(need.count - len(need.must_include) - others, 0)


def approved_by(kind: str, payload: dict, approver_roles: list[str]) -> bool:
    """Enough yeses, including every role the rule must have."""
    return still_needed(kind, payload, approver_roles) == 0
