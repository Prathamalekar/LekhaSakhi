"""The event envelope a phone signs: its hash and its signature.

    hash      = sha256(canonical_json(every field but hash and signature)), 64 lower-case hex
    signature = ECDSA P-256 with SHA-256 over b"lekhasakhi:event:" + bytes.fromhex(hash),
                base64url, DER (Android's keystore) or r||s (WebCrypto)

canonical_json is core.hashing's: keys sorted, UTF-8, no spaces, and no floats (a recogniser's
confidence travels as an integer in thousandths).
"""

from __future__ import annotations

import base64
import binascii
import re
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from pydantic import BaseModel, Field

from ..core.hashing import canonical_json, sha256_hex
from ..core.ids import ID_LENGTH

PREFIX = b"lekhasakhi:event:"
FIRST_PREV_HASH = "0" * 64
HEX64 = re.compile(r"^[0-9a-f]{64}$")
SIGNED_FIELDS = ("id", "device_id", "seq", "prev_hash", "type", "group_id", "meeting_id", "at", "body")


class Envelope(BaseModel):
    """One event as the phone sends it. Every field is checked; `body` depends on `type`."""
    id: str = Field(min_length=ID_LENGTH, max_length=ID_LENGTH)      # a ULID made on the phone
    device_id: str = Field(min_length=ID_LENGTH, max_length=ID_LENGTH)
    seq: int = Field(strict=True, ge=1)                              # per device, from 1, no gaps
    prev_hash: str = Field(max_length=64)                            # 64 zeros for seq 1
    type: str = Field(max_length=60)
    group_id: str = Field(min_length=ID_LENGTH, max_length=ID_LENGTH)
    meeting_id: str | None = Field(default=None, min_length=ID_LENGTH, max_length=ID_LENGTH)
    at: str = Field(max_length=40)                                   # the phone's clock, ISO 8601 with offset
    body: dict[str, Any] = {}
    hash: str = Field(max_length=64)
    signature: str = Field(max_length=200)

    def signed_part(self) -> dict[str, Any]:
        return {name: getattr(self, name) for name in SIGNED_FIELDS}


def event_hash(envelope: Envelope) -> str | None:
    """The hash the envelope should carry, or None when its body cannot be hashed (a float)."""
    try:
        return sha256_hex(canonical_json(envelope.signed_part()))
    except TypeError:
        return None


def _from_b64url(text: str) -> bytes | None:
    try:
        return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except (binascii.Error, ValueError):
        return None


def signature_ok(key: ec.EllipticCurvePublicKey, envelope: Envelope) -> bool:
    """Did this phone's key sign this envelope's hash?"""
    from ..identity.devices import signature_der

    raw = _from_b64url(envelope.signature)
    if raw is None or not HEX64.match(envelope.hash):
        return False
    try:
        key.verify(signature_der(raw), PREFIX + bytes.fromhex(envelope.hash), ec.ECDSA(hashes.SHA256()))
    except (InvalidSignature, ValueError):
        return False
    return True
