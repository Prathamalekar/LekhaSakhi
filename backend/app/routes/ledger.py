"""The ledger module over HTTP: the chart of accounts, the four books, the statements, closed
periods, the daily fingerprint, the share-out, a leaving member's settlement and the rebuild.

Dates are India dates. A range defaults to the financial year so far (April to today).
"""

from __future__ import annotations

from dataclasses import asdict
from datetime import date

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlmodel import Session

from ..approvals.schemas import ProposalOut
from ..core.database import SYSTEM, scoped_session
from ..core.errors import api_error
from ..core.settings import Settings
from ..identity import Person, current_person
from ..ledger.accounts import open_accounts
from ..ledger.books import bank_book, cash_book, general_ledger, loan_ledger
from ..ledger.dates import financial_year_start
from ..ledger.fingerprint import daily_fingerprint, fingerprint_proof
from ..ledger.models import Seal
from ..ledger.periods import close_period, periods_of
from ..ledger.positions import account_balances, position_of, trial_balance
from ..ledger.rebuild import rebuild_positions
from ..ledger.settlement import settle_member
from ..ledger.share_out import propose_share_out
from ..ledger.schemas import (AccountLedgerOut, AccountOut, BalanceSheetOut, BookOut, FingerprintOut,
                              IncomeAndExpenditureOut, LoanLedgerOut, PeriodOut, PositionOut, ProofOut,
                              ReceiptsAndPaymentsOut, RebuildOut, TrialBalanceOut)
from ..ledger.statements import balance_sheet, income_and_expenditure, receipts_and_payments
from .common import get_session, get_settings, the_group, the_member, today
from .proposals import proposal_out

router = APIRouter()


class PeriodIn(BaseModel):
    kind: str                         # month | year
    start: date


class ShareOutIn(BaseModel):
    year_start: date
    meeting_id: str
    paid_in: str = "cash"             # cash | savings


class SettlementIn(BaseModel):
    meeting_id: str


def _range(settings: Settings, start: date | None, end: date | None) -> tuple[date, date]:
    end = end or today(settings)
    return start or financial_year_start(end), end


def _with_totals(obj, *names: str) -> dict:
    return {**asdict(obj), **{n: getattr(obj, n) for n in names}}


@router.get("/ledger/accounts", response_model=list[AccountOut])
def chart(on: date | None = None, session: Session = Depends(get_session)) -> list[dict]:
    """`open_accounts`: the chart of accounts, each with its balance at the end of `on`."""
    group = the_group(session)
    open_accounts(session, group.id)
    session.commit()
    return [{"code": a.code, "name": a.name, "kind": a.kind, "head": a.head, "member_id": a.member_id,
             "savings_type": a.savings_type, "balance": amount}
            for a, amount in account_balances(session, group.id, on)]


@router.get("/ledger/cash-book", response_model=BookOut)
def get_cash_book(start: date | None = None, end: date | None = None, session: Session = Depends(get_session),
                  settings: Settings = Depends(get_settings)) -> dict:
    start, end = _range(settings, start, end)
    return _with_totals(cash_book(session, the_group(session).id, start, end, settings.tz), "total_in", "total_out")


@router.get("/ledger/bank-book", response_model=BookOut)
def get_bank_book(start: date | None = None, end: date | None = None, session: Session = Depends(get_session),
                  settings: Settings = Depends(get_settings)) -> dict:
    start, end = _range(settings, start, end)
    return _with_totals(bank_book(session, the_group(session).id, start, end, settings.tz), "total_in", "total_out")


@router.get("/ledger/loan-ledger", response_model=LoanLedgerOut)
def get_loan_ledger(start: date | None = None, end: date | None = None, member_id: str | None = None,
                    session: Session = Depends(get_session), settings: Settings = Depends(get_settings)) -> dict:
    start, end = _range(settings, start, end)
    if member_id is not None:
        the_member(session, member_id)
    return asdict(loan_ledger(session, the_group(session).id, start, end, member_id, settings.tz))


@router.get("/ledger/general-ledger", response_model=list[AccountLedgerOut])
def get_general_ledger(start: date | None = None, end: date | None = None, account: str | None = None,
                       session: Session = Depends(get_session), settings: Settings = Depends(get_settings)) -> list[dict]:
    start, end = _range(settings, start, end)
    return [_with_totals(x, "total_debit", "total_credit")
            for x in general_ledger(session, the_group(session).id, start, end, account, settings.tz)]


@router.get("/ledger/trial-balance", response_model=TrialBalanceOut)
def get_trial_balance(on: date | None = None, session: Session = Depends(get_session)) -> dict:
    tb = trial_balance(session, the_group(session).id, on)
    return {"rows": [{"code": c, "name": n, "debit": d, "credit": k} for c, n, d, k in tb.rows],
            "total_debit": tb.total_debit, "total_credit": tb.total_credit, "balanced": tb.balanced}


@router.get("/ledger/receipts-and-payments", response_model=ReceiptsAndPaymentsOut)
def get_receipts_and_payments(start: date | None = None, end: date | None = None,
                              session: Session = Depends(get_session), settings: Settings = Depends(get_settings)) -> dict:
    start, end = _range(settings, start, end)
    return _with_totals(receipts_and_payments(session, the_group(session).id, start, end, settings.tz),
                        "total_receipts", "total_payments", "ties")


@router.get("/ledger/income-and-expenditure", response_model=IncomeAndExpenditureOut)
def get_income_and_expenditure(start: date | None = None, end: date | None = None,
                               session: Session = Depends(get_session), settings: Settings = Depends(get_settings)) -> dict:
    start, end = _range(settings, start, end)
    return _with_totals(income_and_expenditure(session, the_group(session).id, start, end, settings.tz),
                        "total_income", "total_expenditure", "surplus")


@router.get("/ledger/balance-sheet", response_model=BalanceSheetOut)
def get_balance_sheet(on: date | None = None, session: Session = Depends(get_session),
                      settings: Settings = Depends(get_settings)) -> dict:
    return _with_totals(balance_sheet(session, the_group(session).id, on or today(settings), settings.tz),
                        "total_assets", "total_liabilities", "total_equity", "balanced")


@router.get("/ledger/positions/{member_id}", response_model=PositionOut)
def get_position(member_id: str, on: date | None = None, session: Session = Depends(get_session)) -> dict:
    """`position_of`: her savings by type, loan, dividend, interest due and fines due."""
    member = the_member(session, member_id)
    pos = position_of(session, member.group_id, member.id, on, with_dues=True)
    return {**asdict(pos), "savings_total": pos.savings_total}


@router.get("/ledger/periods", response_model=list[PeriodOut])
def list_periods(session: Session = Depends(get_session)) -> list[dict]:
    return [{"id": p.id, "kind": p.kind, "start": p.start, "end": p.end, "last_entry_seq": p.last_entry_seq,
             "statements_hash": p.statements_hash, "closing_entry_id": p.closing_entry_id, "closed_at": p.closed_at}
            for p in periods_of(session, the_group(session).id)]


@router.post("/ledger/periods", response_model=PeriodOut)
def close(body: PeriodIn, session: Session = Depends(get_session), settings: Settings = Depends(get_settings),
          person: Person = Depends(current_person)) -> dict:
    """`close_period`: lock a month or a financial year and keep its statements."""
    p = close_period(session, the_group(session).id, body.kind, body.start, closed_by=person.id,
                     today=today(settings), tz=settings.tz)
    session.commit()
    return {"id": p.id, "kind": p.kind, "start": p.start, "end": p.end, "last_entry_seq": p.last_entry_seq,
            "statements_hash": p.statements_hash, "closing_entry_id": p.closing_entry_id, "closed_at": p.closed_at}


@router.post("/ledger/fingerprints/{day}", response_model=FingerprintOut)
def fingerprint(day: date, request: Request, settings: Settings = Depends(get_settings),
                person: Person = Depends(current_person)) -> dict:
    """`daily_fingerprint`: the day's root over every group's seals. It must see every group's
    seals, so it runs with the system scope; it returns only the root and the count."""
    with scoped_session(request.app.state.engine, SYSTEM) as system:
        fp = daily_fingerprint(system, day, today=today(settings), tz=settings.tz)
        system.commit()
    return asdict(fp)


@router.get("/ledger/seals/{seal_id}/proof", response_model=ProofOut)
def seal_proof(seal_id: str, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)) -> dict:
    """The path from one of the group's seals to its day's published root."""
    seal = session.get(Seal, seal_id)
    if seal is None:
        raise api_error("unknown_seal", "ledger_no_fingerprint", 404)
    return asdict(fingerprint_proof(session, seal, settings.tz))


@router.post("/ledger/share-out", response_model=ProposalOut)
def share_out(body: ShareOutIn, session: Session = Depends(get_session),
              person: Person = Depends(current_person)) -> ProposalOut:
    """`propose_share_out`: the year-end dividend, for three office bearers to sign."""
    p = propose_share_out(session, the_group(session).id, body.year_start, requested_by=person.id,
                          meeting_id=body.meeting_id, paid_in=body.paid_in)
    out = proposal_out(session, p)
    session.commit()
    return out


@router.post("/members/{member_id}/settlement", response_model=ProposalOut)
def settlement(member_id: str, body: SettlementIn, session: Session = Depends(get_session),
               person: Person = Depends(current_person)) -> ProposalOut:
    """`settle_member`: a leaving member's final account, for two office bearers to sign."""
    member = the_member(session, member_id)
    p = settle_member(session, member.group_id, member.id, requested_by=person.id, meeting_id=body.meeting_id)
    out = proposal_out(session, p)
    session.commit()
    return out


@router.get("/ledger/rebuild", response_model=RebuildOut)
def rebuild(session: Session = Depends(get_session)) -> dict:
    """`rebuild_positions`: every balance replayed from the postings, and any difference."""
    r = rebuild_positions(session, the_group(session).id)
    return {"entries": r.entries, "matches": r.matches, "differences": r.differences, "unbalanced": r.unbalanced,
            "trial_balance_ok": r.trial_balance_ok, "accounts": r.accounts}


