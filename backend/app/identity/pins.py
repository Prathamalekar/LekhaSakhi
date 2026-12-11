"""Her PIN for the voice line: 4 to 6 digits, kept only as an Argon2id hash.

Five wrong tries lock it; setting a new PIN (by someone allowed to manage people) unlocks it.
Obvious PINs (all one digit, or a run like 1234 or 9876) are refused.
"""

from __future__ import annotations

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from sqlmodel import Session

from ..core.errors import api_error, fail
from ..core.time import now
from .models import MemberPin

MAX_TRIES = 5
_hasher = PasswordHasher()        # Argon2id with the library's recommended costs


def _check_shape(pin: str) -> str:
    if not (pin.isascii() and pin.isdigit() and 4 <= len(pin) <= 6):
        fail("pin_shape", "pin_shape", 422)
    steps = {int(b) - int(a) for a, b in zip(pin, pin[1:])}
    if steps in ({0}, {1}, {-1}):
        fail("pin_too_easy", "pin_too_easy", 422)
    return pin


def set_pin(session: Session, member, pin: str, *, set_by: str) -> MemberPin:
    """Set (or reset) her PIN. Clears any lock."""
    row = session.get(MemberPin, member.id)
    pin_hash = _hasher.hash(_check_shape(pin))
    if row is None:
        row = MemberPin(member_id=member.id, group_id=member.group_id, pin_hash=pin_hash, set_by=set_by)
    else:
        row.pin_hash, row.failed_tries, row.locked_at, row.set_by, row.set_at = pin_hash, 0, None, set_by, now()
    session.add(row)
    session.flush()
    return row


def check_pin(session: Session, member, pin: str) -> bool:
    """Is this her PIN? A wrong answer counts; the fifth locks it. The caller must commit either way."""
    row = session.get(MemberPin, member.id)
    if row is None:
        raise api_error("pin_not_set", "pin_not_set", 404)
    if row.locked_at is not None:
        fail("pin_locked", "pin_locked", 423)
    try:
        _hasher.verify(row.pin_hash, pin)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        row.failed_tries += 1
        if row.failed_tries >= MAX_TRIES:
            row.locked_at = now()
        session.add(row)
        session.flush()
        return False
    if _hasher.check_needs_rehash(row.pin_hash):
        row.pin_hash = _hasher.hash(pin)
    row.failed_tries = 0
    session.add(row)
    session.flush()
    return True


def tries_left(session: Session, member_id: str) -> int:
    row = session.get(MemberPin, member_id)
    return 0 if row is None or row.locked_at is not None else MAX_TRIES - row.failed_tries
