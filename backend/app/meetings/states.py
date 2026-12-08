"""A meeting's states and types, shared by every part of the meetings module.

    opening ──opening quorum (lifecycle)──▶ open ──cash count (cash_check)──▶ closed ──seal (seal)──▶ sealed
"""

from __future__ import annotations

from ..core.errors import fail
from .models import Meeting

OPENING, OPEN, CLOSED, SEALED = "opening", "open", "closed", "sealed"
REGULAR, CUTOFF = "regular", "cutoff"           # LokOS's meeting types
HELD = (CLOSED, SEALED)


def require_open(meeting: Meeting) -> None:
    """Turns, attendance and group money only while the meeting is open: after the opening
    quorum, before the cash count closes it."""
    if meeting.status == OPENING:
        fail("meeting_not_opened", "meeting_waiting_opening", 409)
    if meeting.status != OPEN:
        fail("meeting_closed", "meeting_not_open", 409)


def clean_text(text: str, limit: int = 300) -> str:
    """What was said, on one line, cut to a length the screen can show."""
    return " ".join((text or "").split())[:limit]
