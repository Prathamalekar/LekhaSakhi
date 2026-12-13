"""Who may call which route: one rule for every /api route, checked before the route runs.

Row-level security already limits a request to the person's groups. This adds what she may do
inside her group. Each rule names an action from identity.roles.PERMISSIONS (or "signed_in" or
"admin"), which record names the group, and how to find the member a request is about, so a
member may read her own balance, loans and proposals and nobody else's.

A route with no rule here is refused, and tests/identity/test_access.py fails, so a new route
cannot ship without deciding who may call it.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from fastapi import Depends, Request
from sqlmodel import Session

from ..approvals.models import Proposal
from ..bank.models import BankStatementLine, BankTask, BankTransaction, UpiRequest
from ..core.errors import fail
from ..federation.models import CifLoan, CifPayment
from ..identity import Person, current_person
from ..identity.models import Device, Recovery, Role
from ..identity.roles import can, own_members
from ..ledger.models import Seal
from ..loans.models import GroupLoan, Loan, LoanRequest
from ..meetings.models import GroupTransaction, PracticeMeeting, Turn
from ..livelihoods.models import IncomeEntry, LivelihoodPlan
from ..models import Group, Meeting, Member, Transaction
from ..notify.models import Preference
from ..planner.models import Goal
from ..registry.models import BankAccount, CutoffSheet, ProfileConflict
from ..trust.models import Dispute, TrustFlag
from .common import get_session, the_group

SIGNED_IN = "signed_in"     # anyone signed in; nothing of a group's
OWN = "own"                 # only she herself (her goals, her income diary): no role sees another's
ADMIN = "admin"             # the local development user only (DEV_SIGN_IN, localhost)

# The record a path id names, and its id parameter: its group is the group the rule is checked in.
RECORDS: dict[str, tuple[type, str]] = {
    "meeting": (Meeting, "meeting_id"),
    "member": (Member, "member_id"),
    "group": (Group, "group_id"),
    "group_transaction": (GroupTransaction, "row_id"),
    "practice": (PracticeMeeting, "practice_id"),
    "transaction": (Transaction, "transaction_id"),
    "turn": (Turn, "turn_id"),
    "proposal": (Proposal, "proposal_id"),
    "action": (Proposal, "action_id"),
    "loan": (Loan, "loan_id"),
    "loan_request": (LoanRequest, "request_id"),
    "group_loan": (GroupLoan, "group_loan_id"),
    "bank_account": (BankAccount, "account_id"),
    "bank_transaction": (BankTransaction, "row_id"),
    "bank_row": (BankStatementLine, "row_id"),
    "bank_task": (BankTask, "task_id"),
    "upi_request": (UpiRequest, "request_id"),
    "device": (Device, "device_id"),
    "recovery": (Recovery, "recovery_id"),
    "role": (Role, "role_id"),
    "seal": (Seal, "seal_id"),
    "cutoff_sheet": (CutoffSheet, "sheet_id"),
    "trust_flag": (TrustFlag, "flag_id"),
    "dispute": (Dispute, "dispute_id"),
    "goal": (Goal, "goal_id"),
    "income_entry": (IncomeEntry, "entry_id"),
    "livelihood_plan": (LivelihoodPlan, "plan_id"),
    "notify_preference": (Preference, "preference_id"),
    "profile_conflict": (ProfileConflict, "conflict_id"),
    "cif": (CifLoan, "cif_id"),                     # its group is the VO that lends
    "cif_payment": (CifPayment, "payment_id"),
}


@dataclass(frozen=True)
class Rule:
    action: str                 # an identity.roles action, SIGNED_IN or ADMIN
    of: str | None = None       # a RECORDS key: the record whose group this is; else the request's group
    own: str | None = None      # her own is also allowed: a RECORDS key (its member) or "query" (?member_id=)


def _r(action: str, of: str | None = None, own: str | None = None) -> Rule:
    return Rule(action, of, own)


RUN, READ, PEOPLE, BOOKS = "run_meeting", "read_group", "manage_people", "see_books"

# "METHOD /path", as each routes file declares it (without the /api prefix).
RULES: dict[str, Rule] = {
    # config, phrases, languages: nothing of a group's
    "GET /config": _r(SIGNED_IN),
    "GET /phrases": _r(SIGNED_IN),
    "GET /voice/languages": _r(SIGNED_IN),
    "GET /help": _r(SIGNED_IN),
    "GET /help/screens/{screen}": _r(SIGNED_IN),
    "GET /help/lessons/{topic}": _r(SIGNED_IN),
    "GET /help/whats-new": _r(SIGNED_IN),
    "POST /voice/route": _r(SIGNED_IN),           # her sentence only; no group's data
    "GET /consent-notice": _r(SIGNED_IN),
    "GET /locations": _r(SIGNED_IN),
    "GET /me": _r(SIGNED_IN),

    # The group: members with balances for those who run the meeting; totals with no names for all
    "GET /group": _r(BOOKS),                    # every member's balance: the books' keepers and the CRP
    "POST /group": _r(PEOPLE),
    "GET /group/totals": _r(READ),

    # Meetings
    "POST /meetings": _r(RUN),
    "POST /meetings/{meeting_id}/open-with-reason": _r(RUN, "meeting"),
    "GET /meetings": _r(READ),
    "GET /meetings/plan": _r(READ),
    "GET /meetings/{meeting_id}": _r(READ, "meeting"),
    "PUT /meetings/{meeting_id}/attendance": _r(RUN, "meeting"),
    "POST /meetings/{meeting_id}/attendance/marks": _r(RUN, "meeting"),
    "GET /meetings/{meeting_id}/attendance": _r(READ, "meeting"),
    "GET /meetings/{meeting_id}/agenda": _r(RUN, "meeting"),           # every member's dues
    "GET /meetings/{meeting_id}/dues/{member_id}": _r(RUN, "meeting", own="member"),
    "POST /meetings/{meeting_id}/group-transactions": _r(RUN, "meeting"),
    "GET /meetings/{meeting_id}/group-transactions": _r(READ, "meeting"),
    "POST /group-transactions/{row_id}/confirm": _r(RUN, "group_transaction"),
    "GET /meetings/{meeting_id}/summary": _r(BOOKS, "meeting"),        # who paid, by name
    "POST /meetings/{meeting_id}/cash-count": _r(RUN, "meeting"),
    "POST /meetings/{meeting_id}/close": _r(RUN, "meeting"),
    "GET /meetings/{meeting_id}/totals": _r(READ, "meeting"),
    "POST /meetings/{meeting_id}/seal": _r(RUN, "meeting"),
    "GET /meetings/{meeting_id}/export.csv": _r(BOOKS, "meeting"),     # the same names and amounts as the summary
    "POST /meetings/{meeting_id}/withdrawals": _r(RUN, "meeting"),   # she consents on /proposals/{id}/consent
    "POST /practice-meetings": _r(READ),
    "GET /practice-meetings/{practice_id}": _r(READ, "practice"),
    "POST /practice-meetings/{practice_id}/turns": _r(READ, "practice"),
    "POST /practice-meetings/{practice_id}/confirm": _r(READ, "practice"),
    "POST /practice-meetings/{practice_id}/end": _r(READ, "practice"),

    # Turns, what was heard, and the meeting's record
    "POST /understand": _r(RUN),
    "POST /transactions": _r(RUN),
    "POST /transactions/{transaction_id}/confirm": _r(RUN, "transaction"),
    "POST /transactions/{transaction_id}/correct": _r(RUN, "transaction"),
    "POST /meetings/{meeting_id}/turns": _r(RUN, "meeting"),
    "GET /turns/{turn_id}": _r(RUN, "turn"),
    "POST /turns/{turn_id}/record": _r(RUN, "turn"),
    "POST /turns/{turn_id}/confirm": _r(RUN, "turn"),
    "POST /turns/{turn_id}/correct": _r(RUN, "turn"),
    "GET /rechecks": _r(BOOKS),                         # the server referee's marks (her words read again)
    "POST /turns/{turn_id}/recheck/clear": _r(RUN, "turn"),
    "POST /stt": _r(READ),
    "POST /tts": _r(READ),
    "POST /meetings/{meeting_id}/dictate": _r(RUN, "meeting"),
    "POST /meetings/{meeting_id}/utterances": _r(RUN, "meeting"),
    "GET /meetings/{meeting_id}/utterances": _r(RUN, "meeting"),
    "POST /meetings/{meeting_id}/notes/draft": _r(RUN, "meeting"),
    "GET /meetings/{meeting_id}/notes": _r(READ, "meeting"),
    "GET /meetings/{meeting_id}/notes/readback": _r(READ, "meeting"),
    "POST /meetings/{meeting_id}/notes/sections/{key}/approve": _r(RUN, "meeting"),
    "POST /meetings/{meeting_id}/notes/items/{item_id}/correct": _r(RUN, "meeting"),
    "POST /meetings/{meeting_id}/notes/approve": _r(RUN, "meeting"),
    "GET /meetings/{meeting_id}/notes/export": _r(READ, "meeting"),
    "POST /assistant/ask": _r(RUN),
    "POST /assistant/actions/{action_id}/answer": _r(RUN, "action", own="action"),

    # Members
    "GET /members/{member_id}/balance": _r(BOOKS, "member", own="member"),
    "POST /members/{member_id}/balance-call": _r(BOOKS, "member", own="member"),   # rings her own phone only
    "GET /messages": _r(READ),                          # ids and statuses, never the words
    "GET /members/{member_id}/message-preferences": _r(PEOPLE, "member", own="member"),
    "POST /members/{member_id}/message-preferences": _r(PEOPLE, "member", own="member"),   # she, or helped
    "POST /notify/preferences/{preference_id}/answer": _r(PEOPLE, "notify_preference", own="notify_preference"),
    "GET /members/{member_id}/passbook": _r(BOOKS, "member", own="member"),
    "GET /members/{member_id}/passbook.pdf": _r(BOOKS, "member", own="member"),
    "GET /meetings/{meeting_id}/minutes.pdf": _r(BOOKS, "meeting"),
    "GET /reports/annual-accounts.pdf": _r(BOOKS),
    "GET /reports/scorecard": _r(READ),
    "GET /reports/monthly": _r(READ),
    "GET /reports/monthly.pdf": _r(BOOKS),
    "GET /reports/audit-pack.pdf": _r(BOOKS),
    "GET /reports/linkage-pack.pdf": _r(BOOKS),
    "POST /members": _r(PEOPLE),
    "DELETE /members/{member_id}": _r(PEOPLE, "member"),

    # People, roles, phones, consent and recovery (the route also checks her own phone)
    "GET /office-bearers": _r(READ),
    "PUT /office-bearers": _r(PEOPLE),
    "POST /office-bearers/proposals": _r(PEOPLE),
    # a signer's fingerprint, in whichever group she signs (an SHG, or a VO or CLF): the route checks
    # that the one asking manages people there (routes/people._signer)
    "POST /people/{person_id}/passkeys/options": _r(SIGNED_IN),
    "POST /people/{person_id}/passkeys": _r(SIGNED_IN),
    "POST /people": _r(PEOPLE),
    "GET /roles": _r(READ),
    "POST /people/{person_id}/roles": _r(PEOPLE),
    "POST /roles/{role_id}/end": _r(PEOPLE, "role"),
    "POST /devices": _r(READ),                          # her own phone; any other needs manage_people
    "POST /enrolments": _r(PEOPLE),                     # a code that binds a new phone (S4)
    "GET /devices": _r(READ),                           # her own phones; anyone's needs manage_people
    "POST /devices/{device_id}/revocations": _r(READ, "device"),   # her own lost phone, or manage_people
    "GET /members/{member_id}/consents": _r(PEOPLE, "member", own="member"),
    "POST /members/{member_id}/consents": _r(PEOPLE, "member"),
    "POST /members/{member_id}/consents/{purpose}/withdraw": _r(PEOPLE, "member"),
    "PUT /members/{member_id}/pin": _r(PEOPLE, "member"),
    "POST /members/{member_id}/pin/check": _r(RUN, "member"),
    "POST /members/{member_id}/voiceprint": _r(PEOPLE, "member"),
    "POST /members/{member_id}/voiceprint/check": _r(RUN, "member"),
    "POST /members/{member_id}/aadhaar-check": _r(PEOPLE, "member"),
    "POST /recoveries": _r(PEOPLE),
    "GET /recoveries/{recovery_id}": _r(PEOPLE, "recovery"),
    "POST /recoveries/{recovery_id}/finish": _r(PEOPLE, "recovery"),

    # Proposals: signing is proved by her passkey (approvals.add_signature)
    "GET /proposals": _r(BOOKS),
    "GET /proposals/mine": _r(SIGNED_IN),           # only what she is part of, in each of her groups
    "GET /proposals/{proposal_id}": _r(BOOKS, "proposal", own="proposal"),
    "GET /proposals/{proposal_id}/why": _r(BOOKS, "proposal", own="proposal"),
    "GET /proposals/{proposal_id}/status": _r(BOOKS, "proposal", own="proposal"),
    "POST /proposals/{proposal_id}/consent": _r(RUN, "proposal", own="proposal"),
    "POST /proposals/{proposal_id}/signatures/options": _r(READ, "proposal"),
    "POST /proposals/{proposal_id}/signatures": _r(READ, "proposal"),
    "POST /proposals/{proposal_id}/execute": _r(RUN, "proposal"),
    "POST /proposals/{proposal_id}/cancel": _r(RUN, "proposal"),
    "GET /money": _r(READ),
    "POST /money/pause": _r(RUN),                       # a proposal: an office bearer's fingerprint pauses
    "POST /money/resume": _r(RUN),                      # a proposal: two office bearers resume

    # The books
    "GET /ledger/entries": _r(BOOKS),
    "POST /corrections": _r(RUN),
    "GET /books/check": _r(BOOKS),
    "GET /ledger/accounts": _r(BOOKS),
    "GET /ledger/cash-book": _r(BOOKS),
    "GET /ledger/bank-book": _r(BOOKS),
    "GET /ledger/loan-ledger": _r(BOOKS),
    "GET /ledger/general-ledger": _r(BOOKS),
    "GET /ledger/trial-balance": _r(BOOKS),
    "GET /ledger/receipts-and-payments": _r(BOOKS),
    "GET /ledger/income-and-expenditure": _r(BOOKS),
    "GET /ledger/balance-sheet": _r(BOOKS),
    "GET /ledger/positions/{member_id}": _r(BOOKS, "member", own="member"),
    "GET /ledger/periods": _r(BOOKS),
    "POST /ledger/periods": _r(RUN),
    "POST /ledger/fingerprints/{day}": _r(ADMIN),
    "GET /ledger/seals/{seal_id}/proof": _r(READ, "seal"),
    "POST /ledger/share-out": _r(RUN),
    "POST /members/{member_id}/settlement": _r(RUN, "member"),
    "GET /ledger/rebuild": _r(ADMIN),
    "POST /demo/reset": _r(ADMIN),

    # Loans
    "GET /loans/products": _r(READ),
    "GET /loans/credit-plan": _r(BOOKS),
    "POST /loans/schedule-preview": _r(READ),
    "GET /loans/requests": _r(BOOKS),
    "POST /loans/requests": _r(RUN),
    "POST /members/{member_id}/loan-requests": _r(RUN, "member", own="member"),   # she asks for her own
    "POST /loans/requests/{request_id}/answer": _r(RUN, "loan_request", own="loan_request"),
    "POST /loans/requests/{request_id}/appraise": _r(RUN, "loan_request"),
    "POST /loans/requests/{request_id}/decision": _r(RUN, "loan_request"),
    "POST /loans/requests/{request_id}/disbursement": _r(RUN, "loan_request"),
    "GET /loans": _r(BOOKS, own="query"),
    "GET /loans/{loan_id}": _r(BOOKS, "loan", own="loan"),
    "GET /loans/{loan_id}/split": _r(BOOKS, "loan", own="loan"),
    "GET /loans/{loan_id}/overdue": _r(BOOKS, "loan", own="loan"),
    "POST /loans/{loan_id}/reschedule": _r(RUN, "loan"),
    "POST /loans/{loan_id}/close": _r(RUN, "loan"),
    "POST /loans/{loan_id}/write-off": _r(RUN, "loan"),
    "GET /group-loans": _r(BOOKS),
    "GET /group-loans/dues": _r(BOOKS),
    "GET /group-loans/subvention": _r(BOOKS),
    "POST /group-loans": _r(RUN),
    "POST /group-loans/{group_loan_id}/answer": _r(RUN, "group_loan"),
    "POST /group-loans/{group_loan_id}/repayment": _r(RUN, "group_loan"),
    "GET /group-loans/{group_loan_id}/cash-credit": _r(BOOKS, "group_loan"),

    # Bank
    "GET /bank/accounts": _r(BOOKS),
    "PUT /bank-accounts/{account_id}/upi": _r(PEOPLE, "bank_account"),
    "POST /bank/transactions": _r(RUN),
    "GET /bank/transactions": _r(BOOKS),
    "POST /bank/transactions/{row_id}/answer": _r(RUN, "bank_transaction"),
    "POST /bank/accounts/{account_id}/passbook": _r(RUN, "bank_account"),
    "POST /bank/accounts/{account_id}/passbook-text": _r(RUN, "bank_account"),
    "POST /bank/rows/{row_id}/answer": _r(RUN, "bank_row"),
    "POST /bank/accounts/{account_id}/statement": _r(RUN, "bank_account"),
    "GET /bank/accounts/{account_id}/rows": _r(BOOKS, "bank_account"),
    "POST /bank/accounts/{account_id}/reconcile": _r(RUN, "bank_account"),
    "POST /bank/accounts/{account_id}/balance-check": _r(RUN, "bank_account"),
    "GET /bank/tasks": _r(BOOKS),
    "POST /bank/tasks/{task_id}/done": _r(RUN, "bank_task"),
    "POST /bank/upi-requests": _r(READ),                # the route checks: her own, or run_meeting
    "GET /bank/upi-requests": _r(BOOKS, own="query"),
    "POST /bank/upi-credits/match": _r(RUN),
    "POST /bank/upi-requests/{request_id}/answer": _r(RUN, "upi_request", own="upi_request"),

    # Registry: profiles, bylaws, bank accounts, members, the cut-off sheet
    "POST /groups": _r(SIGNED_IN),                      # the route checks: a CRP or bookkeeper
    "GET /groups/{group_id}": _r(READ, "group"),
    "PATCH /groups/{group_id}": _r(PEOPLE, "group"),
    "GET /groups/{group_id}/versions": _r(READ, "group"),
    "POST /groups/{group_id}/submit": _r(PEOPLE, "group"),
    "POST /groups/{group_id}/rejection": _r(PEOPLE, "group"),
    "POST /groups/{group_id}/lokos-code": _r(PEOPLE, "group"),
    "POST /groups/{group_id}/parent": _r(PEOPLE, "group"),
    "GET /groups/{group_id}/bylaws": _r(READ, "group"),
    "GET /groups/{group_id}/bylaws/on": _r(READ, "group"),
    "POST /groups/{group_id}/bylaws": _r(PEOPLE, "group"),
    "GET /groups/{group_id}/bank-accounts": _r(BOOKS, "group", own="query"),
    "POST /groups/{group_id}/bank-accounts": _r(PEOPLE, "group"),
    "POST /bank-accounts/{account_id}/primary": _r(PEOPLE, "bank_account"),
    "GET /members/{member_id}/profile": _r(PEOPLE, "member", own="member"),
    "PATCH /members/{member_id}/profile": _r(PEOPLE, "member"),
    "GET /profile-conflicts": _r(PEOPLE),                # two edits to one field: a person chooses
    "POST /profile-conflicts/{conflict_id}/resolve": _r(PEOPLE, "profile_conflict"),
    "POST /members/{member_id}/status": _r(PEOPLE, "member"),
    "POST /members/{member_id}/name-variants": _r(PEOPLE, "member"),
    "POST /members/{member_id}/lokos-code": _r(PEOPLE, "member"),
    "GET /directory": _r(READ),
    "POST /cutoff-sheets": _r(PEOPLE),
    "GET /cutoff-sheets/{sheet_id}": _r(PEOPLE, "cutoff_sheet"),
    "POST /cutoff-sheets/{sheet_id}/rows/{row}/confirm": _r(PEOPLE, "cutoff_sheet"),
    "POST /cutoff-sheets/{sheet_id}/submit": _r(PEOPLE, "cutoff_sheet"),
    "POST /cutoff-sheets/{sheet_id}/cancel": _r(PEOPLE, "cutoff_sheet"),

    # LokOS workbooks: every member's money
    "GET /lokos/cutoff.xlsx": _r(PEOPLE),
    "GET /lokos/meetings/{meeting_id}.xlsx": _r(PEOPLE, "meeting"),
    "GET /lokos/profiles.xlsx": _r(PEOPLE),

    # Trust: odd patterns, disputes, her data, the published fingerprints
    "GET /trust/flags": _r(BOOKS),
    "POST /trust/scan": _r(RUN),
    "POST /trust/flags/{flag_id}/clear": _r(RUN, "trust_flag"),
    "GET /trust/fingerprints": _r(SIGNED_IN),           # hashes only, every group's together
    "POST /members/{member_id}/disputes": _r(RUN, "member", own="member"),
    "GET /disputes": _r(BOOKS, own="query"),
    "POST /disputes/{dispute_id}/resolve": _r(RUN, "dispute"),
    "POST /disputes/{dispute_id}/escalate": _r(OWN, "dispute", own="dispute"),   # only she: her words go with it
    "POST /members/{member_id}/data-requests": _r(PEOPLE, "member", own="member"),
    "GET /members/{member_id}/data-requests": _r(PEOPLE, "member", own="member"),

    # Sync: each event is checked again against its online twin's rule here (sync.events)
    "POST /sync/events": _r(READ),
    "POST /groups/{group_id}/sync/relay": _r(BOOKS),    # carried by QR; each event runs as its phone's owner
    "GET /sync/changes": _r(READ),                      # filtered: a member reads only what she may
    "GET /sync/snapshot": _r(RUN),                      # every member's dues: the meeting's phone

    # Planner and livelihoods: her goals and her diary are hers alone; schemes also with the CRP's help
    "GET /members/{member_id}/goals": _r(OWN, "member", own="member"),
    "POST /members/{member_id}/goals": _r(OWN, "member", own="member"),
    "POST /planner/goals/{goal_id}/answer": _r(OWN, "goal", own="goal"),
    "POST /planner/goals/{goal_id}/close": _r(OWN, "goal", own="goal"),
    "GET /schemes": _r(SIGNED_IN),                      # the scheme files: public facts
    "GET /schemes/{scheme_id}/referral": _r(SIGNED_IN),  # where to go and what to take: public facts
    "GET /members/{member_id}/schemes": _r(PEOPLE, "member", own="member"),
    "POST /members/{member_id}/schemes/{scheme_id}": _r(PEOPLE, "member", own="member"),
    "GET /planner/readiness": _r(READ),
    "GET /members/{member_id}/income": _r(OWN, "member", own="member"),
    "POST /members/{member_id}/activities": _r(OWN, "member", own="member"),
    "POST /members/{member_id}/income": _r(OWN, "member", own="member"),
    "POST /livelihoods/entries/{entry_id}/answer": _r(OWN, "income_entry", own="income_entry"),
    "GET /members/{member_id}/livelihood-plans": _r(OWN, "member", own="member"),
    "POST /members/{member_id}/livelihood-plans": _r(OWN, "member", own="member"),
    "POST /livelihoods/plans/{plan_id}/answer": _r(OWN, "livelihood_plan", own="livelihood_plan"),
    "GET /members/{member_id}/aajeevika.csv": _r(OWN, "member", own="member"),   # with her consent to share with LokOS

    # Ask Sakhi: every tool checks her role itself (assistant/sakhi_tools.py); row-level security holds
    "POST /sakhi/ask": _r(SIGNED_IN),

    # Federation: the rule is checked in the VO or CLF; the route then reads the groups under it
    # (federation.scope) and answers in totals. The SHG asks for CIF; the VO decides and collects.
    "GET /federation/{group_id}/dashboard": _r(BOOKS, "group"),
    "GET /federation/{group_id}/seals": _r(BOOKS, "group"),
    "GET /federation/{group_id}/cif": _r(BOOKS, "group"),
    "GET /federation/cif/{cif_id}/schedule": _r(BOOKS, "cif"),
    "GET /federation/{group_id}/disputes": _r(BOOKS, "group"),
    "POST /federation/{group_id}/disputes/{dispute_id}/advice": _r(RUN, "group"),   # the VO's office bearers
    # Linking from the app: the VO's people make a one-time code; the SHG's people manager redeems it
    # after her "haan" (federation.linking reads the code with the system scope only after this rule).
    "POST /federation/{group_id}/link-codes": _r(PEOPLE, "group"),
    "POST /groups/{group_id}/federation-link/check": _r(PEOPLE, "group"),
    "POST /groups/{group_id}/federation-link": _r(PEOPLE, "group"),
    "POST /federation/cif/{cif_id}/approve": _r(RUN, "cif"),       # a proposal: the VO's office bearers sign
    "POST /federation/cif/{cif_id}/decline": _r(RUN, "cif"),
    "POST /federation/cif/{cif_id}/payments": _r(RUN, "cif"),
    "POST /federation/cif-payments/{payment_id}/answer": _r(RUN, "cif_payment"),
    "POST /groups/{group_id}/cif": _r(RUN, "group"),
    "GET /groups/{group_id}/cif": _r(READ, "group"),
}


def rule_key(method: str, path: str) -> str:
    return f"{method.upper()} {path}"


def _record(session: Session, name: str, params: Mapping[str, str]) -> Any:
    model, param = RECORDS[name]
    key = params.get(param)
    return session.get(model, key) if key else None


def _group_of(session: Session, row: Any) -> str | None:
    if row is None:
        return None
    if isinstance(row, Group):
        return row.id
    group_id = getattr(row, "group_id", None)
    if group_id is None and getattr(row, "meeting_id", None):
        meeting = session.get(Meeting, row.meeting_id)
        group_id = meeting.group_id if meeting else None
    return group_id


def _member_of(session: Session, rule: Rule, params: Mapping[str, str], query: Mapping[str, str]) -> str | None:
    """The member this request is about, when the rule lets her act on her own."""
    if rule.own == "query":
        return query.get("member_id")
    if rule.own == "member":
        return params.get("member_id")
    row = _record(session, rule.own, params) if rule.own else None
    if row is None:
        return None
    return getattr(row, "for_member_id", None) or getattr(row, "member_id", None)


def allowed_with(session: Session, person: Person, rule: Rule, params: Mapping[str, str],
                 query: Mapping[str, str] | None = None, group_id: str | None = None) -> bool:
    """The rule for these path parameters (and query). `group_id` is the group when no record
    names one (a phone's event says its group); else the request's group."""
    if rule.action == SIGNED_IN:
        return True
    if rule.action == ADMIN:
        return person.admin
    if rule.action == OWN:              # hers alone: no role reads it, the development user aside
        if person.admin:
            return True
        found = _group_of(session, _record(session, rule.of, params)) if rule.of else None
        member_id = _member_of(session, rule, params, query or {})
        return bool(found and member_id) and member_id in own_members(session, person.id, found)
    if person.admin:                    # the development user: anything but signing (identity.roles)
        return can(session, person, rule.action, "")
    found = _group_of(session, _record(session, rule.of, params)) if rule.of else None
    group_id = found or group_id or the_group(session).id   # not found: the route answers 404 itself
    if can(session, person, rule.action, group_id):
        return True
    member_id = _member_of(session, rule, params, query or {})
    return bool(member_id) and member_id in own_members(session, person.id, group_id)


def allowed(session: Session, person: Person, rule: Rule, request: Request) -> bool:
    return allowed_with(session, person, rule, request.path_params, request.query_params)


def check_access(request: Request, person: Person = Depends(current_person),
                 session: Session = Depends(get_session)) -> None:
    """The route's rule, before it runs. Every /api route but health and sign-in depends on it."""
    route = request.scope.get("route")
    rule = RULES.get(rule_key(request.method, getattr(route, "path", "")))
    if rule is None or not allowed(session, person, rule, request):
        fail("not_allowed", "not_allowed", 403)
