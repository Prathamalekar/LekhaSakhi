"""`accept_events`, `changes_since` and `device_snapshot`: the sync module's functions.

What `accept_events` checks for each event, in order. The first refusal stops the batch: every
later event from the phone in it is refused too (`sync_after_refused`) and can be sent again.

1. The phone is the one signed in, bound, not retired, and of the event's group.
2. The signature verifies with the phone's public key.
3. The hash recomputes from the canonical JSON.
4. The id was not seen before; if it was, with the same hash, the answer is `duplicate` with the
   stored answer (checked before 5, since a resent event's seq is no longer the next one).
5. seq is the next one for the phone, and prev_hash is the last stored event's hash.
6. The meeting it writes in agrees with the envelope, and is this phone's (the meeting lock).
7. The twin route's role check and the service function's own rules.

An event failing 1 to 5 is not stored: nothing about it can be trusted. One failing 6 or 7 is
stored as refused, keeps its place in the phone's chain, and needs attention. Each event runs in
its own savepoint: a refusal undoes only that event.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from pydantic import ValidationError
from sqlalchemy import func, text
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from ..core.errors import ApiError
from ..core.hashing import sha256_hex
from ..core.phrases import phrases_file, say
from ..core.settings import Settings
from ..identity import Person
from ..identity.devices import GROUP_PHONE, load_device_key
from ..identity.models import Device, PersonRecord, Role
from .envelope import FIRST_PREV_HASH, Envelope, event_hash, signature_ok
from .events import KINDS, Context, apply_event, place
from .feed import PUBLIC
from .models import ACCEPTED, REFUSED, Change, DeviceEvent

MAX_EVENTS = 50
MAX_BYTES = 256 * 1024
DUPLICATE = "duplicate"
PAGE = 500


@dataclass
class Refusal(Exception):
    code: str
    phrase: str


def refused(event_id: str, code: str, phrase: str | None = None, speak: str | None = None,
            show: str | None = None) -> dict[str, Any]:
    if phrase is not None:
        line = say(phrase)
        speak, show = line.speak, line.show
    return {"id": event_id, "status": REFUSED, "code": code, "speak": speak, "show": show}


def _device_time(text_value: str) -> datetime | None:
    try:
        at = datetime.fromisoformat(text_value)
    except ValueError:
        return None
    return at if at.tzinfo is not None else None


def _in_group(device: Device, person: Person, group_id: str) -> bool:
    if device.kind == GROUP_PHONE and device.group_id != group_id:
        return False
    return person.all_groups or group_id in person.group_ids


def _last(session: Session, device_id: str) -> DeviceEvent | None:
    return session.exec(select(DeviceEvent).where(DeviceEvent.device_id == device_id)
                        .order_by(DeviceEvent.seq.desc())).first()  # type: ignore[attr-defined]


def _check(session: Session, person: Person, device: Device | None, env: Envelope) -> DeviceEvent | None:
    """Steps 1 to 5. Returns the stored event when this one was seen before; raises Refusal."""
    if device is None or env.device_id != device.id:
        raise Refusal("sync_wrong_device", "sync_wrong_device")
    if device.revoked_at is not None:
        raise Refusal("device_revoked", "device_revoked")
    if not _in_group(device, person, env.group_id):
        raise Refusal("sync_not_in_group", "sync_not_in_group")
    if not signature_ok(load_device_key(device.public_key), env):
        raise Refusal("sync_bad_signature", "sync_bad_signature")
    if event_hash(env) != env.hash:
        raise Refusal("sync_bad_hash", "sync_bad_hash")
    if _device_time(env.at) is None:
        raise Refusal("sync_bad_body", "sync_bad_body")
    seen = session.get(DeviceEvent, env.id)
    if seen is not None:
        if seen.device_id == env.device_id and seen.hash == env.hash:
            return seen
        raise Refusal("sync_event_id_reused", "sync_event_id_reused")
    last = _last(session, device.id)
    if env.seq != (last.seq + 1 if last else 1):
        raise Refusal("sync_seq_gap", "sync_seq_gap")
    if env.prev_hash != (last.hash if last else FIRST_PREV_HASH):
        raise Refusal("sync_prev_hash", "sync_prev_hash")
    return None


def _store(session: Session, person: Person, env: Envelope, answer: dict[str, Any]) -> None:
    kept = {k: v for k, v in answer.items() if k != "result"}
    if "result" in answer:              # what was said back stays with the phone, not in the table
        kept["result"] = {k: v for k, v in answer["result"].items() if k != "lines"}
    session.add(DeviceEvent(id=env.id, device_id=env.device_id, person_id=person.id, group_id=env.group_id,
                            meeting_id=env.meeting_id, seq=env.seq, prev_hash=env.prev_hash, type=env.type,
                            at=_device_time(env.at), hash=env.hash,
                            envelope=json.dumps(env.model_dump(), sort_keys=True, ensure_ascii=False),
                            status=answer["status"], code=answer.get("code"),
                            result=json.dumps(kept, sort_keys=True, ensure_ascii=False)))
    session.flush()


def _run(session: Session, person: Person, env: Envelope, today: date, settings: Settings) -> dict[str, Any]:
    """Steps 6 and 7, in a savepoint, and the stored answer."""
    kind = KINDS.get(env.type)
    if kind is None:
        answer = refused(env.id, "sync_unknown_type", "sync_unknown_type")
        _store(session, person, env, answer)
        return answer
    try:
        body = kind.body.model_validate(env.body)
    except ValidationError:
        answer = refused(env.id, "sync_bad_body", "sync_bad_body")
        _store(session, person, env, answer)
        return answer
    savepoint = session.begin_nested()
    try:
        ctx = Context(session, person, env, today, settings)
        place(ctx, kind, body)
        answer = {"id": env.id, "status": ACCEPTED, "result": apply_event(ctx, kind, body)}
        _store(session, person, env, answer)
        savepoint.commit()
        return answer
    except ApiError as exc:
        savepoint.rollback()
        answer = refused(env.id, exc.code, speak=exc.speak, show=exc.show or exc.message)
    except IntegrityError:                  # an id the phone made is another group's row
        savepoint.rollback()
        answer = refused(env.id, "id_taken", "sync_id_taken")
    _store(session, person, env, answer)
    return answer


def accept_events(session: Session, person: Person, device_id: str, events: list[Envelope], *,
                  today: date, settings: Settings) -> list[dict[str, Any]]:
    """`accept_events`: check, store and apply a batch from one phone, in order. One answer per
    event: accepted (with what the service returned), duplicate (the first answer) or refused."""
    session.execute(text("SELECT pg_advisory_xact_lock(hashtext(:device))"), {"device": device_id})
    device = session.get(Device, device_id)
    answers: list[dict[str, Any]] = []
    stopped = False
    for env in events:
        if stopped:
            answers.append(refused(env.id, "sync_after_refused", "sync_after_refused"))
            continue
        try:
            seen = _check(session, person, device, env)
        except Refusal as r:
            answers.append(refused(env.id, r.code, r.phrase))
            stopped = True
            continue
        if seen is not None:
            first = json.loads(seen.result)
            answers.append({**first, "status": DUPLICATE, "first_status": seen.status})
            continue
        answer = _run(session, person, env, today, settings)
        answers.append(answer)
        stopped = answer["status"] == REFUSED
    return answers


def phone_owner(session: Session, device: Device, group_id: str) -> Person:
    """The person whose phone made the events, as the server would see her signed in on it, for
    one group: her roles there (or the group phone's own group)."""
    record = session.get(PersonRecord, device.person_id)
    in_group = device.group_id == group_id or session.exec(
        select(Role.id).where(Role.person_id == device.person_id, Role.group_id == group_id,
                              Role.ended_at.is_(None))).first() is not None  # type: ignore[union-attr]
    return Person(id=device.person_id, name=record.name if record else "",
                  group_ids=(group_id,) if in_group else (), device_id=device.id, device_kind=device.kind)


def relay_events(session: Session, courier: Person, group_id: str, device_id: str, events: list[Envelope], *,
                 today: date, settings: Settings) -> list[dict[str, Any]]:
    """`relay_events`: a person of the group hands over another phone's events, carried to her by QR
    where there was no network. She only carries them: each is checked against the phone's own key
    and chain and run as the phone's owner, exactly as if the phone had sent it. Every event must
    be of this group; else none is taken."""
    device = session.get(Device, device_id)
    if device is None:
        return [refused(env.id, "sync_wrong_device", "sync_relay_unknown_phone") for env in events]
    if device.id == courier.device_id:
        return [refused(env.id, "sync_wrong_device", "sync_relay_own_phone") for env in events]
    if any(env.group_id != group_id for env in events):
        return [refused(env.id, "sync_not_in_group", "sync_not_in_group") for env in events]
    return accept_events(session, phone_owner(session, device, group_id), device_id, events,
                         today=today, settings=settings)


# ---- What changed ------------------------------------------------------------------------------

def changes_since(session: Session, person: Person, cursor: int, limit: int = PAGE) -> dict[str, Any]:
    """`changes_since`: what changed in her groups after the cursor, oldest first. Office bearers,
    the bookkeeper and the CRP see everything; a member sees the group's directory, meetings and
    bylaws, and what is about her own self."""
    from ..identity.roles import can, own_members

    rows = session.exec(select(Change).where(Change.seq > cursor)   # type: ignore[operator]
                        .order_by(Change.seq).limit(limit + 1)).all()  # type: ignore[arg-type]
    more = len(rows) > limit
    rows = rows[:limit]
    books: dict[str, bool] = {}
    mine: dict[str, set[str]] = {}
    out = []
    for row in rows:
        if row.group_id not in books:
            books[row.group_id] = can(session, person, "see_books", row.group_id)
            mine[row.group_id] = set() if books[row.group_id] else own_members(session, person.id, row.group_id)
        if books[row.group_id] or row.entity in PUBLIC \
                or (row.member_id is not None and row.member_id in mine[row.group_id]):
            out.append({"seq": row.seq, "group_id": row.group_id, "entity": row.entity, "entity_id": row.entity_id,
                        "op": row.op, "member_id": row.member_id, "at": row.at})
    return {"cursor": rows[-1].seq if rows else cursor, "more": more, "changes": out}


def current_cursor(session: Session) -> int:
    return session.exec(select(func.coalesce(func.max(Change.seq), 0))).one()


# ---- A new phone's starting state --------------------------------------------------------------

def phrases_version() -> str:
    return sha256_hex(phrases_file().read_bytes())[:16]


def _next_meeting_day(session: Session, group_id: str, today: date) -> date:
    from ..meetings.schedule import plan_meetings

    planned = plan_meetings(session, group_id, today, today + timedelta(days=62), today=today)
    return next((p.day for p in planned if p.status in ("due", "upcoming")), today)


def device_snapshot(session: Session, group_id: str, *, today: date) -> dict[str, Any]:
    """`device_snapshot`: the directory, the bylaws in force, the open meeting if any, each
    member's dues for it (or for the next planned meeting), open proposals, the phrases version
    and the cursor to read changes from."""
    from dataclasses import asdict

    from ..approvals.proposals import open_proposals
    from ..core.ids import new_id
    from ..meetings.agenda import dues_of_members
    from ..meetings.lifecycle import current_meeting
    from ..models import Group, Meeting, Member
    from ..ledger.positions import Position, positions
    from ..registry.bylaws import bylaws_on

    cursor = current_cursor(session)          # first: a change made while this is read is read again
    group = session.get(Group, group_id)
    members = session.exec(select(Member).where(Member.group_id == group_id).order_by(Member.id)).all()
    bylaws = bylaws_on(session, group_id, today)
    meeting = current_meeting(session, group_id)
    dues_for = meeting
    if dues_for is None:                      # the next planned meeting, never saved
        number = session.exec(select(func.max(Meeting.number)).where(Meeting.group_id == group_id)).one()
        dues_for = Meeting(id=new_id(), group_id=group_id, number=(number or 0) + 1,
                           date=_next_meeting_day(session, group_id, today), status="planned")
    active = [m for m in members if m.status == "active"]
    dues = dues_of_members(session, dues_for, active)
    held = positions(session, group_id)
    return {
        "group": {"id": group.id, "name": group.name, "kind": group.kind},
        "members": [{"id": m.id, "name_roman": m.name_roman, "name_devanagari": m.name_devanagari,
                     "status": m.status} for m in members],
        "bylaws": {"version": bylaws.version, "effective_from": bylaws.effective_from, "rules": asdict(bylaws.rules)},
        "meeting": None if meeting is None else {
            "id": meeting.id, "number": meeting.number, "date": meeting.date, "status": meeting.status,
            "device_id": meeting.device_id},
        "dues_date": dues_for.date,
        "dues": [{**asdict(d), "total": d.total} for d in dues.values()],
        "positions": [{"member_id": m.id, "savings_total": p.savings_total, "loan": p.loan}
                      for m in active for p in [held.get(m.id) or Position()]],
        "proposals": [{"id": p.id, "kind": p.kind, "status": p.status, "meeting_id": p.meeting_id,
                       "for_member_id": p.for_member_id} for p in open_proposals(session, group_id)],
        "phrases_version": phrases_version(),
        "cursor": cursor,
    }
