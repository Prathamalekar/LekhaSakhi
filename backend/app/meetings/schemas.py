"""Request and response bodies for the meetings endpoints beyond today's (app.schemas)."""

from __future__ import annotations

from datetime import date as Date, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

from ..approvals.schemas import ProposalOut
from ..schemas import AlternativeIn, CashRupees, MeetingOut, PhraseOut, Rupees, Source, TransactionOut

Reason = Annotated[str, Field(max_length=300)]
Said = Annotated[str, Field(min_length=1, max_length=200)]


class PlannedOut(BaseModel):
    date: Date
    status: str                       # held | extra | missed | due | upcoming
    meeting_id: str | None
    number: int | None


class MarkIn(BaseModel):
    member_id: str
    present: bool = True
    late: bool = False
    reason: Reason = ""


class MarksIn(BaseModel):
    marks: list[MarkIn] = Field(min_length=1, max_length=200)


class MarkOut(BaseModel):
    member_id: str
    present: bool
    late: bool
    reason: str
    paid_by_member_id: str | None


class DuesOut(BaseModel):
    member_id: str
    savings: int
    voluntary: int
    interest: int
    instalment: int
    fines: int
    arrears: int
    total: int
    paid: dict[str, int]
    left: int
    line: PhraseOut


class AgendaItemOut(BaseModel):
    kind: str                         # dues | request | group_due | reminder
    line: PhraseOut
    member_id: str | None = None
    dues: DuesOut | None = None
    proposal_id: str | None = None


class AgendaOut(BaseModel):
    meeting_id: str
    items: list[AgendaItemOut]


class TurnIn(BaseModel):
    member_id: str
    paid_by_member_id: str | None = None   # she is away; this member brought her money


class TurnOut(BaseModel):
    id: str
    meeting_id: str
    member_id: str
    status: str                       # active | done | left
    paid_by_member_id: str | None
    dues: DuesOut
    recheck: str | None = None        # the server referee's mark: amounts_differ | not_understood


class RecordIn(BaseModel):
    savings: Rupees = 0
    repayment: Rupees = 0
    fine: Rupees = 0
    transcript: str | None = None
    alternatives: list[AlternativeIn] = []
    confidence: float | None = None
    source: Source = "browser"


class SaidIn(BaseModel):
    said: Said


class WithdrawalIn(BaseModel):
    """Savings handed back to her from one type of her savings."""
    member_id: str
    amount: int = Field(strict=True, gt=0)
    savings_type: str = "compulsory"            # compulsory | voluntary | health_savings | food_security_savings


class ConfirmTurnIn(BaseModel):
    said: Said | None = None          # what she said; the app may have heard the "haan" itself


class CorrectTurnIn(BaseModel):
    field: Literal["savings", "repayment", "fine"]
    amount: Rupees
    reason: Reason = ""               # needed after "haan": why it is being changed


class CorrectTurnOut(BaseModel):
    pending: TransactionOut | None = None   # fixed before "haan": read it back again
    proposal: ProposalOut | None = None     # after "haan": two office bearers decide


class GroupTransactionIn(BaseModel):
    kind: Literal["bank_deposit", "bank_withdrawal", "vo_repayment", "expense", "grant", "other_receipt"]
    amount: CashRupees
    interest: CashRupees = 0
    mode: Literal["cash", "bank", "online"] = "cash"
    institution: Literal["", "VO", "CLF", "SRLM", "Bank", "Others"] = ""
    reference: Annotated[str, Field(max_length=40)] = ""
    purpose: Annotated[str, Field(max_length=200)] = ""


class GroupTransactionOut(BaseModel):
    id: str
    meeting_id: str
    kind: str
    amount: int
    interest: int
    mode: str
    institution: str
    reference: str
    purpose: str
    status: str                       # pending | posted | proposed | cancelled | rejected | expired | failed
    entry_id: str | None
    proposal_id: str | None
    read_back: PhraseOut


class CloseOut(BaseModel):
    meeting: MeetingOut
    closing_cash: int | None
    closing_bank: int | None
    totals: dict[str, Any]            # what the seal will cover (meeting_summary)


class PracticeTurnIn(RecordIn):
    member_id: str


class PracticeOut(BaseModel):
    id: str
    status: str
    turns: int
    collected: int
    members: dict[str, dict[str, int]]
    waiting: dict[str, Any] | None
    line: PhraseOut | None = None


class MovementOut(BaseModel):
    """Money in and out of the cash box or the bank in one meeting."""
    model_config = {"populate_by_name": True}

    in_: int = Field(alias="in")
    out: int


class GroupMoneyOut(BaseModel):
    id: str
    kind: str
    amount: int
    interest: int
    mode: str


class MeetingTotalsOut(BaseModel):
    """What a meeting's seal covers: totals by head and by member, cash and bank, group money."""
    meeting_id: str
    number: int
    date: Date
    type: str
    verified: bool
    opening_reason: str
    present: list[str]                  # member ids
    late: list[str]
    paid_by: dict[str, str]             # member id -> who paid for her
    totals: dict[str, int]              # savings | interest | principal | fine
    by_member: dict[str, int]
    collected: int
    group_transactions: list[GroupMoneyOut]
    cash: MovementOut
    bank: MovementOut
    cash_expected: int
    counted_cash: int
    cash_reason: str
    closing_cash: int | None
    closing_bank: int | None
    entries: list[int]                  # journal entry seqs
    notes_hash: str | None
    cutoff_sheet_hash: str | None = None    # a cut-off meeting only


class AttendanceSetOut(BaseModel):
    ok: bool
    present_member_ids: list[str]


class RecheckOut(BaseModel):
    """A confirmed turn the server referee marked: what the phone recorded and what the server read."""
    turn_id: str
    meeting_id: str
    member_id: str
    reason: str                       # amounts_differ | not_understood
    recorded: dict[str, int]          # savings, repayment, fine: the amounts she said "haan" to
    heard: dict[str, Any]             # the server parser's reading: result, amounts, warnings
    cleared_by: str | None = None
    cleared_at: datetime | None = None
    note: str | None = None
    line: PhraseOut


class RecheckClearIn(BaseModel):
    note: str = Field(min_length=1, max_length=500)   # what was found: "paper says 200, correction asked"
