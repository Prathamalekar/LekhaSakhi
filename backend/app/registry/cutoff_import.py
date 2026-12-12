"""Bringing in an existing group's balances from its paper books: the cut-off sheet.

    import ──each row read back, "haan"──▶ all confirmed ──submit──▶ proposal "cutoff"
      ──the CRP and two office bearers sign──▶ opening entries posted in a closed cut-off meeting
      ──the office bearers seal that meeting (approvals kind "meeting_seal")──▶ sealed

A sheet has one row per member: her savings by type (compulsory, voluntary, and any state type
such as health savings) and each running loan with its date, amount, rate, instalments,
purpose, amount repaid, outstanding and overdue. Its totals are read back and signed; nothing
reaches the books until the CRP and two office bearers sign, and only before the group's first
seal, for members who have no balance yet. The read-back totals equal the books' totals after.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlmodel import Session, select

from ..core.errors import api_error, fail
from ..core.hashing import canonical_json, sha256_hex
from ..core.phrases import Line, count_line, say
from ..core.time import now, today
from .members import variants_by_member
from .models import CutoffSheet, Member

DRAFT, VERIFYING, VERIFIED, CANCELLED = "draft", "verifying", "verified", "cancelled"
OPEN_STATES = (DRAFT, VERIFYING)
_SAVINGS_TYPE = re.compile(r"^[a-z][a-z_]{1,29}$")
MAX_ROWS = 100


@dataclass(frozen=True)
class Totals:
    members: int
    savings: int
    savings_by_type: dict[str, int]
    loans: int
    loan_outstanding: int
    loan_overdue: int
    earnings: int


def _int(value: Any, *, row: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        fail("cutoff_row_bad", "cutoff_row_bad", 422, row=count_line(row))
    return value


def _date(value: Any, *, row: int) -> date:
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        fail("cutoff_row_bad", "cutoff_row_bad", 422, row=count_line(row))


def _member_for(raw: dict, members: dict[str, Member], names: dict[str, str], row: int) -> Member:
    if raw.get("member_id") in members:
        return members[raw["member_id"]]
    key = " ".join(str(raw.get("name") or "").split()).lower()
    member_id = names.get(key)
    if member_id is None:
        raise api_error("cutoff_member_unknown", "cutoff_member_unknown", 422, row=count_line(row))
    return members[member_id]


def _check_loan(raw: Any, cutoff: date, row: int) -> dict[str, Any]:
    if not isinstance(raw, dict):
        fail("cutoff_row_bad", "cutoff_row_bad", 422, row=count_line(row))
    loan = {"disbursed_on": _date(raw.get("disbursed_on"), row=row).isoformat(),
            "amount": _int(raw.get("amount"), row=row), "repaid": _int(raw.get("repaid", 0), row=row),
            "outstanding": _int(raw.get("outstanding"), row=row), "overdue": _int(raw.get("overdue", 0), row=row),
            "rate_percent_per_month": _int(raw.get("rate_percent_per_month"), row=row),
            "instalments": _int(raw.get("instalments"), row=row),
            "purpose": " ".join(str(raw.get("purpose") or "").split())[:80]}
    if loan["amount"] == 0 or loan["amount"] - loan["repaid"] != loan["outstanding"] or \
            loan["overdue"] > loan["outstanding"] or loan["rate_percent_per_month"] > 10 or \
            not 1 <= loan["instalments"] <= 240 or date.fromisoformat(loan["disbursed_on"]) > cutoff:
        fail("cutoff_loan_bad", "cutoff_loan_bad", 422, row=count_line(row))
    return loan


def _check_rows(session: Session, group_id: str, rows: list[dict], cutoff: date) -> list[dict[str, Any]]:
    from ..ledger.positions import position_of

    if not rows or len(rows) > MAX_ROWS:
        fail("cutoff_empty", "cutoff_empty", 422)
    members = {m.id: m for m in session.exec(select(Member).where(Member.group_id == group_id)).all()}
    names: dict[str, str] = {}
    for member_id, variants in variants_by_member(session, group_id).items():
        for v in variants:
            names.setdefault(v.lower(), member_id)
    for m in members.values():
        names[m.name_roman.lower()] = m.id
        names[m.name_devanagari.lower()] = m.id
    out, seen = [], set()
    for row_number, raw in enumerate(rows, start=1):
        if not isinstance(raw, dict):
            fail("cutoff_row_bad", "cutoff_row_bad", 422, row=count_line(row_number))
        member = _member_for(raw, members, names, row_number)
        if member.id in seen:
            fail("cutoff_duplicate", "cutoff_duplicate", 422, row=count_line(row_number))
        seen.add(member.id)
        if member.status != "active":
            fail("cutoff_member_inactive", "cutoff_member_inactive", 422, row=count_line(row_number))
        savings_raw = raw.get("savings") or {}
        if not isinstance(savings_raw, dict) or not all(_SAVINGS_TYPE.match(str(k)) for k in savings_raw):
            fail("cutoff_row_bad", "cutoff_row_bad", 422, row=count_line(row_number))
        savings = {k: _int(v, row=row_number) for k, v in sorted(savings_raw.items()) if v}
        loans = [_check_loan(x, cutoff, row_number) for x in (raw.get("loans") or [])]
        position = position_of(session, group_id, member.id)
        if position.savings_total or position.loan:
            fail("cutoff_member_has_balance", "cutoff_member_has_balance", 409, row=count_line(row_number))
        out.append({"row": row_number, "member_id": member.id, "name": member.name_roman, "savings": savings,
                    "loans": loans})
    return out


def totals_of(rows: list[dict[str, Any]], earnings: int) -> Totals:
    by_type: dict[str, int] = {}
    for r in rows:
        for kind, amount in r["savings"].items():
            by_type[kind] = by_type.get(kind, 0) + amount
    loans = [loan for r in rows for loan in r["loans"]]
    return Totals(members=len(rows), savings=sum(by_type.values()), savings_by_type=dict(sorted(by_type.items())),
                  loans=len(loans), loan_outstanding=sum(x["outstanding"] for x in loans),
                  loan_overdue=sum(x["overdue"] for x in loans), earnings=earnings)


def _totals(sheet: CutoffSheet) -> Totals:
    return Totals(**json.loads(sheet.totals))


def rows_of(sheet: CutoffSheet) -> list[dict[str, Any]]:
    return json.loads(sheet.rows)


def get_sheet(session: Session, sheet_id: str) -> CutoffSheet:
    sheet = session.get(CutoffSheet, sheet_id)
    if sheet is None:
        raise api_error("unknown_cutoff", "cutoff_unknown", 404)
    return sheet


def import_cutoff_sheet(session: Session, group_id: str, rows: list[dict], *, cutoff_date: date, imported_by: str,
                        earnings: int = 0) -> CutoffSheet:
    """Check a sheet and keep it as a draft to be read back. Only before the group's first seal."""
    from ..ledger.seals import has_seal

    if has_seal(session, group_id):
        fail("books_sealed", "books_sealed", 409)
    if cutoff_date > today():
        fail("cutoff_date", "cutoff_date", 422)
    if isinstance(earnings, bool) or not isinstance(earnings, int) or earnings < 0:
        fail("cutoff_row_bad", "cutoff_row_bad", 422, row=count_line(0))
    if session.exec(select(CutoffSheet).where(CutoffSheet.group_id == group_id,
                                              CutoffSheet.status.in_(OPEN_STATES))).first() is not None:  # type: ignore[attr-defined]
        fail("cutoff_open", "cutoff_open", 409)
    checked = _check_rows(session, group_id, rows, cutoff_date)
    totals = totals_of(checked, earnings)
    body = {"group_id": group_id, "cutoff_date": cutoff_date.isoformat(), "rows": checked,
            "totals": totals.__dict__}
    sheet = CutoffSheet(group_id=group_id, cutoff_date=cutoff_date, rows=canonical_json(checked).decode("utf-8"),
                        totals=canonical_json(totals.__dict__).decode("utf-8"),
                        sheet_hash=sha256_hex(canonical_json(body)), imported_by=imported_by)
    session.add(sheet)
    session.flush()
    return sheet


def row_line(row: dict[str, Any]) -> Line:
    outstanding = sum(x["outstanding"] for x in row["loans"])
    savings = sum(row["savings"].values())
    name = (row["name"], row["name"])
    if outstanding:
        return say("cutoff_row_with_loan", name=name, savings=savings, loan=outstanding,
                   loans=count_line(len(row["loans"])))
    return say("cutoff_row", name=name, savings=savings)


def totals_line(sheet: CutoffSheet) -> Line:
    t = _totals(sheet)
    from ..voice.readback import date_line

    return say("cutoff_totals", members=count_line(t.members), savings=t.savings, loan=t.loan_outstanding,
               earnings=t.earnings, date=date_line(sheet.cutoff_date, year=True))


def confirm_row(session: Session, sheet: CutoffSheet, row: int, said: str) -> CutoffSheet:
    """Her (or the CRP's) "haan" after the row is read back. A "nahi" means the sheet is wrong."""
    from ..voice.parse.intents import NO, YES, yes_no

    if sheet.status != DRAFT:
        fail("cutoff_not_draft", "cutoff_not_draft", 409)
    if not any(r["row"] == row for r in rows_of(sheet)):
        fail("cutoff_row_unknown", "cutoff_row_unknown", 404)
    answer = yes_no(said)
    if answer == NO:
        fail("cutoff_row_wrong", "cutoff_row_wrong", 409, row=count_line(row))
    if answer != YES:
        fail("cutoff_say_again", "cutoff_say_again", 422)
    done = sorted(set(json.loads(sheet.confirmed)) | {row})
    sheet.confirmed = json.dumps(done)
    session.add(sheet)
    session.flush()
    return sheet


def unconfirmed(sheet: CutoffSheet) -> list[int]:
    done = set(json.loads(sheet.confirmed))
    return [r["row"] for r in rows_of(sheet) if r["row"] not in done]


def submit_cutoff(session: Session, sheet: CutoffSheet, *, requested_by: str):
    """Every row read back and confirmed: ask the CRP and two office bearers to verify it."""
    from ..approvals.proposals import create_proposal

    if sheet.status != DRAFT:
        fail("cutoff_not_draft", "cutoff_not_draft", 409)
    if unconfirmed(sheet):
        fail("cutoff_unconfirmed", "cutoff_unconfirmed", 409, row=count_line(unconfirmed(sheet)[0]))
    p = create_proposal(session, sheet.group_id, "cutoff",
                        {"sheet_id": sheet.id, "sheet_hash": sheet.sheet_hash,
                         "cutoff_date": sheet.cutoff_date.isoformat(), "totals": json.loads(sheet.totals)},
                        requested_by=requested_by)
    sheet.status, sheet.proposal_id = VERIFYING, p.id
    session.add(sheet)
    session.flush()
    return p


def cancel_sheet(session: Session, sheet: CutoffSheet) -> CutoffSheet:
    from ..approvals.models import OPEN_STATUSES, Proposal
    from ..approvals.proposals import cancel

    if sheet.status not in OPEN_STATES:
        fail("cutoff_not_draft", "cutoff_not_draft", 409)
    p = session.get(Proposal, sheet.proposal_id) if sheet.proposal_id else None
    if p is not None and p.status in OPEN_STATUSES:
        cancel(session, p, "cut-off sheet cancelled")
    sheet.status = CANCELLED
    session.add(sheet)
    session.flush()
    return sheet


def apply_cutoff(session: Session, sheet_id: str, sheet_hash: str, proposal_id: str) -> dict[str, Any]:
    """The verified sheet: a closed cut-off meeting with her opening entries, waiting for its seal."""
    from sqlalchemy import func

    from ..ledger.accounts import open_accounts
    from ..ledger.postings import OPENING, earnings_lines, member_opening_lines, post
    from ..ledger.seals import has_seal
    from ..meetings.seal import propose_seal
    from ..meetings.states import CLOSED, CUTOFF
    from ..models import Meeting

    sheet = get_sheet(session, sheet_id)
    if sheet.status != VERIFYING or sheet.sheet_hash != sheet_hash:
        fail("cutoff_changed", "cutoff_changed", 409)
    if has_seal(session, sheet.group_id):
        fail("books_sealed", "books_sealed", 409)
    last = session.exec(select(func.max(Meeting.number)).where(Meeting.group_id == sheet.group_id)).one()
    meeting = Meeting(group_id=sheet.group_id, number=(last or 0) + 1, type=CUTOFF, date=sheet.cutoff_date,
                      status=CLOSED, verified=True, opened_at=now(), closed_at=now())
    session.add(meeting)
    session.flush()
    open_accounts(session, sheet.group_id)
    for row in rows_of(sheet):
        loan = sum(x["outstanding"] for x in row["loans"])
        if any(row["savings"].values()) or loan:
            post(session, sheet.group_id, member_opening_lines(row["member_id"], row["savings"], loan),
                 key=f"cutoff:{sheet.id}:{row['member_id']}", kind=OPENING, created_by=f"proposal:{proposal_id}",
                 narration="Cut-off balance", meeting_id=meeting.id, member_id=row["member_id"],
                 proposal_id=proposal_id)
    earnings = _totals(sheet).earnings
    if earnings:
        post(session, sheet.group_id, earnings_lines(earnings), key=f"cutoff:{sheet.id}:earnings", kind=OPENING,
             created_by=f"proposal:{proposal_id}", narration="Cut-off earnings", meeting_id=meeting.id,
             proposal_id=proposal_id)
    sheet.status, sheet.meeting_id, sheet.verified_at = VERIFIED, meeting.id, now()
    session.add(sheet)
    session.flush()
    seal = propose_seal(session, meeting, requested_by=f"proposal:{proposal_id}")
    return {"meeting_id": meeting.id, "seal_proposal_id": seal.id}


def verified_sheet(session: Session, group_id: str) -> CutoffSheet | None:
    """The group's cut-off sheet that reached the books, if it came in that way."""
    return session.exec(select(CutoffSheet).where(CutoffSheet.group_id == group_id,
                                                  CutoffSheet.status == VERIFIED)).first()


def sheet_for_meeting(session: Session, meeting_id: str) -> CutoffSheet | None:
    return session.exec(select(CutoffSheet).where(CutoffSheet.meeting_id == meeting_id)).first()
