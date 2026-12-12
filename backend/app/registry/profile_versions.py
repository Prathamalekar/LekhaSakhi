"""`resolve_conflict` for profiles: every change to her profile is a new version with its history, and
two edits to the same field ask a person to choose.

- Each saved change bumps `member.version` and writes a `member_change` row: which fields went from
  what to what, and who changed them. An encrypted ID is noted as changed, never copied.
- An edit names the version it started from (`base_version`). If another edit has changed one of its
  fields since, and to a different value, that field is not overwritten: it is held in a
  `profile_conflict` for the bookkeeper or CRP to choose (keep the current value, or take the new one).
  The edit's other fields are saved as usual: the latest version wins where nothing clashes.
- Money never comes here: a phone's money event that clashes is refused by sync and flagged for a
  person (trust.scan_sync_health), never merged.
"""

from __future__ import annotations

import json
from datetime import date
from typing import Any

from sqlmodel import Session, select

from ..core.audit import audit
from ..core.errors import api_error, fail
from ..core.time import now
from .models import Member, MemberChange, ProfileConflict

SEALED = "kyc_id_number"                  # kept encrypted on the member; history says only that it changed
NAMES = ("name_roman", "name_devanagari")
OPEN, KEPT_CURRENT, TOOK_PROPOSED = "open", "kept_current", "took_proposed"


def _plain(value: Any) -> Any:
    if isinstance(value, date):
        return value.isoformat()
    return value


def _norm(field: str, value: Any) -> Any:
    """A value as the member row keeps it, to tell a real clash from the same value twice."""
    if field == "phones":
        items = json.loads(value) if isinstance(value, str) else (value or [])
        return sorted({str(p) for p in items})
    if isinstance(value, str):
        return " ".join(value.split())
    return _plain(value)


def snapshot(member: Member, fields: list[str]) -> dict[str, Any]:
    out = {}
    for f in fields:
        if f == SEALED:
            out[f] = member.kyc_id_last4
        else:
            out[f] = _norm(f, getattr(member, f))
    return out


def touched_since(session: Session, member: Member, base_version: int) -> set[str]:
    rows = session.exec(select(MemberChange).where(MemberChange.member_id == member.id,
                                                   MemberChange.version > base_version)).all()
    return {f for r in rows for f in json.loads(r.fields)}


def held_fields(session: Session, member: Member, proposed: dict[str, Any], base_version: int | None) -> dict[str, Any]:
    """The proposed fields another edit changed since `base_version`, to a different value."""
    if base_version is None or base_version >= member.version:
        return {}
    if base_version < 1:
        fail("bad_version", "profile_bad_version", 422)
    touched = touched_since(session, member, base_version)
    now_values = snapshot(member, [f for f in proposed if f in touched and f != SEALED])
    return {f: v for f, v in proposed.items()
            if f in touched and (f == SEALED or _norm(f, v) != now_values.get(f))}


def record_change(session: Session, member: Member, before: dict[str, Any], *, by: str) -> int | None:
    """After a save: the fields that changed become the next version. Returns it, or None if nothing did."""
    after = snapshot(member, list(before))
    diff = {f: ({"from": "sealed", "to": "sealed"} if f == SEALED else {"from": before[f], "to": after[f]})
            for f in before if before[f] != after[f]}
    if not diff:
        return None
    member.version += 1
    session.add(member)
    session.add(MemberChange(group_id=member.group_id, member_id=member.id, version=member.version,
                             fields=json.dumps(diff, ensure_ascii=False, default=str), changed_by=by))
    session.flush()
    return member.version


def hold(session: Session, member: Member, held: dict[str, Any], base_version: int, *, by: str) -> ProfileConflict:
    current = snapshot(member, list(held))
    fields = {f: {"current": current[f], "proposed": "sealed" if f == SEALED else _norm(f, v)} for f, v in held.items()}
    row = ProfileConflict(group_id=member.group_id, member_id=member.id, base_version=base_version,
                          fields=json.dumps(fields, ensure_ascii=False, default=str), proposed_by=by)
    session.add(row)
    session.flush()
    audit(session, "profile_conflict_held", by, row.id, {"member_id": member.id, "fields": sorted(fields)})
    return row


def conflicts_of(session: Session, group_id: str, status: str | None = OPEN) -> list[ProfileConflict]:
    query = select(ProfileConflict).where(ProfileConflict.group_id == group_id)
    if status:
        query = query.where(ProfileConflict.status == status)
    return list(session.exec(query.order_by(ProfileConflict.created_at)).all())


def resolve(session: Session, conflict: ProfileConflict, keep: str, *, by: str, apply) -> ProfileConflict:
    """A person chose: keep the current values, or take the proposed ones (`apply(member, changes,
    names)` saves them as a new version)."""
    if conflict.status != OPEN:
        fail("conflict_settled", "profile_conflict_settled", 409)
    if keep not in ("current", "proposed"):
        fail("bad_choice", "profile_conflict_choice", 422)
    member = session.get(Member, conflict.member_id)
    if member is None:
        raise api_error("unknown_member", "ledger_unknown_member", 404)
    if keep == "proposed":
        fields = json.loads(conflict.fields)
        if any(v["proposed"] == "sealed" for v in fields.values()):
            fail("sealed_field", "profile_conflict_sealed", 422)       # an encrypted ID is entered again, not copied
        apply(member, {f: v["proposed"] for f, v in fields.items()})
    conflict.status = TOOK_PROPOSED if keep == "proposed" else KEPT_CURRENT
    conflict.resolved_by, conflict.resolved_at = by, now()
    session.add(conflict)
    session.flush()
    audit(session, f"profile_conflict_{conflict.status}", by, conflict.id, {"member_id": member.id})
    return conflict
