"""Field encryption for sensitive values (today a voiceprint; later bank account numbers).

AES-256-GCM with a 96-bit random nonce. The key is FIELD_ENCRYPTION_KEY from the vault or the
environment (32 bytes, base64url). Each value is bound to its context (for example
"voiceprint:<member id>") as associated data, so a sealed value copied to another row will not
open. Without a key, `seal_field` and `open_field` refuse with "key not set".
"""

from __future__ import annotations

import base64
import secrets

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .errors import fail
from .settings import Settings

VERSION = "v1"
NONCE_BYTES = 12


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _key(settings: Settings) -> bytes:
    try:
        key = _unb64(settings.field_encryption_key) if settings.field_encryption_key else b""
    except ValueError:
        key = b""
    if len(key) != 32:
        fail("key_not_set", "field_key_not_set", 503)
    return key


def seal_field(settings: Settings, plain: bytes, context: str) -> str:
    nonce = secrets.token_bytes(NONCE_BYTES)
    sealed = AESGCM(_key(settings)).encrypt(nonce, plain, context.encode("utf-8"))
    return f"{VERSION}.{_b64(nonce + sealed)}"


def open_field(settings: Settings, text: str, context: str) -> bytes:
    version, _, body = text.partition(".")
    raw = _unb64(body) if version == VERSION else b""
    try:
        return AESGCM(_key(settings)).decrypt(raw[:NONCE_BYTES], raw[NONCE_BYTES:], context.encode("utf-8"))
    except (InvalidTag, ValueError):
        fail("field_unreadable", "field_unreadable", 500)
