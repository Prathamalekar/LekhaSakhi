"""The two shapes of meeting notes (docs/NOTES_ARCHITECTURE.md, "The notes structure").

NotesDraft is the only part Gemini writes: what was discussed. It has no money or
attendance fields at all, so Gemini can't write them even by mistake. MeetingNotes is
the saved whole: the checked draft plus the ledger part, which our own code fills in.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

SCHEMA_VERSION = "1"
MAX_ITEMS = 20
LoanStatus = Literal["requested", "approved_by_group", "deferred", "rejected"]


# ---- Draft part: written by Gemini -------------------------------------------------------

class Decision(BaseModel):
    text_hi: str = Field(description="What the group agreed, one short Devanagari Hindi sentence")
    text_en: str = Field(description="The same decision in plain English")
    source_ids: list[str] = Field(description="Utterance ids it came from, e.g. u17")


class LoanRequest(BaseModel):
    member_name: str | None = Field(description="Member name exactly as in the member list, or null")
    amount_requested: int | None = Field(description="Whole rupees exactly as said, or null if no amount was said")
    purpose_hi: str = Field(description="What the loan is for, short Devanagari Hindi")
    status: LoanStatus = Field(description="approved_by_group only if the transcripts clearly show the group agreed")
    source_ids: list[str] = Field(description="Utterance ids it came from")


class Issue(BaseModel):
    text_hi: str = Field(description="The problem raised, one short Devanagari Hindi sentence")
    raised_by: str | None = Field(description="Member name exactly as in the member list, or null")
    source_ids: list[str] = Field(description="Utterance ids it came from")


class ActionItem(BaseModel):
    who: str | None = Field(description="Member name exactly as in the member list, \"group\", or null")
    what_hi: str = Field(description="What will be done, one short Devanagari Hindi sentence")
    due_date: str | None = Field(description="YYYY-MM-DD, or null")
    source_ids: list[str] = Field(description="Utterance ids it came from")


class NextMeeting(BaseModel):
    date: str | None = Field(description="YYYY-MM-DD, or null")
    place_hi: str | None = Field(description="Where, short Devanagari Hindi, or null")
    source_ids: list[str] = Field(description="Utterance ids it came from; empty if nothing was said")


class Uncertain(BaseModel):
    text_hi: str = Field(description="What was unclear, short Devanagari Hindi")
    reason: str = Field(description="Why it is uncertain, short English")
    source_ids: list[str] = Field(description="Utterance ids it came from")


class NotesDraft(BaseModel):
    decisions: list[Decision] = Field(description="What the group agreed")
    loan_requests: list[LoanRequest] = Field(description="Loan requests; these are requests, not loans")
    issues: list[Issue] = Field(description="Problems raised")
    action_items: list[ActionItem] = Field(description="Who will do what")
    next_meeting: NextMeeting = Field(description="Next meeting date and place, if said")
    summary_en: str = Field(description="At most 80 words of plain English for officials")
    uncertain: list[Uncertain] = Field(description="Anything unclear, instead of guessing")


# ---- The JSON Schema sent to Gemini ------------------------------------------------------

# Keep it flat and to the keywords the structured-output docs support. No maxItems: Gemini 3.5 Flash-Lite
# rejects nested array limits ("too many states for serving"), so the checker keeps the first 20 items instead.
ALLOWED_KEYWORDS = {"type", "properties", "required", "items", "enum", "description", "anyOf"}


def gemini_schema() -> dict[str, Any]:
    """NotesDraft as a flat JSON Schema: $refs inlined, titles/defaults dropped, every field required."""
    raw = NotesDraft.model_json_schema()
    defs = raw.get("$defs", {})

    def clean(node: Any) -> Any:
        if isinstance(node, list):
            return [clean(n) for n in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            target = clean(defs[node["$ref"].split("/")[-1]])
            if "description" in node:
                target = {**target, "description": node["description"]}
            return target
        out: dict[str, Any] = {}
        for key, value in node.items():
            if key == "properties":
                out[key] = {name: clean(sub) for name, sub in value.items()}
                out["required"] = list(value.keys())     # Gemini always returns every field
            elif key in ALLOWED_KEYWORDS and key != "required":
                out[key] = clean(value)
        return out

    return clean({k: v for k, v in raw.items() if k != "$defs"})


# ---- Saved notes: checked draft + ledger part -----------------------------------------------

class StoredDecision(Decision):
    id: str
    edited_by_group: bool = False


class StoredLoanRequest(LoanRequest):
    id: str
    member_id: int | None = None
    edited_by_group: bool = False


class StoredIssue(Issue):
    id: str
    raised_by_id: int | None = None
    edited_by_group: bool = False


class StoredActionItem(ActionItem):
    id: str
    who_id: int | None = None
    edited_by_group: bool = False


class StoredNextMeeting(NextMeeting):
    id: str = "n1"
    edited_by_group: bool = False


class StoredUncertain(Uncertain):
    id: str
    edited_by_group: bool = False


class DiscussionLine(BaseModel):
    """Template notes only: every discussion line, unsummarised, so nothing said is lost."""
    id: str
    text_hi: str
    member_name: str | None = None
    source_ids: list[str]
    edited_by_group: bool = False


class Attendance(BaseModel):
    present: list[str]
    absent: list[str]


class Correction(BaseModel):
    member_name: str
    field: str
    old_amount: int
    new_amount: int


class MoneySummary(BaseModel):
    """Every rupee here is copied from the ledger by our code. Gemini never writes these."""
    savings: int
    repayment: int
    interest: int
    principal: int
    fine: int
    expected_cash: int
    counted_cash: int | None
    difference: int | None
    corrections: int


class Meta(BaseModel):
    drafted_by: str          # model id, or "template"
    schema_version: str = SCHEMA_VERSION
    prompt_version: str
    created_at: str
    last_seq: int = 0        # the last utterance included, to know if anything new was said
    warnings: list[str] = []


SECTION_KEYS = ("decisions", "loan_requests", "issues", "action_items", "next_meeting", "discussion", "uncertain")


class MeetingNotes(BaseModel):
    meeting_id: int
    group_name: str
    date: str
    attendance: Attendance
    money_summary: MoneySummary
    corrections: list[Correction] = []
    decisions: list[StoredDecision] = []
    loan_requests: list[StoredLoanRequest] = []
    issues: list[StoredIssue] = []
    action_items: list[StoredActionItem] = []
    next_meeting: StoredNextMeeting | None = None
    discussion: list[DiscussionLine] = []
    summary_en: str = ""
    uncertain: list[StoredUncertain] = []
    section_status: dict[str, str] = {}   # section key -> pending | approved
    meta: Meta
