"""The hash chain: each journal entry's hash covers its content and the previous entry's hash.

`entry_hash` is the chain's format. It must never change for entries already written: a new
format gets a new version number and verify_chain picks the function by the version it reads.
The phone will compute the same bytes (core.hashing.canonical_json) for its provisional entries.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from sqlmodel import Session, select

from ..core.hashing import canonical_json, sha256_hex
from .models import Account, JournalEntry, Posting

GENESIS = "0" * 64
HASH_VERSION = 1


def stamp(when: datetime) -> str:
    """A time as the chain writes it: UTC, to the microsecond (what PostgreSQL keeps)."""
    if when.tzinfo is None:
        raise ValueError("chain times must be timezone-aware")
    return when.astimezone(timezone.utc).isoformat(timespec="microseconds")


def entry_hash(*, group_id: str, seq: int, idempotency_key: str, kind: str, narration: str,
               meeting_id: str | None, member_id: str | None, proposal_id: str | None, reverses_id: str | None,
               created_by: str, created_at: datetime, prev_hash: str,
               lines: list[tuple[str, int, int]]) -> str:
    """sha256 of the entry's canonical JSON. `lines` are (account code, debit, credit) in line order."""
    return sha256_hex(canonical_json({
        "v": HASH_VERSION, "group_id": group_id, "seq": seq, "key": idempotency_key, "kind": kind,
        "narration": narration, "meeting_id": meeting_id, "member_id": member_id, "proposal_id": proposal_id,
        "reverses_id": reverses_id, "created_by": created_by, "created_at": stamp(created_at),
        "prev_hash": prev_hash, "lines": [[code, debit, credit] for code, debit, credit in lines]}))


def hash_of(entry: JournalEntry, lines: list[tuple[str, int, int]]) -> str:
    return entry_hash(group_id=entry.group_id, seq=entry.seq, idempotency_key=entry.idempotency_key,
                      kind=entry.kind, narration=entry.narration, meeting_id=entry.meeting_id,
                      member_id=entry.member_id, proposal_id=entry.proposal_id, reverses_id=entry.reverses_id,
                      created_by=entry.created_by, created_at=entry.created_at, prev_hash=entry.prev_hash,
                      lines=lines)


@dataclass(frozen=True)
class ChainCheck:
    ok: bool
    entries: int                   # how many entries were checked
    last_hash: str                 # the hash of the last good entry (GENESIS if none)
    broken_seq: int | None = None  # the first entry that is wrong
    problem: str | None = None     # missing | out_of_order | changed | unbalanced


def entries_with_lines(session: Session, group_id: str, upto_seq: int | None = None, *,
                       meeting_id: str | None = None, ids: list[str] | None = None):
    """Every entry of the group in order (only one meeting's, or only these, if asked), each with
    its (code, debit, credit) lines."""
    query = select(JournalEntry).where(JournalEntry.group_id == group_id)
    if upto_seq is not None:
        query = query.where(JournalEntry.seq <= upto_seq)
    if meeting_id is not None:
        query = query.where(JournalEntry.meeting_id == meeting_id)
    if ids is not None:
        query = query.where(JournalEntry.id.in_(ids))  # type: ignore[attr-defined]
    entries = list(session.exec(query.order_by(JournalEntry.seq)).all())
    codes = {a.id: a.code for a in session.exec(select(Account).where(Account.group_id == group_id)).all()}
    lines: dict[str, list[tuple[int, str, int, int]]] = {e.id: [] for e in entries}
    if entries:
        for p in session.exec(select(Posting).where(Posting.entry_id.in_(list(lines)))).all():  # type: ignore[attr-defined]
            lines[p.entry_id].append((p.line, codes.get(p.account_id, f"?{p.account_id}"), p.debit, p.credit))
    return [(e, [(code, d, c) for _, code, d, c in sorted(lines[e.id])]) for e in entries]


def verify_chain(session: Session, group_id: str, upto_seq: int | None = None) -> ChainCheck:
    """Prove nothing changed: walk the group's entries from the first, recomputing every hash."""
    previous, count = GENESIS, 0
    for expected_seq, (entry, lines) in enumerate(entries_with_lines(session, group_id, upto_seq), start=1):
        if entry.seq != expected_seq:
            return ChainCheck(False, count, previous, expected_seq, "missing")
        if entry.prev_hash != previous:
            return ChainCheck(False, count, previous, entry.seq, "out_of_order")
        if hash_of(entry, lines) != entry.hash:
            return ChainCheck(False, count, previous, entry.seq, "changed")
        if len(lines) < 2 or sum(d for _, d, _ in lines) != sum(c for _, _, c in lines):
            return ChainCheck(False, count, previous, entry.seq, "unbalanced")
        previous, count = entry.hash, count + 1
    return ChainCheck(True, count, previous)
