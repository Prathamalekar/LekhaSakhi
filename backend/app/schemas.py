"""Request and response shapes for every endpoint (the error shape is in app.core.errors).

Money fields are strict ints: 100.0, 100.5 and "100" are all refused with
a 422, so a float can never enter the money path through the API.
"""

from __future__ import annotations

from datetime import date as Date, datetime as Datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field

Rupees = Annotated[int, Field(ge=0, le=50_000, strict=True)]
CashRupees = Annotated[int, Field(ge=0, le=10_00_000, strict=True)]
Expect = Literal["amounts", "yes_no", "field", "one_amount", "cash_count", "balance_question", "notes_action",
                 "intent", "member"]
Source = Literal["browser", "server", "sarvam", "wispr", "keypad", "vosk"]   # vosk: older rows
FieldName = Literal["savings", "repayment", "fine"]


class PhraseOut(BaseModel):
    speak: str   # Devanagari, for the voice
    show: str    # Roman, for the screen


class MemberOut(BaseModel):
    id: str
    name_roman: str
    name_devanagari: str
    savings_total: int
    loan_principal: int
    interest_due: int
    status: str = "active"        # active | inactive | left | deceased (registry)


class GroupOut(BaseModel):
    id: str
    name: str
    savings_per_meeting: int
    interest_rate_percent_per_month: int
    meeting_frequency: str
    opening_earnings: int = 0
    khata: "KhataOut"
    members: list[MemberOut]


class GroupTotalsOut(BaseModel):
    """What any member may know of the group's money: totals, never a name or another's balance."""
    group_id: str
    name: str
    members: int                # active members
    savings: int
    loans_out: int
    earnings: int
    cash: int                   # in the cash box and the bank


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
    id: str
    number: int
    date: Date
    status: str                        # opening | open | closed | sealed
    verified: bool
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


class ConsentAnswer(BaseModel):
    """Her answer to the consent notice, as heard, before anything about her is saved."""
    purposes: list[str] = Field(min_length=1, max_length=10)
    said: Annotated[str, Field(min_length=1, max_length=200)]
    notice_version: str
    language: str = "hi"


class MemberIn(BaseModel):
    name_roman: Annotated[str, Field(min_length=1, max_length=60)]
    name_devanagari: Annotated[str, Field(max_length=60)] = ""
    savings_total: CashRupees = 0      # opening balances, whole rupees
    loan_principal: CashRupees = 0
    aliases: list[Annotated[str, Field(max_length=60)]] = []   # other spellings: become name variants
    consent: ConsentAnswer | None = None                       # required: no consent, no member


class ResetIn(BaseModel):
    with_demo: bool = True


class MeetingOut(BaseModel):
    id: str
    number: int
    type: str                          # regular | cutoff
    date: Date
    status: str                        # opening | open | closed | sealed
    verified: bool                     # three office bearers opened it
    opening_reason: str = ""           # why it opened with two
    expected_cash: int | None
    counted_cash: int | None
    cash_reason: str = ""
    resumed: bool = False
    present_member_ids: list[str] = []
    opening_proposal_id: str | None = None   # sign it to open the meeting
    seal_proposal_id: str | None = None      # sign it to seal the meeting
    closing_cash: int | None = None          # the books' cash box balance when the money part closed
    closing_bank: int | None = None          # and the bank's
    waiting_proposals: int = 0               # still to decide before the meeting can close


class OpenWithReasonIn(BaseModel):
    reason: Annotated[str, Field(min_length=1, max_length=500)]


class AttendanceIn(BaseModel):
    present_member_ids: list[str]


class AlternativeIn(BaseModel):
    text: str
    confidence: float = 0.0


class UnderstandIn(BaseModel):
    meeting_id: str
    member_id: str | None = None
    expect: Expect
    transcript: str = ""
    alternatives: list[AlternativeIn] = []
    confidence: float | None = None
    source: Source = "browser"
    # for expect="intent": what the app was waiting for (confirm after a read-back, turn for money)
    waiting_for: Literal["confirm", "turn"] | None = None


class UnderstandOut(BaseModel):
    result: str                       # clear | only_total | unclear | unusual | too_noisy | two_speakers | yes | no | ok
    savings: int | None = None
    repayment: int | None = None
    fine: int | None = None
    voluntary: int | None = None      # the part of savings above the compulsory amount (already in savings)
    other: int | None = None          # another receipt (a fee): recorded as group money in, not in her turn
    total: int | None = None
    answer: str | int | None = None   # yes_no / field / one_amount / cash_count / balance_question / intent / member id
    confidence: float | None = None   # for expect="member": how sure the name match is
    candidates: list[str] = []        # for expect="member": the two members it could not choose between
    line: PhraseOut | None = None     # what to say next; None = repeat the last question
    warnings: list[str] = []
    unusual: list[str] = []
    transcript: str = ""


class TransactionCreate(BaseModel):
    meeting_id: str
    member_id: str
    savings: Rupees = 0
    repayment: Rupees = 0
    fine: Rupees = 0
    transcript: str | None = None
    alternatives: list[AlternativeIn] = []
    confidence: float | None = None
    source: Source = "browser"


class EntryOut(BaseModel):
    id: str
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
    id: str                           # any pending row id works for confirm/correct
    turn_id: str | None = None        # the turn it was said in (meetings.turns)
    meeting_id: str
    member_id: str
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
    member_id: str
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


NoteCount = Annotated[int, Field(ge=0, le=10_000, strict=True)]


class CashCountIn(BaseModel):
    """The treasurer's count: a total, or the note counter's notes (500, 200, 100, 50, 20, 10, coins)."""
    counted: CashRupees | None = None
    notes: dict[Literal["500", "200", "100", "50", "20", "10", "coins"], NoteCount] | None = None
    reason: Annotated[str, Field(max_length=500)] = ""    # why it differs, as said


class CashCountOut(BaseModel):
    matches: bool
    expected: int
    counted: int
    difference: int                   # expected - counted: positive = cash short
    explained: bool                   # a difference came with its reason
    closed: bool                      # the money part is over: next, the seal
    waiting_proposals: int            # proposals to decide before it can close
    recheck_member_ids: list[str]
    line: PhraseOut


class CorrectionIn(BaseModel):
    entry_id: str
    reason: Annotated[str, Field(min_length=1, max_length=300)]


class EntryRowOut(BaseModel):
    """One journal entry, for the ledger screen and for choosing a correction."""
    id: str
    seq: int
    kind: str
    narration: str
    meeting_id: str | None
    member_id: str | None
    amount: int                       # the entry's total (its debits)
    created_at: Datetime
    reversed_by: str | None = None


class BooksCheckOut(BaseModel):
    """"Hisaab jaanchiye": fine, or the first problem in plain words."""
    ok: bool
    entries: int
    seals: int
    problem: str | None
    seq: int | None                   # the first wrong entry or seal number
    line: PhraseOut


class BalanceOut(BaseModel):
    member_id: str
    kind: Literal["savings", "loan"]
    amount: int
    line: PhraseOut


class TtsIn(BaseModel):
    """A fixed phrase by its key (cached after the first time), or a line of text."""
    text: Annotated[str, Field(max_length=500)] = ""
    phrase_key: str | None = None
    language: str = "hi"
    voice: str | None = None          # default: the language's "sakhi" voice
    pace: float = 1.0                 # 0.5 to 2.0


class HeardOut(BaseModel):
    alternatives: list[AlternativeIn]
    provider: str
    language: str


class SpokenOut(BaseModel):
    audio_base64: str
    mime: str
    provider: str                     # sarvam | cache
    voice: str
    cached: bool


class LanguageOut(BaseModel):
    code: str
    name: str
    name_roman: str
    script: str
    speech_code: str
    voices: list[str]
    default_voice: str


# ---- Meeting notes (docs/NOTES_ARCHITECTURE.md) -------------------------------------------

UtteranceKind = Literal["payment_turn", "discussion", "closing_question"]


class UtteranceIn(BaseModel):
    kind: UtteranceKind = "discussion"
    member_id: str | None = None
    text: Annotated[str, Field(min_length=1, max_length=1000)]
    alternatives: list[AlternativeIn] = []
    confidence: float | None = None
    source: Source = "browser"


class UtteranceOut(BaseModel):
    id: str               # u17
    seq: int
    kind: str
    member_id: str | None
    text: str
    confidence: float | None
    spoken_at: str
    source: str


class DictateOut(BaseModel):
    utterance: UtteranceOut
    provider: str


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
    meeting_id: str | None = None
    context_member_id: str | None = None     # the member the last answer was about ("और उसका लोन?")


class AskOut(BaseModel):
    question: str
    answer: PhraseOut
    tool: str
    args: dict
    via: str                  # rules (no tokens) | gemini (one function call) | fallback
    model: str | None = None
    member_id: str | None = None
    data: dict = {}
    notes: list[str] = []
    pending_action: dict | None = None    # waiting for "haan": POST /api/assistant/actions/{id}/answer


class ActionAnswerIn(BaseModel):
    text: str = ""                          # what was said ("haan", "nahi", ...)
    alternatives: list[str] = []
    decision: Literal["yes", "no"] | None = None   # a tap on Haan / Nahi


class ActionAnswerOut(BaseModel):
    """"submitted": the request now waits for the office bearers' fingerprints; nothing has moved."""
    result: Literal["submitted", "cancelled", "unclear", "refused"]
    answer: PhraseOut
    action_id: str
    member_id: str
    fund_balance: int          # khata available after the answer
    savings_total: int
    loan_principal: int
    status: str                # the proposal's status: waiting, cancelled, ...
    needs: int                 # how many office bearers must sign


class ProviderOut(BaseModel):
    """One voice or language service: what was chosen, what runs, and each option's status
    ("ready", "key not set", "not running"). Never a key."""
    chosen: str
    active: str
    options: dict[str, str]
    model: str | None = None
    fallback_model: str | None = None


class ConfigOut(BaseModel):
    version: str
    providers: dict[str, ProviderOut]


class OkOut(BaseModel):
    ok: bool


class MoneyStatusOut(BaseModel):
    paused: bool                        # the emergency stop: no money proposal runs while it is on


class ReadbackItemOut(BaseModel):
    id: str
    number: int
    speak: str
    show: str


class ReadbackSectionOut(BaseModel):
    key: str
    kind: str                           # approve | uncertain
    status: str
    speak: str
    show: str
    items: list[ReadbackItemOut]


class NotesReadbackOut(BaseModel):
    version: int
    status: str
    drafted_by: str
    intro: PhraseOut
    money: PhraseOut
    sections: list[ReadbackSectionOut]
    final: PhraseOut


class NoteCorrectedOut(BaseModel):
    section_key: str
    section: ReadbackSectionOut | None  # none once its last item is removed
    notes: NotesOut
