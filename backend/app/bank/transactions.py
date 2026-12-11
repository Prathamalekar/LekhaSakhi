"""`record_bank_transaction`: a deposit, withdrawal, transfer, charge or interest on one of the
group's bank accounts, read back before it counts.

    pending ──"haan"──▶ posted                              deposit, charge, interest
       │       └──────▶ proposed ──approved──▶ posted       withdrawal, transfer (proposal kinds
       └──"nahi"──▶ cancelled                    bank_withdrawal and bank_transfer; two office bearers sign)

Which account in the books: the primary account's money sits in the books' `bank` (where meetings
already post bank deposits and withdrawals); every other account has its own `bank:<id>`. An
account's book balance is its own code plus, for the primary, `bank` (`book_codes`). If the group
changes its primary account, `bank` goes with the new primary.

    deposit     cash box ──▶ bank          the group's cash taken to the bank
    withdrawal  bank ──▶ cash box
    transfer    bank ──▶ another of the group's bank accounts
    charge      bank ──▶ expense:bank_charges     the bank already took it
    interest    income:bank_interest ──▶ bank     the bank already paid it
"""

from __future__ import annotations

from datetime import date
from typing import Any

from sqlmodel import Session, select

from ..approvals.models import Proposal
from ..approvals.proposals import create_proposal, executor, payload_of
from ..core.errors import api_error, fail
from ..core.ids import new_id
from ..core.phrases import Line, say
from ..core.time import now
from ..ledger.accounts import BANK, BANK_CHARGES, BANK_INTEREST, CASH, accounts_by_code, bank_code
from ..ledger.positions import balance_of
from ..ledger.postings import Line as LedgerLine, credit, debit, post
from ..meetings.states import clean_text, require_open
from ..models import Meeting
from ..registry.bylaws import check_amount
from ..registry.models import BankAccount
from .models import BankTransaction

PENDING, POSTED, PROPOSED, CANCELLED = "pending", "posted", "proposed", "cancelled"
STAYS_OR_COMES_IN = ("deposit", "charge", "interest")    # posts on "haan"
GOES_OUT = ("withdrawal", "transfer")                      # a proposal the office bearers sign
KINDS = STAYS_OR_COMES_IN + GOES_OUT
MODES = ("cash", "cheque", "neft", "rtgs", "imps", "upi", "other")
ENTRY_KIND = "bank"


# ---- Accounts ------------------------------------------------------------------------------------

def group_account(session: Session, group_id: str, account_id: str) -> BankAccount:
    """One of the group's own open bank accounts (a member's own account is not in the group's books)."""
    account = session.get(BankAccount, account_id)
    if account is None or account.group_id != group_id or account.member_id is not None:
        raise api_error("unknown_account", "bank_account_unknown", 404)
    if account.closed_at is not None:
        fail("account_closed", "bank_account_closed", 409)
    return account


def posting_code(account: BankAccount) -> str:
    return BANK if account.is_primary else bank_code(account.id)


def book_codes(account: BankAccount) -> tuple[str, ...]:
    return (bank_code(account.id), BANK) if account.is_primary else (bank_code(account.id),)


def book_balance(session: Session, account: BankAccount, on: date | None = None) -> int:
    """What the books say this bank account holds, at the end of `on` (now, if not given)."""
    by_code = accounts_by_code(session, account.group_id)
    return sum(balance_of(session, by_code[c], on) for c in book_codes(account) if c in by_code)


def account_line(account: BankAccount) -> Line:
    """The account as she hears it: the bank and the last four digits."""
    return Line(f"{account.bank_name} {account.number_last4}", f"{account.bank_name} XXXX{account.number_last4}")


# ---- Recording -----------------------------------------------------------------------------------

def lines_for(kind: str, amount: int, account: BankAccount, to: BankAccount | None = None) -> list[LedgerLine]:
    code = posting_code(account)
    if kind == "deposit":
        return [debit(code, amount), credit(CASH, amount)]
    if kind == "withdrawal":
        return [debit(CASH, amount), credit(code, amount)]
    if kind == "transfer" and to is not None:
        return [debit(posting_code(to), amount), credit(code, amount)]
    if kind == "charge":
        return [debit(BANK_CHARGES, amount), credit(code, amount)]
    if kind == "interest":
        return [debit(code, amount), credit(BANK_INTEREST, amount)]
    raise ValueError(f"unknown bank transaction {kind!r}")


def _check_funds(session: Session, row: BankTransaction, account: BankAccount) -> None:
    """Money out needs it in the books: the cash box for a deposit, the bank for a withdrawal or
    transfer. A charge is not checked: the bank already took it."""
    if row.kind == "deposit":
        cash = accounts_by_code(session, row.group_id).get(CASH)
        if cash is None or row.amount > balance_of(session, cash):
            fail("not_enough", "group_tx_not_enough", 409)
    elif row.kind in GOES_OUT and row.amount > book_balance(session, account):
        fail("not_enough", "group_tx_not_enough", 409)


def record_bank_transaction(session: Session, group_id: str, account_id: str, kind: str, *, amount: int,
                            value_date: date, today: date, created_by: str, mode: str = "cash",
                            reference: str = "", cheque_no: str = "", to_account_id: str | None = None,
                            meeting: Meeting | None = None, id: str | None = None) -> BankTransaction:
    """Record what was said as pending, to be read back. Nothing moves before "haan". A withdrawal
    or transfer needs an open meeting, since it becomes a proposal that moves money."""
    if kind not in KINDS:
        fail("unknown_kind", "bank_tx_kind", 422)
    check_amount(session, group_id, amount, day=today)
    if amount == 0:
        fail("zero_amount", "group_tx_amount", 422)
    if mode not in MODES:
        fail("unknown_mode", "group_tx_mode", 422)
    if value_date > today:
        fail("future_date", "bank_tx_future", 422)
    account = group_account(session, group_id, account_id)
    to = None
    if kind == "transfer":
        if not to_account_id or to_account_id == account.id:
            fail("transfer_to", "bank_tx_transfer_to", 422)
        to = group_account(session, group_id, to_account_id)
    elif to_account_id:
        fail("transfer_to", "bank_tx_transfer_to", 422)
    if meeting is not None:
        if meeting.group_id != group_id:
            fail("needs_meeting", "approval_needs_meeting", 409)
        require_open(meeting)
    elif kind in GOES_OUT:
        fail("needs_meeting", "approval_needs_meeting", 409)
    row = BankTransaction(id=id or new_id(), group_id=group_id, bank_account_id=account.id, kind=kind, amount=amount,
                          value_date=value_date, mode=mode, reference=clean_text(reference, 40),
                          cheque_no=clean_text(cheque_no, 20), to_account_id=to.id if to else None,
                          meeting_id=meeting.id if meeting else None, created_by=created_by)
    _check_funds(session, row, account)
    session.add(row)
    session.flush()
    return row


def describe(session: Session, row: BankTransaction | dict[str, Any]) -> Line:
    """What the bank transaction does, in one spoken sentence."""
    data = row if isinstance(row, dict) else {"kind": row.kind, "amount": row.amount,
                                              "bank_account_id": row.bank_account_id,
                                              "to_account_id": row.to_account_id}
    account = session.get(BankAccount, data["bank_account_id"])
    values: dict[str, Any] = {"amount": data["amount"], "account": account_line(account)}
    if data["kind"] == "transfer":
        values["to"] = account_line(session.get(BankAccount, data["to_account_id"]))
    return say(f"bank_tx_{data['kind']}", **values)


def read_back(session: Session, row: BankTransaction) -> Line:
    what, question = describe(session, row), say("rb_question")
    return Line(f"{what.speak} {question.speak}", f"{what.show} {question.show}")


def get_bank_transaction(session: Session, row_id: str) -> BankTransaction:
    row = session.get(BankTransaction, row_id)
    if row is None:
        raise api_error("unknown_bank_transaction", "bank_tx_unknown", 404)
    return row


def _post(session: Session, row: BankTransaction, *, key: str, created_by: str, proposal_id: str | None = None):
    account = group_account(session, row.group_id, row.bank_account_id)
    to = group_account(session, row.group_id, row.to_account_id) if row.to_account_id else None
    _check_funds(session, row, account)
    return post(session, row.group_id, lines_for(row.kind, row.amount, account, to), key=key, kind=ENTRY_KIND,
                created_by=created_by, narration=f"bank_{row.kind}", meeting_id=row.meeting_id,
                proposal_id=proposal_id)


def confirm_bank_transaction(session: Session, row: BankTransaction, *, said: str,
                             confirmed_by: str) -> BankTransaction:
    """After the read-back: "haan" posts a deposit, charge or interest, and asks the office bearers
    for a withdrawal or transfer; "nahi" cancels."""
    from ..voice.parse.intents import NO, YES, yes_no

    if row.status != PENDING:
        fail("not_pending", "group_tx_not_pending", 409)
    answer = yes_no(said)
    if answer == NO:
        row.status, row.decided_at = CANCELLED, now()
    elif answer != YES:
        fail("say_again", "turn_say_again", 422)
    elif row.kind in STAYS_OR_COMES_IN:
        if row.meeting_id:
            require_open(session.get(Meeting, row.meeting_id))
        entry = _post(session, row, key=f"bank:{row.id}", created_by=confirmed_by)
        row.status, row.entry_id, row.decided_at = POSTED, entry.id, now()
    else:
        _check_funds(session, row, group_account(session, row.group_id, row.bank_account_id))
        p = create_proposal(session, row.group_id, f"bank_{row.kind}",
                            {"bank_transaction_id": row.id, "kind": row.kind, "amount": row.amount,
                             "bank_account_id": row.bank_account_id, "to_account_id": row.to_account_id,
                             "value_date": row.value_date.isoformat(), "mode": row.mode,
                             "reference": row.reference, "cheque_no": row.cheque_no},
                            requested_by=confirmed_by, meeting_id=row.meeting_id)
        row.status, row.proposal_id = PROPOSED, p.id
    session.add(row)
    session.flush()
    return row


def _execute(session: Session, p: Proposal) -> dict[str, Any]:
    data = payload_of(p)
    row = session.get(BankTransaction, data["bank_transaction_id"])
    if row is None or row.status != PROPOSED or row.proposal_id != p.id:
        raise api_error("not_proposed", "group_tx_not_pending", 409)
    entry = _post(session, row, key=f"proposal:{p.id}", created_by=p.requested_by, proposal_id=p.id)
    row.status, row.entry_id, row.decided_at = POSTED, entry.id, now()
    session.add(row)
    return {"entry_id": entry.id, "bank_transaction_id": row.id}


@executor("bank_withdrawal")
def _withdraw(session: Session, p: Proposal) -> dict[str, Any]:
    """The office bearers approved taking money out of the bank into the cash box."""
    return _execute(session, p)


@executor("bank_transfer")
def _transfer(session: Session, p: Proposal) -> dict[str, Any]:
    """The office bearers approved moving money to another of the group's bank accounts."""
    return _execute(session, p)


def describe_proposal(session: Session, p: Proposal) -> Line:
    return describe(session, payload_of(p))


def status_of(session: Session, row: BankTransaction) -> str:
    """Where it stands: a proposal that was turned down, expired or failed says so."""
    if row.status == PROPOSED and row.proposal_id:
        p = session.get(Proposal, row.proposal_id)
        if p is not None and p.status in ("rejected", "expired", "cancelled", "failed"):
            return p.status
    return row.status


def transactions_of(session: Session, group_id: str, account_id: str | None = None) -> list[BankTransaction]:
    query = select(BankTransaction).where(BankTransaction.group_id == group_id)
    if account_id:
        query = query.where(BankTransaction.bank_account_id == account_id)
    return list(session.exec(query.order_by(BankTransaction.id)).all())
