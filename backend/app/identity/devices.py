"""Phones: binding one to a person, proving a request comes from it, and retiring a lost one.

A phone makes an ECDSA P-256 key pair in its keystore and sends us only the public key
(base64url SubjectPublicKeyInfo, DER). To sign in it signs a fresh server challenge with that
key (`device_proof`), so a stolen refresh token is useless without the phone itself.

A group phone is shared by the meeting: one active per group, and it never holds anyone's
approval passkey (identity.passkeys refuses registration from it). Retiring a phone needs two
office bearers and the CRP (approvals kind "revoke_device").
"""

from __future__ import annotations

import base64
import binascii
import secrets
from datetime import timedelta
from typing import Protocol

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from cryptography.hazmat.primitives.serialization import load_der_public_key
from sqlmodel import Session, select

from ..core.errors import api_error, fail
from ..core.hashing import sha256_hex
from ..core.time import now
from .models import Challenge, Device, PersonRecord

PERSONAL, GROUP_PHONE = "personal", "group_phone"
KINDS = (PERSONAL, GROUP_PHONE)
DEVICE_PURPOSE = "device"
PROOF_PREFIX = b"lekhasakhi:device:"
CHALLENGE_SECONDS = 120


class IntegrityChecker(Protocol):
    """Play Integrity (or a test fake): is this token from a genuine, unmodified app?"""

    def check(self, token: str, public_key: str) -> bool: ...


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _from_b64url(text: str) -> bytes:
    try:
        return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except (binascii.Error, ValueError, TypeError):
        fail("device_key_bad", "device_key_bad", 422)


def load_device_key(public_key: str) -> ec.EllipticCurvePublicKey:
    """The phone's P-256 public key, or a spoken refusal."""
    try:
        key = load_der_public_key(_from_b64url(public_key))
    except (ValueError, TypeError):
        fail("device_key_bad", "device_key_bad", 422)
    if not isinstance(key, ec.EllipticCurvePublicKey) or not isinstance(key.curve, ec.SECP256R1):
        fail("device_key_bad", "device_key_bad", 422)
    return key


def get_device(session: Session, device_id: str) -> Device:
    device = session.get(Device, device_id)
    if device is None:
        raise api_error("unknown_device", "device_unknown", 404)
    return device


def live_devices(session: Session, person_id: str) -> list[Device]:
    return list(session.exec(select(Device).where(Device.person_id == person_id,
                                                  Device.revoked_at.is_(None))).all())  # type: ignore[union-attr]


def bind_device(session: Session, person_id: str, public_key: str, app_version: str, *, bound_by: str,
                kind: str = PERSONAL, group_id: str | None = None, label: str = "",
                integrity_token: str | None = None, checker: IntegrityChecker | None = None) -> Device:
    """Register a phone for a person. One active group phone per SHG; Play Integrity when configured."""
    if kind not in KINDS:
        fail("device_kind_unknown", "device_kind_unknown", 422)
    if session.get(PersonRecord, person_id) is None:
        fail("unknown_person", "person_unknown", 404)
    if not app_version.strip():
        fail("device_app_version", "device_app_version", 422)
    load_device_key(public_key)
    if session.exec(select(Device).where(Device.public_key == public_key,
                                         Device.revoked_at.is_(None))).first() is not None:  # type: ignore[union-attr]
        fail("device_known", "device_known", 409)
    if kind == GROUP_PHONE:
        if group_id is None:
            fail("device_needs_group", "device_needs_group", 422)
        if session.exec(select(Device).where(Device.group_id == group_id, Device.kind == GROUP_PHONE,
                                             Device.revoked_at.is_(None))).first() is not None:  # type: ignore[union-attr]
            fail("group_phone_exists", "device_group_phone_exists", 409)
    else:
        group_id = None
    integrity = "not_checked"
    if checker is not None:
        if not integrity_token or not checker.check(integrity_token, public_key):
            fail("device_integrity_failed", "device_integrity_failed", 403)
        integrity = "passed"
    device = Device(person_id=person_id, kind=kind, group_id=group_id, public_key=public_key,
                    app_version=app_version.strip()[:40], label=" ".join(label.split())[:80],
                    integrity=integrity, bound_by=bound_by)
    session.add(device)
    session.flush()
    return device


def _device_tag(device_id: str) -> str:
    return sha256_hex(f"device:{device_id}".encode())


def begin_device_proof(session: Session, device_id: str) -> str:
    """A single-use challenge for this phone to sign with its key (base64url)."""
    device = get_device(session, device_id)
    if device.revoked_at is not None:
        fail("device_revoked", "device_revoked", 401)
    raw = secrets.token_bytes(32)
    session.add(Challenge(person_id=device.person_id, purpose=DEVICE_PURPOSE, payload_hash=_device_tag(device.id),
                          challenge=_b64url(raw), expires_at=now() + timedelta(seconds=CHALLENGE_SECONDS)))
    session.flush()
    return _b64url(raw)


def signature_der(raw: bytes) -> bytes:
    """WebCrypto signs as r||s (64 bytes); Android's keystore as DER. Accept both."""
    if len(raw) == 64:
        return encode_dss_signature(int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big"))
    return raw


def device_proof(session: Session, device: Device, challenge: str, signature: str) -> None:
    """Check that this phone signed this unused challenge. Refuses reuse, expiry and other phones."""
    row = session.exec(select(Challenge).where(Challenge.challenge == challenge)).first()
    if row is None or row.purpose != DEVICE_PURPOSE:
        raise api_error("device_proof_failed", "device_proof_failed", 401)
    if row.used_at is not None:
        fail("device_proof_reused", "device_proof_failed", 401)
    row.used_at = now()          # single use, even when a check below fails
    session.add(row)
    session.flush()
    if row.payload_hash != _device_tag(device.id):
        fail("device_proof_failed", "device_proof_failed", 401)
    if row.expires_at < now():
        fail("device_proof_expired", "device_proof_expired", 401)
    if device.revoked_at is not None:
        fail("device_revoked", "device_revoked", 401)
    try:
        load_device_key(device.public_key).verify(
            signature_der(_from_b64url(signature)), PROOF_PREFIX + _from_b64url(challenge), ec.ECDSA(hashes.SHA256()))
    except (InvalidSignature, ValueError):
        fail("device_proof_failed", "device_proof_failed", 401)


def request_device_revocation(session: Session, group_id: str, device_id: str, reason: str, *,
                              requested_by: str):
    """Ask two office bearers and the CRP to retire a lost phone."""
    from ..approvals.proposals import create_proposal

    device = get_device(session, device_id)
    if device.revoked_at is not None:
        fail("device_revoked", "device_revoked", 409)
    clean = " ".join(reason.split())
    if not clean:
        fail("reason_required", "device_reason_required", 422)
    return create_proposal(session, group_id, "revoke_device",
                           {"device_id": device.id, "person_id": device.person_id, "reason": clean[:300]},
                           requested_by=requested_by)


def revoke_device(session: Session, device: Device, *, revoked_by: str) -> Device:
    """Retire a phone and end every sign-in on it."""
    from .sessions import revoke_sessions

    if device.revoked_at is None:
        device.revoked_at, device.revoked_by = now(), revoked_by
        session.add(device)
        session.flush()
    revoke_sessions(session, device_id=device.id)
    return device

