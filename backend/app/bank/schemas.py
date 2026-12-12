"""bank's response shapes: accounts as the app shows them (numbers masked), bank transactions,
statement rows, reconciliation, balance checks, the treasurer's tasks and UPI requests. Made from
bank's own classes (core.shapes)."""

from __future__ import annotations

from pydantic import BaseModel

from ..approvals.schemas import ProposalOut
from ..core.shapes import model_of
from ..registry.bank_accounts import AccountView
from ..schemas import PhraseOut
from .models import BankStatementLine, BankTask, BankTransaction, UpiRequest
from .reconcile import BalanceCheck, Reconciliation

BankAccountViewOut = model_of("BankAccountViewOut", AccountView)
BankAccountBalanceOut = model_of("BankAccountBalanceOut", AccountView, book_balance=int)
BankTransactionOut = model_of("BankTransactionOut", BankTransaction, proposal=(ProposalOut | None, None))
StatementRowOut = model_of("StatementRowOut", BankStatementLine, exclude=("fingerprint",),
                           line=(PhraseOut | None, None))
ReconciliationOut = model_of("ReconciliationOut", Reconciliation, statement_rows=int, line=PhraseOut)
BalanceCheckOut = model_of("BalanceCheckOut", BalanceCheck, line=PhraseOut)
BankTaskOut = model_of("BankTaskOut", BankTask)
UpiRequestOut = model_of("UpiRequestOut", UpiRequest)
# A payment the bank credited carries its read-back, while it waits for her "haan".
UpiRequestLineOut = model_of("UpiRequestLineOut", UpiRequest, line=(PhraseOut | None, None))


class BankTransactionLineOut(BaseModel):
    transaction: BankTransactionOut             # type: ignore[valid-type]
    line: PhraseOut


class ScannedOut(BaseModel):
    rows: list[StatementRowOut]                 # type: ignore[valid-type]  # each read back before use
    known: int                                  # rows already stored, not added again


class StatementImportOut(BaseModel):
    added: int
    known: int
    line: PhraseOut


class UpiLinkOut(BaseModel):
    request: UpiRequestOut                      # type: ignore[valid-type]
    link: str                                   # upi://pay?..., the phone draws the QR


class UpiMatchOut(BaseModel):
    request: UpiRequestOut                      # type: ignore[valid-type]
    row: StatementRowOut                        # type: ignore[valid-type]
    line: PhraseOut
