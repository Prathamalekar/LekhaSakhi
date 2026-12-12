"""The change feed: a `change` row for every insert or update of the records phones keep.

`note_changes` runs after each flush, in the same transaction as the write, so a change row
exists exactly when its write does (a rolled-back savepoint takes both away). Its seq is left
empty until the transaction commits: `number_changes` then takes a short lock and numbers the
transaction's rows, so seq follows commit order and a phone reading `seq > cursor` never skips a
row that committed after a later one. (A flag left by a rolled-back transaction costs the next
commit one empty update, nothing more; a row left unnumbered is numbered by the next commit.)

What each record says: its group, and the member it is about (her own rows are hers to read).
"""

from __future__ import annotations

from collections.abc import Callable
from functools import lru_cache
from typing import Any

from sqlalchemy import event, select, text
from sqlalchemy.orm import Session

LOCK_KEY = 8_427_031_517            # pg_advisory_xact_lock: numbering the change feed
PENDING = "sync_changes_pending"    # session.info flag: this transaction wrote change rows

# Every member of the group may read these; everything else is hers (member_id) or needs see_books.
PUBLIC = frozenset({"group", "member", "meeting", "bylaws"})


def _meeting_group(session: Session, meeting_id: str | None) -> str | None:
    from ..models import Meeting

    if not meeting_id:
        return None
    for obj in session.identity_map.values():
        if isinstance(obj, Meeting) and obj.id == meeting_id:
            return obj.group_id
    return session.connection().execute(select(Meeting.group_id).where(Meeting.id == meeting_id)).scalar()


Describe = Callable[[Session, Any], tuple[str | None, str, str | None]]   # (group_id, entity_id, member_id)


@lru_cache(maxsize=1)
def tracked() -> dict[type, tuple[str, Describe]]:
    """Record type -> (entity name, how to find its group, id and member)."""
    from ..approvals.models import Proposal
    from ..bank.models import BankTransaction
    from ..ledger.models import JournalEntry
    from ..loans.models import Loan, LoanRequest
    from ..meetings.models import Attendance, GroupTransaction, Meeting, Turn
    from ..models import Transaction
    from ..registry.models import Bylaws, Group, Member
    from .models import REFUSED, DeviceEvent

    def own(s, r):                  # a row with its own group_id and member_id
        return r.group_id, r.id, getattr(r, "member_id", None)

    def in_meeting(s, r):           # a row that knows only its meeting
        return _meeting_group(s, r.meeting_id), r.id, r.member_id

    return {
        Group: ("group", lambda s, r: (r.id, r.id, None)),
        Member: ("member", lambda s, r: (r.group_id, r.id, r.id)),
        Bylaws: ("bylaws", lambda s, r: (r.group_id, r.id, None)),
        Meeting: ("meeting", lambda s, r: (r.group_id, r.id, None)),
        Attendance: ("attendance", lambda s, r: (_meeting_group(s, r.meeting_id), f"{r.meeting_id}:{r.member_id}",
                                                 r.member_id)),
        Turn: ("turn", in_meeting),
        Transaction: ("transaction", in_meeting),
        GroupTransaction: ("group_transaction", lambda s, r: (r.group_id, r.id, None)),
        BankTransaction: ("bank_transaction", lambda s, r: (r.group_id, r.id, None)),
        LoanRequest: ("loan_request", own),
        Loan: ("loan", own),
        Proposal: ("proposal", lambda s, r: (r.group_id, r.id, r.for_member_id)),
        JournalEntry: ("journal_entry", own),   # her balance moved: her positions are read again
        DeviceEvent: ("device_event", lambda s, r: (r.group_id if r.status == REFUSED else None, r.id, None)),
    }


def note_changes(session: Session, _flush_context: Any) -> None:
    """After a flush: one change row per tracked record inserted or really updated."""
    from .models import Change

    kinds = tracked()
    rows = []
    for op, objects in (("insert", session.new), ("update", session.dirty)):
        for obj in objects:
            found = kinds.get(type(obj))
            if found is None or (op == "update" and not session.is_modified(obj, include_collections=False)):
                continue
            entity, describe = found
            group_id, entity_id, member_id = describe(session, obj)
            if group_id is None:
                continue
            rows.append({"group_id": group_id, "entity": entity, "entity_id": entity_id, "op": op,
                         "member_id": member_id})
    if rows:
        from ..core.ids import new_id
        from ..core.time import now

        at = now()
        session.connection().execute(Change.__table__.insert(),   # type: ignore[attr-defined]
                                     [{"id": new_id(), "seq": None, "at": at, **r} for r in rows])
        session.info[PENDING] = True


def number_changes(session: Session) -> None:
    """Before commit: number this transaction's change rows, in commit order. A savepoint's
    release fires this too; numbering waits for the real commit, so the lock is held briefly."""
    if not session.info.get(PENDING) or session.in_nested_transaction():
        return
    session.flush()                 # the last flush's rows too
    connection = session.connection()
    connection.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": LOCK_KEY})
    connection.execute(text("UPDATE change SET seq = nextval('change_seq') WHERE seq IS NULL"))
    session.info.pop(PENDING, None)


event.listen(Session, "after_flush", note_changes)
event.listen(Session, "before_commit", number_changes)
