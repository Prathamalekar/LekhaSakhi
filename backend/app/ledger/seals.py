"""Meeting seals: the meeting's totals, tied to the books' hash chain and to the previous seal.

`seal_payload` adds the chain's head (the last entry's number and hash) and the previous seal's
hash to the meeting's own summary. The office bearers sign a meeting_seal proposal holding that
payload; `store_seal` keeps it once approved. After the seal, changing any entry up to that
number, or the seal, or its signatures, is visible to "Hisaab jaanchiye" (trust.verify).
"""

from __future__ import annotations

import json
from typing import Any

from sqlmodel import Session, select

from ..core.errors import fail
from ..core.hashing import canonical_json, sha256_hex
from .chain import GENESIS
from .models import JournalEntry, Seal

SEAL_VERSION = 1


def last_seal(session: Session, group_id: str) -> Seal | None:
    return session.exec(select(Seal).where(Seal.group_id == group_id).order_by(Seal.seq.desc()).limit(1)).first()  # type: ignore[attr-defined]


def chain_head(session: Session, group_id: str) -> tuple[int, str]:
    last = session.exec(select(JournalEntry).where(JournalEntry.group_id == group_id)
                        .order_by(JournalEntry.seq.desc()).limit(1)).first()  # type: ignore[attr-defined]
    return (last.seq, last.hash) if last else (0, GENESIS)


def seal_payload(session: Session, group_id: str, meeting_summary: dict[str, Any]) -> dict[str, Any]:
    """What the office bearers sign: the meeting's summary, the books' head and the previous seal."""
    seq, head = chain_head(session, group_id)
    previous = last_seal(session, group_id)
    return {"v": SEAL_VERSION, "group_id": group_id, **meeting_summary, "last_entry_seq": seq,
            "last_entry_hash": head, "prev_seal_hash": previous.payload_hash if previous else GENESIS}


def store_seal(session: Session, group_id: str, meeting_id: str, payload: dict[str, Any], proposal_id: str) -> Seal:
    """Keep an approved seal. Refused if the books or the seals moved on since it was signed."""
    seq, head = chain_head(session, group_id)
    previous = last_seal(session, group_id)
    if (seq, head) != (payload["last_entry_seq"], payload["last_entry_hash"]) or \
            (previous.payload_hash if previous else GENESIS) != payload["prev_seal_hash"]:
        fail("books_moved", "seal_books_moved", 409)
    seal = Seal(group_id=group_id, meeting_id=meeting_id, seq=(previous.seq + 1) if previous else 1,
                payload=canonical_json(payload).decode("utf-8"), payload_hash=sha256_hex(canonical_json(payload)),
                prev_seal_hash=payload["prev_seal_hash"], proposal_id=proposal_id)
    session.add(seal)
    session.flush()
    return seal


def has_seal(session: Session, group_id: str) -> bool:
    return last_seal(session, group_id) is not None


def payload_of(seal: Seal) -> dict[str, Any]:
    return json.loads(seal.payload)
