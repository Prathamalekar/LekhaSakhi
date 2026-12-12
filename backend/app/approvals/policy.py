"""Who must sign what: one versioned rules table, with the group's bylaws where they set a limit.

`required_approvals(kind, payload, bylaws)` gives the roles, the count, whether the member the
money belongs to must say "haan" herself (member consent), and whether a group resolution is
needed. The bylaws in force on the day decide the large-loan limit (registry.Rules.large_loan_from);
without bylaws, registry's defaults apply. A proposal keeps the count, the rules version and the
bylaws version it was made with, so a later change never moves the goalposts on it.

Most rules need office bearers (president, secretary, treasurer), each on her own passkey.
Revoking a phone, recovering a lost one and verifying a cut-off sheet need two office bearers
*and* the group's CRP: a required role counts once, the rest of the count must be office bearers.
A proposal's requester, the member it is for, and the person it is about never sign it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from ..identity.roles import OFFICE_BEARER_ROLES

RULES_VERSION = "2026-12-12.1"
LARGE_LOAN = 10_000          # without bylaws: a loan this size or more needs all three office bearers


@dataclass(frozen=True)
class Rule:
    count: int                       # office-bearer signatures needed
    moves_money: bool                # True: needs an open meeting and a group that is not paused
    lasts: timedelta                 # unsigned after this, it expires
    roles: tuple[str, ...] = OFFICE_BEARER_ROLES
    must_include: tuple[str, ...] = ()   # roles that must be among the approvers
    consent: bool = False            # the member it is for says "haan" herself before anyone signs
    resolution: bool = False         # the payload carries the group's resolution, in words
    in_meeting: bool = True          # money that moves needs the group's open meeting (False: a VO's
                                     # executive decides between meetings; the quorum still signs)


DAY = timedelta(days=1)
WITH_CRP = (*OFFICE_BEARER_ROLES, "crp")
POLICY: dict[str, Rule] = {
    "meeting_open": Rule(3, moves_money=False, lasts=timedelta(hours=6)),
    "meeting_seal": Rule(3, moves_money=False, lasts=7 * DAY),
    "loan": Rule(2, moves_money=True, lasts=7 * DAY, consent=True),
    "withdrawal": Rule(2, moves_money=True, lasts=7 * DAY, consent=True),
    "deposit": Rule(1, moves_money=True, lasts=7 * DAY, consent=True),
    "correction": Rule(2, moves_money=True, lasts=7 * DAY),
    "group_payment": Rule(2, moves_money=True, lasts=7 * DAY),     # group money out of the cash box or bank
    "share_out": Rule(3, moves_money=True, lasts=14 * DAY),         # the year-end dividend (ledger.share_out)
    "settlement": Rule(2, moves_money=True, lasts=7 * DAY),         # a leaving member's final account
    "loan_reschedule": Rule(2, moves_money=False, lasts=7 * DAY, consent=True),   # new terms (loans.changes)
    "loan_write_off": Rule(3, moves_money=True, lasts=14 * DAY, resolution=True),  # all three and a resolution
    "group_loan_repayment": Rule(2, moves_money=True, lasts=7 * DAY),   # paying back the VO, CLF or bank
    "bank_withdrawal": Rule(2, moves_money=True, lasts=7 * DAY),    # bank to the cash box (bank.transactions)
    "bank_transfer": Rule(2, moves_money=True, lasts=7 * DAY),      # to another of the group's bank accounts
    "office_bearers": Rule(2, moves_money=False, lasts=7 * DAY, resolution=True),
    "pause_money": Rule(1, moves_money=False, lasts=DAY),
    "resume_money": Rule(2, moves_money=False, lasts=DAY),
    "revoke_device": Rule(3, moves_money=False, lasts=7 * DAY, roles=WITH_CRP, must_include=("crp",)),
    "recovery": Rule(3, moves_money=False, lasts=7 * DAY, roles=WITH_CRP, must_include=("crp",)),
    "cutoff": Rule(3, moves_money=False, lasts=14 * DAY, roles=WITH_CRP, must_include=("crp",)),
    "data_erasure": Rule(2, moves_money=False, lasts=7 * DAY),     # a member who left: her details, for good
    "cif_loan": Rule(2, moves_money=True, lasts=14 * DAY, in_meeting=False),   # a VO lends CIF to its SHG
}
MONEY_KINDS = frozenset(k for k, r in POLICY.items() if r.moves_money)


@dataclass(frozen=True)
class Requirement:
    count: int
    roles: tuple[str, ...]
    reason: str                      # a phrase key: why this many
    must_include: tuple[str, ...] = ()
    member_consent: bool = False     # she says "haan" herself first
    resolution: bool = False         # a group resolution in the payload
    bylaws_version: int | None = None
    large_loan_from: int | None = None   # the limit that made a loan large, when it did


def rule_for(kind: str) -> Rule:
    if kind not in POLICY:
        raise ValueError(f"no approval rule for {kind!r}")
    return POLICY[kind]


def required_approvals(kind: str, payload: dict, bylaws: Any = None, bylaws_version: int | None = None) -> Requirement:
    """`required_approvals`: who must sign this proposal and how many, whether she must consent and
    whether a resolution is needed, and why (spoken on "kyun?"). `bylaws` is the group's
    registry.Rules in force, or None for registry's defaults."""
    rule = rule_for(kind)
    common = {"member_consent": rule.consent, "resolution": rule.resolution, "bylaws_version": bylaws_version}
    limit = bylaws.large_loan_from if bylaws is not None else LARGE_LOAN
    if kind == "loan" and limit and int(payload.get("amount", 0)) >= limit:
        return Requirement(3, rule.roles, "why_large_loan", large_loan_from=limit, **common)
    return Requirement(rule.count, rule.roles, f"why_{kind}", rule.must_include, **common)


def left_to_sign(count: int, must_include: tuple[str, ...], approver_roles: list[str]) -> int:
    """How many more yeses: each required role once, and the rest from the other roles."""
    missing = sum(r not in approver_roles for r in must_include)
    others = sum(r not in must_include for r in approver_roles)
    return missing + max(count - len(must_include) - others, 0)


def still_needed(kind: str, payload: dict, approver_roles: list[str], bylaws: Any = None) -> int:
    need = required_approvals(kind, payload, bylaws)
    return left_to_sign(need.count, need.must_include, approver_roles)


def approved_by(kind: str, payload: dict, approver_roles: list[str], bylaws: Any = None) -> bool:
    """Enough yeses, including every role the rule must have."""
    return still_needed(kind, payload, approver_roles, bylaws) == 0
