"""The bank module over HTTP: bank transactions (read back, "haan"; withdrawals and transfers as
proposals), passbook photos and statement files, reconciliation, the balance check, the
treasurer's tasks, and UPI requests and credits. Nothing here moves money without "haan" or an
approved proposal.
"""

from __future__ import annotations

from dataclasses import asdict
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, File, UploadFile
from pydantic import BaseModel, Field
from sqlmodel import Session

from ..approvals.models import Proposal
from ..bank import passbook_scan, statements, upi
from ..bank.models import BankStatementLine, BankTask, BankTransaction, UpiRequest
from ..bank.reconcile import check_balance, finish_task, reconcile, tasks_of
from ..bank.schemas import (BalanceCheckOut, BankAccountBalanceOut, BankAccountViewOut, BankTaskOut,
                            BankTransactionLineOut, BankTransactionOut, ReconciliationOut, ScannedOut,
                            StatementImportOut, StatementRowOut, UpiLinkOut, UpiMatchOut, UpiRequestLineOut,
                            UpiRequestOut)
from ..bank.transactions import (book_balance, confirm_bank_transaction, get_bank_transaction, group_account,
                                 read_back, record_bank_transaction, status_of, transactions_of)
from ..core.errors import api_error, fail
from ..core.phrases import count_line, say
from ..core.settings import Settings
from ..identity import Person, current_person
from ..identity.roles import can, person_for_member, require
from ..registry import bank_accounts as banks
from ..registry.models import BankAccount
from .common import get_session, get_settings, phrase, the_group, the_meeting, today
from .proposals import proposal_out

router = APIRouter()
MAX_UPLOAD = max(passbook_scan.MAX_IMAGE_BYTES, statements.MAX_FILE_BYTES)


class TransactionIn(BaseModel):
    account_id: str
    kind: str
    amount: int = Field(strict=True, gt=0)
    value_date: date | None = None
    mode: str = "cash"
    reference: str = ""
    cheque_no: str = ""
    to_account_id: str | None = None
    meeting_id: str | None = None


class AnswerIn(BaseModel):
    said: str


class RowAnswerIn(BaseModel):
    said: str
    direction: str | None = None        # in | out, when the passbook did not show which


class TextIn(BaseModel):
    text: str = Field(max_length=passbook_scan.MAX_TEXT_CHARS)


class PeriodIn(BaseModel):
    start: date
    end: date


class BalanceIn(BaseModel):
    stated: int = Field(strict=True)
    on: date | None = None


class TaskDoneIn(BaseModel):
    note: str


class UpiAddressIn(BaseModel):
    address: str | None = None


class UpiRequestIn(BaseModel):
    member_id: str
    amount: int = Field(strict=True, gt=0)
    purpose: str = "savings"
    account_id: str | None = None


class ReferenceIn(BaseModel):
    reference: str


def _group_id(session: Session, person: Person, action: str = "run_meeting") -> str:
    group_id = the_group(session).id
    require(session, person, action, group_id)
    return group_id


def _account(session: Session, person: Person, account_id: str) -> BankAccount:
    return group_account(session, _group_id(session, person), account_id)


def _mine(session: Session, group_id: str, row: Any) -> None:
    if row is None or row.group_id != group_id:
        fail("unknown_bank_transaction", "bank_tx_unknown", 404)


def _transaction_out(session: Session, row: BankTransaction) -> dict[str, Any]:
    out = row.model_dump(mode="json")
    out["status"] = status_of(session, row)
    if row.proposal_id:
        p = session.get(Proposal, row.proposal_id)
        out["proposal"] = proposal_out(session, p).model_dump(mode="json") if p else None
    return out


def _row_out(row: BankStatementLine, with_line: bool = False) -> dict[str, Any]:
    out = row.model_dump(mode="json", exclude={"fingerprint"})
    if with_line:
        out["line"] = phrase(passbook_scan.row_line(row)).model_dump()
    return out


def _upi_out(row: UpiRequest) -> dict[str, Any]:
    return row.model_dump(mode="json")


# ---- Accounts ------------------------------------------------------------------------------------

@router.get("/bank/accounts", response_model=list[BankAccountBalanceOut])
def accounts(session: Session = Depends(get_session), person: Person = Depends(current_person)) -> list[dict]:
    """The group's bank accounts, each with what the books say it holds."""
    group_id = _group_id(session, person, "read_group")
    return [{**asdict(banks.view(a)), "book_balance": book_balance(session, a)}
            for a in banks.accounts_of(session, group_id)]


@router.put("/bank-accounts/{account_id}/upi", response_model=BankAccountViewOut)
def put_upi(account_id: str, body: UpiAddressIn, session: Session = Depends(get_session),
            person: Person = Depends(current_person)) -> dict:
    """The UPI address the bank gave the account (only where it gave one)."""
    row = session.get(BankAccount, account_id)
    if row is None or row.group_id != the_group(session).id:
        raise api_error("unknown_account", "bank_account_unknown", 404)
    require(session, person, "manage_people", row.group_id)
    banks.set_upi_address(session, row, body.address)
    out = asdict(banks.view(row))
    session.commit()
    return out


# ---- Transactions --------------------------------------------------------------------------------

@router.post("/bank/transactions", response_model=BankTransactionLineOut)
def new_transaction(body: TransactionIn, session: Session = Depends(get_session),
                    settings: Settings = Depends(get_settings), person: Person = Depends(current_person)) -> dict:
    """`record_bank_transaction`: recorded as pending and read back; nothing moves before "haan"."""
    group_id = _group_id(session, person)
    day = today(settings)
    meeting = the_meeting(session, body.meeting_id) if body.meeting_id else None
    row = record_bank_transaction(session, group_id, body.account_id, body.kind, amount=body.amount,
                                  value_date=body.value_date or day, today=day, created_by=person.id,
                                  mode=body.mode, reference=body.reference, cheque_no=body.cheque_no,
                                  to_account_id=body.to_account_id, meeting=meeting)
    out = {"transaction": _transaction_out(session, row), "line": phrase(read_back(session, row)).model_dump()}
    session.commit()
    return out


@router.get("/bank/transactions", response_model=list[BankTransactionOut])
def list_transactions(account_id: str | None = None, session: Session = Depends(get_session),
                      person: Person = Depends(current_person)) -> list[dict]:
    group_id = _group_id(session, person, "read_group")
    return [_transaction_out(session, r) for r in transactions_of(session, group_id, account_id)]


@router.post("/bank/transactions/{row_id}/answer", response_model=BankTransactionOut)
def answer_transaction(row_id: str, body: AnswerIn, session: Session = Depends(get_session),
                       person: Person = Depends(current_person)) -> dict:
    """Her answer to the read-back: "haan" posts (deposit, charge, interest) or proposes (withdrawal,
    transfer); "nahi" cancels."""
    group_id = _group_id(session, person)
    row = get_bank_transaction(session, row_id)
    _mine(session, group_id, row)
    confirm_bank_transaction(session, row, said=body.said, confirmed_by=person.id)
    out = _transaction_out(session, row)
    session.commit()
    return out


# ---- Passbook and statement ----------------------------------------------------------------------

def _scanned(session: Session, added: list[BankStatementLine], known: int) -> dict:
    return {"rows": [_row_out(r, with_line=True) for r in added], "known": known}


@router.post("/bank/accounts/{account_id}/passbook", response_model=ScannedOut)
async def passbook_photo(account_id: str, photo: UploadFile = File(...), session: Session = Depends(get_session),
                         settings: Settings = Depends(get_settings),
                         person: Person = Depends(current_person)) -> dict:
    """`scan_passbook`: the photo is read by our own OCR server; each row is read back before use."""
    account = _account(session, person, account_id)
    data = await photo.read(MAX_UPLOAD + 1)
    added, known = passbook_scan.scan_passbook(session, settings, account, created_by=person.id, image=data,
                                               content_type=photo.content_type or "")
    out = _scanned(session, added, known)
    session.commit()
    return out


@router.post("/bank/accounts/{account_id}/passbook-text", response_model=ScannedOut)
def passbook_text(account_id: str, body: TextIn, session: Session = Depends(get_session),
                  settings: Settings = Depends(get_settings), person: Person = Depends(current_person)) -> dict:
    """`scan_passbook` with text the phone already read from the photo."""
    account = _account(session, person, account_id)
    added, known = passbook_scan.scan_passbook(session, settings, account, created_by=person.id, text=body.text)
    out = _scanned(session, added, known)
    session.commit()
    return out


@router.post("/bank/rows/{row_id}/answer", response_model=StatementRowOut)
def answer_row(row_id: str, body: RowAnswerIn, session: Session = Depends(get_session),
               person: Person = Depends(current_person)) -> dict:
    """Her answer to a passbook row's read-back."""
    group_id = _group_id(session, person)
    row = session.get(BankStatementLine, row_id)
    _mine(session, group_id, row)
    passbook_scan.confirm_row(session, row, said=body.said, direction=body.direction)
    out = _row_out(row)
    session.commit()
    return out


@router.post("/bank/accounts/{account_id}/statement", response_model=StatementImportOut)
async def statement_file(account_id: str, file: UploadFile = File(...), session: Session = Depends(get_session),
                         settings: Settings = Depends(get_settings), person: Person = Depends(current_person)) -> dict:
    """`import_statement`: the bank's CSV statement; each row stored once."""
    account = _account(session, person, account_id)
    data = await file.read(statements.MAX_FILE_BYTES + 1)
    added, known = statements.import_statement(session, account, data, created_by=person.id, today=today(settings))
    line = say("bank_statement_added", added=count_line(len(added)), skipped=count_line(known))
    out = {"added": len(added), "known": known, "line": phrase(line).model_dump()}
    session.commit()
    return out


@router.get("/bank/accounts/{account_id}/rows", response_model=list[StatementRowOut])
def rows(account_id: str, status: str | None = None, session: Session = Depends(get_session),
         person: Person = Depends(current_person)) -> list[dict]:
    account = group_account(session, _group_id(session, person, "read_group"), account_id)
    # A passbook row still waiting for her "haan" carries its read-back, so the phone can say it first.
    return [_row_out(r, with_line=r.status == passbook_scan.CANDIDATE) for r in statements.lines_of(session, account, status)]


# ---- Reconciliation, balance, tasks ---------------------------------------------------------------

@router.post("/bank/accounts/{account_id}/reconcile", response_model=ReconciliationOut)
def reconcile_account(account_id: str, body: PeriodIn, session: Session = Depends(get_session),
                      person: Person = Depends(current_person)) -> dict:
    """`reconcile`: matched and unmatched rows, and the reconciliation statement."""
    account = _account(session, person, account_id)
    result = reconcile(session, account, body.start, body.end, by=person.id)
    out = asdict(result)
    out["statement_rows"] = result.statement_rows
    out["line"] = phrase(say("bank_reconciled", matched=count_line(len(result.matched)),
                             unmatched=count_line(len(result.unmatched_bank)))).model_dump()
    session.commit()
    return out


@router.post("/bank/accounts/{account_id}/balance-check", response_model=BalanceCheckOut)
def balance_check(account_id: str, body: BalanceIn, session: Session = Depends(get_session),
                  settings: Settings = Depends(get_settings), person: Person = Depends(current_person)) -> dict:
    """`check_balance`: the bank's balance against the books; a difference is a task for the treasurer."""
    account = _account(session, person, account_id)
    day = body.on or today(settings)
    if day > today(settings):
        fail("future_date", "bank_tx_future", 422)
    result = check_balance(session, account, body.stated, on=day)
    if result.difference == 0:
        line = say("bank_balance_agrees", books=result.books) if result.books >= 0 else \
            say("bank_balance_agrees", books=0)
    else:
        key = "bank_balance_more" if result.difference > 0 else "bank_balance_less"
        line = say(key, difference=abs(result.difference))
    out = {**asdict(result), "line": phrase(line).model_dump()}
    session.commit()
    return out


@router.get("/bank/tasks", response_model=list[BankTaskOut])
def tasks(status: str | None = "open", session: Session = Depends(get_session),
          person: Person = Depends(current_person)) -> list[dict]:
    group_id = _group_id(session, person, "read_group")
    return [t.model_dump(mode="json") for t in tasks_of(session, group_id, status or None)]


@router.post("/bank/tasks/{task_id}/done", response_model=BankTaskOut)
def task_done(task_id: str, body: TaskDoneIn, session: Session = Depends(get_session),
              person: Person = Depends(current_person)) -> dict:
    group_id = _group_id(session, person)
    task = session.get(BankTask, task_id)
    _mine(session, group_id, task)
    out = finish_task(session, task, done_by=person.id, note=body.note).model_dump(mode="json")
    session.commit()
    return out


# ---- UPI -----------------------------------------------------------------------------------------

@router.post("/bank/upi-requests", response_model=UpiLinkOut)
def new_upi_request(body: UpiRequestIn, session: Session = Depends(get_session),
                    person: Person = Depends(current_person)) -> dict:
    """`upi_request`: a UPI link (or QR, drawn by the phone) to pay into the SHG's account."""
    group_id = the_group(session).id
    _may_act_for(session, person, group_id, body.member_id)
    row, link = upi.upi_request(session, group_id, body.member_id, body.amount, purpose=body.purpose,
                                created_by=person.id, account_id=body.account_id)
    out = {"request": _upi_out(row), "link": link}
    session.commit()
    return out


@router.get("/bank/upi-requests", response_model=list[UpiRequestLineOut])
def list_upi_requests(member_id: str | None = None, session: Session = Depends(get_session),
                      settings: Settings = Depends(get_settings), person: Person = Depends(current_person)) -> list[dict]:
    """The group's UPI payments, or one member's. One the bank has credited carries its read-back, so she
    hears what came in before her "haan" counts it."""
    group_id = _group_id(session, person, "read_group")
    out = []
    for r in upi.requests_of(session, group_id, member_id):
        row = _upi_out(r)
        if r.status == upi.HEARD:
            row["line"] = phrase(upi.read_back(session, r, today(settings))).model_dump()
        out.append(row)
    return out


@router.post("/bank/upi-credits/match", response_model=UpiMatchOut)
def match_credit(body: ReferenceIn, session: Session = Depends(get_session),
                 settings: Settings = Depends(get_settings), person: Person = Depends(current_person)) -> dict:
    """`match_upi_credit`: the bank's credit, found by its reference, matched to her request and
    read back to her. It counts only after her "haan"."""
    group_id = _group_id(session, person)
    row, line = upi.match_upi_credit(session, group_id, body.reference)
    out = {"request": _upi_out(row), "row": _row_out(line),
           "line": phrase(upi.read_back(session, row, today(settings))).model_dump()}
    session.commit()
    return out


@router.post("/bank/upi-requests/{request_id}/answer", response_model=UpiRequestOut)
def answer_upi(request_id: str, body: AnswerIn, session: Session = Depends(get_session),
               settings: Settings = Depends(get_settings), person: Person = Depends(current_person)) -> dict:
    """Her "haan" (on her phone, or at the meeting) posts the payment; "nahi" puts it back."""
    group_id = the_group(session).id
    row = session.get(UpiRequest, request_id)
    _mine(session, group_id, row)
    _may_act_for(session, person, group_id, row.member_id)
    upi.confirm_upi_credit(session, row, said=body.said, confirmed_by=person.id, day=today(settings))
    out = _upi_out(row)
    session.commit()
    return out


def _may_act_for(session: Session, person: Person, group_id: str, member_id: str) -> None:
    """The member herself, or someone who runs the meeting."""
    if can(session, person, "run_meeting", group_id):
        return
    own = person_for_member(session, group_id, member_id)
    if own is None or own.id != person.id:
        fail("not_allowed", "not_allowed", 403)
