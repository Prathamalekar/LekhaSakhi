"""Sync over HTTP (app.sync): a phone's signed events in, what changed out, a new phone's start."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlmodel import Session

from ..core.audit import audit
from ..core.errors import api_error, fail
from ..core.settings import Settings
from ..identity import Person, current_person
from ..identity.models import Device
from ..sync.schemas import ChangesOut, EventsIn, EventsOut, SnapshotOut
from ..sync.service import (MAX_BYTES, MAX_EVENTS, PAGE, accept_events, changes_since, device_snapshot,
                            relay_events)
from .common import get_session, get_settings, the_group, today

router = APIRouter()


def _signed_in_phone(session: Session, person: Person, device_id: str | None = None) -> Device:
    """The phone this request came from: sync is only for a bound phone, signed in with its key."""
    device = session.get(Device, person.device_id) if person.device_id else None
    if device is None or (device_id is not None and device_id != device.id):
        raise api_error("sync_wrong_device", "sync_wrong_device", 403)
    if device.revoked_at is not None:
        fail("device_revoked", "device_revoked", 401)
    return device


@router.post("/sync/events", response_model=EventsOut, response_model_exclude_none=True)
def post_events(body: EventsIn, request: Request, session: Session = Depends(get_session),
                settings: Settings = Depends(get_settings), person: Person = Depends(current_person)) -> dict:
    """`accept_events`: check, store and apply a phone's events in order. Refusals come back as
    data (code, speak, show), one per event; the batch is 200 unless the request itself is wrong."""
    _signed_in_phone(session, person, body.device_id)
    size = int(request.headers.get("content-length") or 0)
    if len(body.events) > MAX_EVENTS or size > MAX_BYTES:
        fail("sync_batch_too_big", "sync_batch_too_big", 413)
    results = accept_events(session, person, body.device_id, body.events, today=today(settings), settings=settings)
    counts = {status: sum(1 for r in results if r["status"] == status) for status in ("accepted", "duplicate",
                                                                                    "refused")}
    audit(session, "sync_events", person.id, body.device_id, counts)
    session.commit()
    return {"results": results}


@router.post("/groups/{group_id}/sync/relay", response_model=EventsOut, response_model_exclude_none=True)
def relay(group_id: str, body: EventsIn, request: Request, session: Session = Depends(get_session),
          settings: Settings = Depends(get_settings), person: Person = Depends(current_person)) -> dict:
    """`relay_events`: the meeting phone's events, brought by QR to someone who can see the books.
    She only carries them: each is checked against that phone's key and run as its owner. The
    route's rule checked her role in this group; relay_events checks every event is of it."""
    size = int(request.headers.get("content-length") or 0)
    if len(body.events) > MAX_EVENTS or size > MAX_BYTES:
        fail("sync_batch_too_big", "sync_batch_too_big", 413)
    results = relay_events(session, person, group_id, body.device_id, body.events, today=today(settings),
                           settings=settings)
    counts = {status: sum(1 for r in results if r["status"] == status) for status in ("accepted", "duplicate",
                                                                                    "refused")}
    audit(session, "sync_relay", person.id, body.device_id, counts)
    session.commit()
    return {"results": results}


@router.get("/sync/changes", response_model=ChangesOut)
def get_changes(cursor: int = Query(0, ge=0), limit: int = Query(PAGE, ge=1, le=PAGE),
                session: Session = Depends(get_session), person: Person = Depends(current_person)) -> dict:
    """`changes_since`: what changed in her groups after the cursor, as far as she may read."""
    return changes_since(session, person, cursor, limit)


@router.get("/sync/snapshot", response_model=SnapshotOut)
def snapshot(session: Session = Depends(get_session), settings: Settings = Depends(get_settings),
             person: Person = Depends(current_person)) -> dict:
    """`device_snapshot`: a new phone's starting state. Only for a bound phone."""
    device = _signed_in_phone(session, person)
    out = device_snapshot(session, device.group_id or the_group(session).id, today=today(settings))
    session.commit()                # proposals past their time were marked expired while reading
    return out
