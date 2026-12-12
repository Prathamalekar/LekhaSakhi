"""A software passkey authenticator for tests: what a phone's fingerprint sensor and keystore do.

It makes real WebAuthn responses (P-256 keys, "none" attestation, CBOR, ECDSA signatures), so
the server is tested through py_webauthn's actual checks, the same way a virtual authenticator
in a browser would test it.
"""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
import struct
from dataclasses import dataclass, field

import cbor2
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

ORIGIN = "http://localhost:8080"
RP_ID = "localhost"


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def from_b64url(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


@dataclass
class Credential:
    credential_id: bytes
    key: ec.EllipticCurvePrivateKey
    user_handle: bytes
    sign_count: int = 0


@dataclass
class Authenticator:
    """One phone. `verified=False` pretends the fingerprint check was skipped."""
    origin: str = ORIGIN
    rp_id: str = RP_ID
    verified: bool = True
    credentials: dict[str, Credential] = field(default_factory=dict)

    def _flags(self, attested: bool) -> int:
        return 0x01 | (0x04 if self.verified else 0) | (0x40 if attested else 0)   # UP, UV, AT

    def create(self, options: dict) -> dict:
        """navigator.credentials.create(): a new key for this relying party and user."""
        key = ec.generate_private_key(ec.SECP256R1())
        cred_id = secrets.token_bytes(32)
        user_handle = from_b64url(options["user"]["id"])
        self.credentials[b64url(cred_id)] = Credential(cred_id, key, user_handle)
        numbers = key.public_key().public_numbers()
        cose = cbor2.dumps({1: 2, 3: -7, -1: 1, -2: numbers.x.to_bytes(32, "big"), -3: numbers.y.to_bytes(32, "big")})
        auth_data = (hashlib.sha256(options["rp"]["id"].encode()).digest() + bytes([self._flags(True)])
                     + struct.pack(">I", 0) + bytes(16) + struct.pack(">H", len(cred_id)) + cred_id + cose)
        client = json.dumps({"type": "webauthn.create", "challenge": options["challenge"], "origin": self.origin,
                             "crossOrigin": False}).encode()
        attestation = cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": auth_data})
        return {"id": b64url(cred_id), "rawId": b64url(cred_id), "type": "public-key",
                "response": {"clientDataJSON": b64url(client), "attestationObject": b64url(attestation),
                             "transports": ["internal"]},
                "clientExtensionResults": {}, "authenticatorAttachment": "platform"}

    def get(self, options: dict, *, credential_id: str | None = None, challenge: str | None = None) -> dict:
        """navigator.credentials.get(): sign the challenge with one of the allowed keys."""
        allowed = [c["id"] for c in options.get("allowCredentials", [])]
        chosen = credential_id or next(c for c in allowed if c in self.credentials)
        cred = self.credentials[chosen]
        cred.sign_count += 1
        auth_data = (hashlib.sha256(self.rp_id.encode()).digest() + bytes([self._flags(False)])
                     + struct.pack(">I", cred.sign_count))
        client = json.dumps({"type": "webauthn.get", "challenge": challenge or options["challenge"],
                             "origin": self.origin, "crossOrigin": False}).encode()
        signature = cred.key.sign(auth_data + hashlib.sha256(client).digest(), ec.ECDSA(hashes.SHA256()))
        return {"id": chosen, "rawId": chosen, "type": "public-key",
                "response": {"clientDataJSON": b64url(client), "authenticatorData": b64url(auth_data),
                             "signature": b64url(signature), "userHandle": b64url(cred.user_handle)},
                "clientExtensionResults": {}, "authenticatorAttachment": "platform"}
