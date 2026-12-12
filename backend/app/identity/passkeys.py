"""Passkeys: her fingerprint (or face, or screen lock) unlocks a key that never leaves her phone.

Registration stores only the public key. A signature is a WebAuthn assertion over a challenge
that *contains the hash of what she heard*: 16 random bytes, then the 32-byte SHA-256 of the
proposal's canonical JSON. So a signature cannot be moved to another proposal, every challenge
is single-use and short-lived, and user verification (the fingerprint itself) is required.

The raw assertion is kept with the signature, so anyone can check it again later against the
stored public key (`recheck_signature`, used by "Hisaab jaanchiye").

Offline there is no server to make the challenge, so the phones make it (`offline_challenge`):
SHA-256 of "lekhasakhi:offline-sign:" + the request event's hash + ":" + a 16-byte nonce from the
group phone + ":" + the time it was asked. The server recomputes it at sync
(`verify_offline_signature`), and "Hisaab jaanchiye" can too (`recheck_offline_signature`).
"""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from cryptography.exceptions import InvalidSignature
from sqlmodel import Session, select
from webauthn import (generate_authentication_options, generate_registration_options, options_to_json,
                      verify_authentication_response, verify_registration_response)
from webauthn.helpers import parse_client_data_json
from webauthn.helpers.decode_credential_public_key import decode_credential_public_key
from webauthn.helpers.decoded_public_key_to_cryptography import decoded_public_key_to_cryptography
from webauthn.helpers.exceptions import InvalidAuthenticationResponse, InvalidRegistrationResponse, WebAuthnException
from webauthn.helpers.parse_authenticator_data import parse_authenticator_data
from webauthn.helpers.structs import (AuthenticatorSelectionCriteria, AuthenticatorTransport,
                                      PublicKeyCredentialDescriptor, ResidentKeyRequirement,
                                      UserVerificationRequirement)
from webauthn.helpers.verify_signature import verify_signature as _verify_raw

from ..core.errors import api_error, fail
from ..core.settings import Settings
from ..core.time import now
from .models import Challenge, Passkey, PersonRecord


REGISTER, SIGN = "register", "sign"
CHALLENGE_SECONDS = 300
NONCE_BYTES = 16


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def from_b64url(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _options(options) -> dict[str, Any]:
    return json.loads(options_to_json(options))


def _transports(raw: str) -> list[AuthenticatorTransport]:
    known = {t.value for t in AuthenticatorTransport}
    return [AuthenticatorTransport(t) for t in json.loads(raw or "[]") if t in known]


def live_passkeys(session: Session, person_id: str) -> list[Passkey]:
    return list(session.exec(select(Passkey).where(Passkey.person_id == person_id,
                                                   Passkey.revoked_at.is_(None))).all())  # type: ignore[union-attr]


def _new_challenge(session: Session, person_id: str, purpose: str, payload_hash: str | None) -> bytes:
    if payload_hash is None:
        raw = secrets.token_bytes(32)
    else:
        raw = secrets.token_bytes(NONCE_BYTES) + bytes.fromhex(payload_hash)
    session.add(Challenge(person_id=person_id, purpose=purpose, payload_hash=payload_hash, challenge=b64url(raw),
                          expires_at=now() + timedelta(seconds=CHALLENGE_SECONDS)))
    session.flush()
    return raw


def _person(session: Session, person_id: str) -> PersonRecord:
    person = session.get(PersonRecord, person_id)
    if person is None:
        raise api_error("unknown_person", "person_unknown", 404)
    return person


def begin_passkey_registration(session: Session, person_id: str, settings: Settings) -> dict[str, Any]:
    """WebAuthn creation options for her phone. User verification is required."""
    person = _person(session, person_id)
    challenge = _new_challenge(session, person.id, REGISTER, None)
    options = generate_registration_options(
        rp_id=settings.webauthn_rp_id, rp_name=settings.webauthn_rp_name,
        user_id=person.id.encode("ascii"), user_name=person.name, user_display_name=person.name,
        challenge=challenge, timeout=CHALLENGE_SECONDS * 1000,
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.PREFERRED, user_verification=UserVerificationRequirement.REQUIRED),
        exclude_credentials=[PublicKeyCredentialDescriptor(id=from_b64url(k.credential_id),
                                                           transports=_transports(k.transports))
                             for k in live_passkeys(session, person.id)])
    return _options(options)


def _take_challenge(session: Session, client_data_b64: str, purpose: str) -> Challenge:
    """The challenge this response answers: it must exist, be unused, unexpired and for this purpose."""
    try:
        client_data = parse_client_data_json(from_b64url(client_data_b64))
    except (WebAuthnException, ValueError, TypeError):
        fail("passkey_failed", "passkey_failed", 400)
    row = session.exec(select(Challenge).where(Challenge.challenge == b64url(client_data.challenge))).first()
    if row is None or row.purpose != purpose:
        raise api_error("passkey_failed", "passkey_failed", 400)
    if row.used_at is not None:
        fail("passkey_reused", "passkey_failed", 409)
    if row.expires_at < now():
        fail("passkey_expired", "passkey_expired", 410)
    row.used_at = now()          # single use, even if the check below fails
    session.add(row)
    session.flush()
    return row


def finish_passkey_registration(session: Session, person_id: str, credential: dict[str, Any], settings: Settings,
                                device_label: str = "") -> Passkey:
    """Check the phone's answer (origin, relying party, challenge, fingerprint) and keep the public key."""
    response = credential.get("response") if isinstance(credential, dict) else None
    if not isinstance(response, dict) or "clientDataJSON" not in response:
        fail("passkey_failed", "passkey_failed", 400)
    challenge = _take_challenge(session, response["clientDataJSON"], REGISTER)
    if challenge.person_id != person_id:
        fail("passkey_failed", "passkey_failed", 400)
    try:
        verified = verify_registration_response(
            credential=credential, expected_challenge=from_b64url(challenge.challenge),
            expected_rp_id=settings.webauthn_rp_id, expected_origin=settings.passkey_origins(),
            require_user_verification=True)
    except (InvalidRegistrationResponse, WebAuthnException, ValueError, TypeError, KeyError):
        fail("passkey_failed", "passkey_failed", 400)
    credential_id = b64url(verified.credential_id)
    if session.exec(select(Passkey).where(Passkey.credential_id == credential_id)).first() is not None:
        fail("passkey_known", "passkey_known", 409)
    transports = [t for t in response.get("transports", []) if isinstance(t, str)]
    key = Passkey(person_id=person_id, credential_id=credential_id, public_key=b64url(verified.credential_public_key),
                  sign_count=verified.sign_count, transports=json.dumps(transports),
                  device_label=" ".join(device_label.split())[:80])
    session.add(key)
    session.flush()
    return key


def begin_signature(session: Session, person_id: str, payload_hash: str, settings: Settings) -> dict[str, Any]:
    """Ask her fingerprint over something exact: the challenge carries `payload_hash`."""
    if len(payload_hash) != 64 or any(c not in "0123456789abcdef" for c in payload_hash):
        raise ValueError("payload_hash must be a SHA-256 hex digest")
    person = _person(session, person_id)
    keys = live_passkeys(session, person.id)
    if not keys:
        fail("no_passkey", "passkey_missing", 409, name=(person.name, person.name))
    challenge = _new_challenge(session, person.id, SIGN, payload_hash)
    options = generate_authentication_options(
        rp_id=settings.webauthn_rp_id, challenge=challenge, timeout=CHALLENGE_SECONDS * 1000,
        allow_credentials=[PublicKeyCredentialDescriptor(id=from_b64url(k.credential_id),
                                                         transports=_transports(k.transports)) for k in keys],
        user_verification=UserVerificationRequirement.REQUIRED)
    return _options(options)


@dataclass(frozen=True)
class SignedAssertion:
    """A checked fingerprint signature, with everything needed to check it again later."""
    person_id: str
    passkey_id: str
    challenge_id: str
    challenge: str            # base64url
    payload_hash: str
    authenticator_data: str   # base64url
    client_data_json: str     # base64url
    signature: str            # base64url


def verify_signature(session: Session, credential: dict[str, Any], expected_hash: str, settings: Settings,
                     *, person_id: str | None = None) -> SignedAssertion:
    """Check a fingerprint signature over `expected_hash`. Refuses reused or expired challenges,
    a challenge for a different hash, someone else's key, and a missing fingerprint check."""
    response = credential.get("response") if isinstance(credential, dict) else None
    if not isinstance(response, dict) or not all(
            isinstance(response.get(k), str) for k in ("clientDataJSON", "authenticatorData", "signature")):
        fail("passkey_failed", "passkey_failed", 400)
    challenge = _take_challenge(session, response["clientDataJSON"], SIGN)
    if challenge.payload_hash != expected_hash:
        fail("wrong_proposal", "passkey_wrong_proposal", 409)
    if person_id is not None and challenge.person_id != person_id:
        fail("passkey_failed", "passkey_failed", 400)
    key = _her_key(session, credential, from_b64url(challenge.challenge), challenge.person_id, settings)
    return SignedAssertion(person_id=key.person_id, passkey_id=key.id, challenge_id=challenge.id,
                           challenge=challenge.challenge, payload_hash=expected_hash,
                           authenticator_data=response["authenticatorData"],
                           client_data_json=response["clientDataJSON"], signature=response["signature"])


def _her_key(session: Session, credential: dict[str, Any], challenge: bytes, person_id: str,
             settings: Settings) -> Passkey:
    """Her live passkey signed this challenge, with her fingerprint, for our site. Moves its counter."""
    key = session.exec(select(Passkey).where(Passkey.credential_id == credential.get("rawId", credential.get("id")),
                                             Passkey.revoked_at.is_(None))).first()  # type: ignore[union-attr]
    if key is None or key.person_id != person_id:
        raise api_error("passkey_not_hers", "passkey_failed", 403)
    try:
        verified = verify_authentication_response(
            credential=credential, expected_challenge=challenge,
            expected_rp_id=settings.webauthn_rp_id, expected_origin=settings.passkey_origins(),
            credential_public_key=from_b64url(key.public_key), credential_current_sign_count=key.sign_count,
            require_user_verification=True)
    except (InvalidAuthenticationResponse, WebAuthnException, ValueError, TypeError, KeyError):
        fail("passkey_failed", "passkey_failed", 400)
    key.sign_count = verified.new_sign_count
    session.add(key)
    session.flush()
    return key


OFFLINE_PREFIX = "lekhasakhi:offline-sign:"


def offline_challenge(subject_hash: str, nonce: str, issued_at: str) -> bytes:
    """The challenge both phones compute offline: it names the request event (its hash), the group
    phone's nonce (16 bytes, base64url) and when it was asked (ISO 8601, as sent)."""
    return hashlib.sha256(f"{OFFLINE_PREFIX}{subject_hash}:{nonce}:{issued_at}".encode("utf-8")).digest()


def verify_offline_signature(session: Session, credential: dict[str, Any], *, person_id: str, subject_hash: str,
                             nonce: str, issued_at: str, settings: Settings) -> SignedAssertion:
    """Check a fingerprint signature made offline over a request event. The nonce and the time are
    the caller's to check (approvals.add_offline_signature)."""
    response = credential.get("response") if isinstance(credential, dict) else None
    if not isinstance(response, dict) or not all(
            isinstance(response.get(k), str) for k in ("clientDataJSON", "authenticatorData", "signature")):
        fail("passkey_failed", "passkey_failed", 400)
    challenge = offline_challenge(subject_hash, nonce, issued_at)
    key = _her_key(session, credential, challenge, person_id, settings)
    return SignedAssertion(person_id=key.person_id, passkey_id=key.id, challenge_id="",
                           challenge=b64url(challenge), payload_hash=subject_hash,
                           authenticator_data=response["authenticatorData"],
                           client_data_json=response["clientDataJSON"], signature=response["signature"])


def recheck_signature(public_key: str, *, challenge: str, payload_hash: str, authenticator_data: str,
                      client_data_json: str, signature: str, rp_id: str) -> bool:
    """Check a stored signature again, offline: the key signed this challenge, the challenge carries
    this hash, the relying party matches and the fingerprint was checked. Never raises."""
    try:
        raw_challenge = from_b64url(challenge)
        if raw_challenge[NONCE_BYTES:] != bytes.fromhex(payload_hash):
            return False
        return _assertion_holds(public_key, raw_challenge, authenticator_data, client_data_json, signature, rp_id)
    except (ValueError, TypeError):
        return False


def recheck_offline_signature(public_key: str, *, subject_hash: str, nonce: str, issued_at: str,
                              authenticator_data: str, client_data_json: str, signature: str, rp_id: str) -> bool:
    """Check a stored offline signature again: the key signed the challenge made from this event
    hash, nonce and time, for this site, with her fingerprint. Never raises."""
    return _assertion_holds(public_key, offline_challenge(subject_hash, nonce, issued_at), authenticator_data,
                            client_data_json, signature, rp_id)


def _assertion_holds(public_key: str, raw_challenge: bytes, authenticator_data: str, client_data_json: str,
                     signature: str, rp_id: str) -> bool:
    try:
        client_bytes = from_b64url(client_data_json)
        client = parse_client_data_json(client_bytes)
        if client.challenge != raw_challenge or client.type != "webauthn.get":
            return False
        auth_bytes = from_b64url(authenticator_data)
        auth = parse_authenticator_data(auth_bytes)
        if auth.rp_id_hash != hashlib.sha256(rp_id.encode("utf-8")).digest() or not auth.flags.uv:
            return False
        decoded = decode_credential_public_key(from_b64url(public_key))
        _verify_raw(public_key=decoded_public_key_to_cryptography(decoded), signature_alg=decoded.alg,
                    signature=from_b64url(signature), data=auth_bytes + hashlib.sha256(client_bytes).digest())
        return True
    except (InvalidSignature, WebAuthnException, ValueError, TypeError, KeyError, IndexError):
        return False
