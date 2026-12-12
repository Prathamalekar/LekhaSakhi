"""Sign-in tokens for a bound phone.

`issue_session` and `refresh_session` both need a fresh proof from the phone's key
(identity.devices.device_proof), so a refresh token copied off the phone is useless alone.
Tokens are random and opaque; only their SHA-256 is stored. An access token lasts 15 minutes,
a refresh token 30 days. A refresh replaces the session with a new one in the same family;
using a replaced refresh token again ends the whole family (someone copied it).
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlmodel import Session, select

from ..core.errors import api_error, fail
from ..core.hashing import sha256_hex
from ..core.ids import new_id
from ..core.time import now
from .devices import device_proof, get_device
from .models import Device, DeviceSession

ACCESS_LIFE = timedelta(minutes=15)
REFRESH_LIFE = timedelta(days=30)


@dataclass(frozen=True)
class Tokens:
    access_token: str
    access_expires_at: datetime
    refresh_token: str
    refresh_expires_at: datetime
    person_id: str
    device_id: str


def _hash(token: str) -> str:
    return sha256_hex(token.encode("utf-8"))


def _new(session: Session, device: Device, family_id: str) -> Tokens:
    access, refresh = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    at = now()
    row = DeviceSession(person_id=device.person_id, device_id=device.id, family_id=family_id,
                        access_hash=_hash(access), access_expires_at=at + ACCESS_LIFE,
                        refresh_hash=_hash(refresh), refresh_expires_at=at + REFRESH_LIFE)
    session.add(row)
    session.flush()
    return Tokens(access, row.access_expires_at, refresh, row.refresh_expires_at, device.person_id, device.id)


def issue_session(session: Session, device_id: str, challenge: str, signature: str) -> Tokens:
    """Sign in on a bound phone: it proves it holds its key, and gets a new token family."""
    device = get_device(session, device_id)
    device_proof(session, device, challenge, signature)
    return _new(session, device, new_id())


def refresh_session(session: Session, refresh_token: str, challenge: str, signature: str) -> Tokens:
    """New tokens for the same phone. A reused refresh token ends every session in its family."""
    row = session.exec(select(DeviceSession).where(DeviceSession.refresh_hash == _hash(refresh_token))).first()
    if row is None or row.revoked_at is not None:
        raise api_error("sign_in_expired", "sign_in_expired", 401)
    if row.replaced_at is not None:
        revoke_sessions(session, family_id=row.family_id)
        fail("session_reused", "session_reused", 401)
    if row.refresh_expires_at < now():
        fail("sign_in_expired", "sign_in_expired", 401)
    device = get_device(session, row.device_id)
    device_proof(session, device, challenge, signature)
    row.replaced_at = now()
    session.add(row)
    session.flush()
    return _new(session, device, row.family_id)


def session_for_access(session: Session, access_token: str) -> tuple[DeviceSession, Device]:
    """The live session and phone behind an access token, or 401."""
    row = session.exec(select(DeviceSession).where(DeviceSession.access_hash == _hash(access_token))).first()
    if row is None or row.revoked_at is not None or row.replaced_at is not None:
        raise api_error("sign_in_needed", "sign_in_needed", 401)
    if row.access_expires_at < now():
        fail("sign_in_expired", "sign_in_expired", 401)
    device = session.get(Device, row.device_id)
    if device is None or device.revoked_at is not None:
        fail("device_revoked", "device_revoked", 401)
    return row, device


def end_session(session: Session, access_token: str) -> None:
    """Sign out: this session's family ends."""
    row, _ = session_for_access(session, access_token)
    revoke_sessions(session, family_id=row.family_id)


def revoke_sessions(session: Session, *, device_id: str | None = None, person_id: str | None = None,
                    family_id: str | None = None) -> int:
    """End live sessions of a phone, a person or a family. Returns how many ended."""
    query = select(DeviceSession).where(DeviceSession.revoked_at.is_(None))  # type: ignore[union-attr]
    if device_id is not None:
        query = query.where(DeviceSession.device_id == device_id)
    if person_id is not None:
        query = query.where(DeviceSession.person_id == person_id)
    if family_id is not None:
        query = query.where(DeviceSession.family_id == family_id)
    if device_id is None and person_id is None and family_id is None:
        raise ValueError("say whose sessions to end")
    rows = session.exec(query).all()
    at = now()
    for row in rows:
        row.revoked_at = at
        session.add(row)
    session.flush()
    return len(rows)
