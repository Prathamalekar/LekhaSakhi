"""Request and response shapes for every endpoint, plus the one error shape.

Money fields are strict ints: 100.0, 100.5 and "100" are all refused with
a 422, so a float can never enter the money path through the API.
"""

from __future__ import annotations

from datetime import date as Date
from typing import Annotated, Literal

from pydantic import BaseModel, Field

Rupees = Annotated[int, Field(ge=0, le=50_000, strict=True)]
CashRupees = Annotated[int, Field(ge=0, le=10_00_000, strict=True)]
Expect = Literal["amounts", "yes_no", "field", "one_amount", "cash_count", "balance_question", "notes_action"]
Source = Literal["browser", "sarvam", "vosk", "keypad"]
FieldName = Literal["savings", "repayment", "fine"]


class ApiError(Exception):
    """Raised by routes; main.py turns it into {"error": {code, message, speak, show}}."""

    def __init__(self, status: int, code: str, message: str, speak: str | None = None,
                 show: str | None = None) -> None:
        super().__init__(message)
        self.status, self.code, self.message, self.speak, self.show = status, code, message, speak, show


class PhraseOut(BaseModel):
    speak: str   # Devanagari, for the voice
    show: str    # Roman, for the screen


class MemberOut(BaseModel):
    id: int
    name_roman: str
    name_devanagari: str
    savings_total: int
    loan_principal: int
    interest_due: int


class GroupOut(BaseModel):
    id: int
    name: str
    savings_per_meeting: int
    interest_rate_percent_per_month: int
    meeting_frequency: str
    opening_earnings: int = 0
    khata: "KhataOut"
    members: list[MemberOut]


class KhataOut(BaseModel):
    """The group's money, computed: total bachat + earnings - loans out = available."""
    savings: int
    earnings: int
    loans_out: int
    corpus: int
    available: int


class MeetingCreate(BaseModel):
    date: Date | None = None
    start_new: bool = False   # close the open meeting first and start a fresh one


class MeetingListItem(BaseModel):
    id: int
    date: Date
    status: str
    expected_cash: int | None
    counted_cash: int | None
    confirmed_total: int
    members_paid: int


class GroupIn(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=80)]
    savings_per_meeting: Rupees = 100
    interest_rate_percent_per_month: Annotated[int, Field(ge=0, le=10, strict=True)] = 1
    meeting_frequency: Literal["weekly", "fortnightly", "monthly"] = "monthly"
    opening_earnings: CashRupees | None = None   # interest + fines earned before the app; None keeps it


class MemberIn(BaseModel):
    name_roman: Annotated[str, Field(min_length=1, max_length=60)]
    name_devanagari: Annotated[str, Field(max_length=60)] = ""
    savings_total: CashRupees = 0      # opening balances, whole rupees
    loan_principal: CashRupees = 0
    aliases: list[Annotated[str, Field(max_length=60)]] = []


class ResetIn(BaseModel):
    with_demo: bool = True


class MeetingOut(BaseModel):
    id: int
    date: Date
    status: str
    expected_cash: int | None
    counted_cash: int | None
    resumed: bool = False
    present_member_ids: list[int] = []


class AttendanceIn(BaseModel):
    present_member_ids: list[int]


class AlternativeIn(BaseModel):
    text: str
    confidence: float = 0.0


class UnderstandIn(BaseModel):
    meeting_id: int
    member_id: int | None = None
    expect: Expect
    transcript: str = ""
    alternatives: list[AlternativeIn] = []
    confidence: float | None = None
    source: Source = "browser"


class UnderstandOut(BaseModel):
    result: str                       # clear | only_total | unclear | unusual | too_noisy | two_speakers | yes | no | ok
    savings: int | None = None
    repayment: int | None = None
    fine: int | None = None
    total: int | None = None
    answer: str | int | None = None   # for yes_no / field / one_amount / cash_count / balance_question
    line: PhraseOut | None = None     # what to say next; None = repeat the last question
    warnings: list[str] = []
    unusual: list[str] = []
    transcript: str = ""


class TransactionCreate(BaseModel):
    meeting_id: int
    member_id: int
    savings: Rupees = 0
    repayment: Rupees = 0
    fine: Rupees = 0
    transcript: str | None = None
    alternatives: list[AlternativeIn] = []
    confidence: float | None = None
    source: Source = "browser"


class EntryOut(BaseModel):
    id: int
    type: str
    amount: int
    status: str


class SplitOut(BaseModel):
    interest_due: int
    interest: int
    principal: int
    shortfall: int
    excess: int


class TransactionOut(BaseModel):
    id: int                           # any pending row id works for confirm/correct
    meeting_id: int
    member_id: int
    status: str
    savings: int
    repayment: int
    fine: int
    total: int
    entries: list[EntryOut]
    split: SplitOut | None
    unusual: list[str]
    read_back: PhraseOut
    shortfall_line: PhraseOut | None = None


class CorrectIn(BaseModel):
    field: FieldName
    amount: Rupees


class ConfirmOut(BaseModel):
    member: MemberOut
    entries: list[EntryOut]
    line: PhraseOut


class MemberSummary(BaseModel):
    member_id: int
    name_roman: str
    present: bool
    status: str                       # absent | waiting | pending | confirmed | recheck
    savings: int
    repayment: int
    fine: int


class SummaryOut(BaseModel):
    meeting: MeetingOut
    expected_cash: int
    members: list[MemberSummary]
    line: PhraseOut


class CashCountIn(BaseModel):
    counted: CashRupees


class CashCountOut(BaseModel):
    matches: bool
    expected: int
    counted: int
    difference: int                   # expected - counted: positive = cash short
    recheck_member_ids: list[int]
    line: PhraseOut


class BalanceOut(BaseModel):
    member_id: int
    kind: Literal["savings", "loan"]
    amount: int
    line: PhraseOut


class TtsIn(BaseModel):
    text: str
    provider: str = "sarvam"


# ---- Meeting notes (docs/NOTES_ARCHITECTURE.md) -------------------------------------------

UtteranceKind = Literal["payment_turn", "discussion", "closing_question"]


class UtteranceIn(BaseModel):
    kind: UtteranceKind = "discussion"
    member_id: int | None = None
    text: Annotated[str, Field(min_length=1, max_length=1000)]
    alternatives: list[AlternativeIn] = []
    confidence: float | None = None
    source: Source = "browser"


class UtteranceOut(BaseModel):
    id: str               # u17
    seq: int
    kind: str
    member_id: int | None
    text: str
    confidence: float | None
    spoken_at: str
    source: str


class DraftIn(BaseModel):
    force: bool = False


class NotesOut(BaseModel):
    version: int
    status: str           # draft | approved | superseded
    drafted_by: str       # model id or "template"
    warnings: list[str]
    notes: dict           # the full MeetingNotes
    line: PhraseOut | None = None   # e.g. "नोट्स साधारण तरीके से बनाए गए" when Gemini failed


class NoteCorrectIn(BaseModel):
    action: Literal["remove", "replace"]
    text_hi: Annotated[str, Field(max_length=200)] = ""


# ---- LekhaSakhi assistant ----------------------------------------------------------------

class AskIn(BaseModel):
    question: Annotated[str, Field(min_length=1, max_length=500)]
    alternatives: list[Annotated[str, Field(max_length=500)]] = []
    meeting_id: int | None = None
    context_member_id: int | None = None     # the member the last answer was about ("और उसका लोन?")


class AskOut(BaseModel):
    question: str
    answer: PhraseOut
    tool: str
    args: dict
    via: str                  # rules (no tokens) | gemini (one function call) | fallback
    model: str | None = None
    member_id: int | None = None
    data: dict = {}
    notes: list[str] = []
    pending_action: dict | None = None    # waiting for "haan": POST /api/assistant/actions/{id}/answer


class ActionAnswerIn(BaseModel):
    text: str = ""                          # what was said ("haan", "nahi", ...)
    alternatives: list[str] = []
    decision: Literal["yes", "no"] | None = None   # a tap on Haan / Nahi


class ActionAnswerOut(BaseModel):
    result: Literal["confirmed", "cancelled", "unclear", "refused"]
    answer: PhraseOut
    action_id: int
    member_id: int
    fund_balance: int          # khata available after the answer
    savings_total: int
    loan_principal: int
