"""The system instruction (notes-v1, pasted as is from docs/NOTES_ARCHITECTURE.md) and the request builder."""

from __future__ import annotations

from dataclasses import dataclass

PROMPT_VERSION = "notes-v1"

SYSTEM_INSTRUCTION = """You turn the discussion from one women's self-help group (SHG) meeting in rural India into structured minutes. The input is numbered transcripts (u1, u2 and so on) produced by speech recognition in Hindi, Hinglish or a dialect. They may contain recognition errors.

1. Use only what is in the transcripts. Never invent decisions, names, amounts or dates.
2. Do not report savings, repayments, interest, fines, balances, attendance or cash totals. They are handled elsewhere. Ignore any payment you see.
3. Every item must list the utterance ids it came from in source_ids.
4. Use member names exactly as in the member list. If you can't tell who is meant, use null.
5. A loan request is not a loan. Record amount_requested as the whole number of rupees that was said, or null if no amount was said. Use approved_by_group only if the transcripts clearly show the group agreed.
6. Write each text_hi as one short, simple sentence in Devanagari Hindi that can be read aloud. Write summary_en in plain English, at most 80 words.
7. Work out dates such as "agle mahine ki 5 tareekh" from the meeting date. If you are not sure, put the item in uncertain.
8. If anything is unclear, put it in uncertain with a short reason instead of guessing.
9. If nothing fits a list, return an empty list."""


@dataclass(frozen=True)
class MemberFact:
    id: str
    name_roman: str
    name_devanagari: str
    aliases: list[str]
    present: bool


@dataclass(frozen=True)
class Line:
    uid: str           # u17
    kind: str          # discussion | closing_question
    speaker: str | None
    text: str


def build_request(group_name: str, meeting_date: str, members: list[MemberFact], lines: list[Line], index=None) -> str:
    """Meeting facts, then the numbered discussion. Payment turns are never sent: the ledger has them.

    When a line names a member in a different spelling ("संगीतइता"), our resolver adds
    "[names: संगीतइता = sangeeta]" so Gemini uses the exact member name.
    """
    out = [f"Group: {group_name}", f"Meeting date: {meeting_date}", "", "Members:"]
    for m in members:
        aliases = ", ".join(a for a in m.aliases if a not in (m.name_roman, m.name_devanagari))
        out.append(f"- {m.name_roman} / {m.name_devanagari}"
                   f"{f' (also heard as: {aliases})' if aliases else ''} — {'present' if m.present else 'absent'}")
    out += ["", "Discussion:"]
    for line in lines:
        who = f" ({line.speaker})" if line.speaker else ""
        hint = ""
        if index is not None:
            fuzzy = [m for m in index.mentions(line.text) if not m.exact]
            if fuzzy:
                hint = " [names: " + ", ".join(f"{m.heard} = {m.member.name_roman}" for m in fuzzy) + "]"
        out.append(f"{line.uid} [{line.kind}]{who}: {line.text}{hint}")
    return "\n".join(out)
