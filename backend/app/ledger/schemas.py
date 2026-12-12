"""ledger's response shapes: the chart, the four books, the statements, positions, periods,
the daily fingerprint and the rebuild. Made from the ledger's own classes (core.shapes)."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel

from ..core.shapes import model_of
from .books import AccountLedger, Book, LoanLedger
from .fingerprint import Fingerprint, Proof
from .positions import Position
from .statements import BalanceSheet, IncomeAndExpenditure, ReceiptsAndPayments


class AccountOut(BaseModel):
    code: str
    name: str
    kind: str
    head: str
    member_id: str | None
    savings_type: str | None
    balance: int


BookOut = model_of("BookOut", Book, total_in=int, total_out=int)
LoanLedgerOut = model_of("LoanLedgerOut", LoanLedger)
AccountLedgerOut = model_of("AccountLedgerOut", AccountLedger, total_debit=int, total_credit=int)
ReceiptsAndPaymentsOut = model_of("ReceiptsAndPaymentsOut", ReceiptsAndPayments, total_receipts=int,
                                  total_payments=int, ties=bool)
IncomeAndExpenditureOut = model_of("IncomeAndExpenditureOut", IncomeAndExpenditure, total_income=int,
                                   total_expenditure=int, surplus=int)
BalanceSheetOut = model_of("BalanceSheetOut", BalanceSheet, total_assets=int, total_liabilities=int,
                           total_equity=int, balanced=bool)
PositionOut = model_of("PositionOut", Position, savings_total=int)
FingerprintOut = model_of("FingerprintOut", Fingerprint)
ProofOut = model_of("ProofOut", Proof)


class TrialBalanceRowOut(BaseModel):
    code: str
    name: str
    debit: int
    credit: int


class TrialBalanceOut(BaseModel):
    rows: list[TrialBalanceRowOut]
    total_debit: int
    total_credit: int
    balanced: bool


class PeriodOut(BaseModel):
    id: str
    kind: str                       # month | year
    start: date
    end: date
    last_entry_seq: int
    statements_hash: str
    closing_entry_id: str | None
    closed_at: datetime


class RebuildOut(BaseModel):
    entries: int
    matches: bool
    differences: list[tuple[str, int, int]]     # account, what the books held, what the replay gives
    unbalanced: list[int]                       # entry seqs whose postings do not balance
    trial_balance_ok: bool
    accounts: dict[str, int]
