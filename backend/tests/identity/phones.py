"""A software phone key for tests: what the app's keystore does when it signs in."""

from __future__ import annotations

from dataclasses import dataclass, field

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

from tests.authenticator import Authenticator, b64url, from_b64url

PREFIX = b"lekhasakhi:device:"


@dataclass
class Phone:
    raw_signature: bool = False      # WebCrypto's r||s instead of DER
    key: ec.EllipticCurvePrivateKey = field(default_factory=lambda: ec.generate_private_key(ec.SECP256R1()))
    device_id: str = ""

    @property
    def public_key(self) -> str:
        return b64url(self.key.public_key().public_bytes(serialization.Encoding.DER,
                                                         serialization.PublicFormat.SubjectPublicKeyInfo))

    def sign(self, challenge: str) -> str:
        der = self.key.sign(PREFIX + from_b64url(challenge), ec.ECDSA(hashes.SHA256()))
        if not self.raw_signature:
            return b64url(der)
        r, s = decode_dss_signature(der)
        return b64url(r.to_bytes(32, "big") + s.to_bytes(32, "big"))

    def bind(self, client, person_id: str, kind: str = "personal", **extra) -> dict:
        r = client.post("/api/devices", json={"person_id": person_id, "public_key": self.public_key,
                                              "app_version": "1.0.0", "kind": kind, **extra})
        if r.status_code == 200:
            self.device_id = r.json()["id"]
        return r

    def proof(self, client) -> dict:
        challenge = client.post("/api/sessions/challenge", json={"device_id": self.device_id}).json()["challenge"]
        return {"challenge": challenge, "signature": self.sign(challenge)}

    def sign_in(self, client):
        return client.post("/api/sessions", json={"device_id": self.device_id, **self.proof(client)})

    def refresh(self, client, refresh_token: str):
        return client.post("/api/sessions/refresh", json={"refresh_token": refresh_token, **self.proof(client)})


def add_crp(client, name: str = "Asha") -> tuple[str, Authenticator]:
    """A CRP for the group, with a passkey on her own phone."""
    person_id = client.post("/api/people", json={"name": name}).json()["id"]
    r = client.post(f"/api/people/{person_id}/roles", json={"role": "crp", "resolution": "Block ne bheja"})
    assert r.status_code == 200, r.text
    phone = Authenticator()
    options = client.post(f"/api/people/{person_id}/passkeys/options").json()
    done = client.post(f"/api/people/{person_id}/passkeys", json={"credential": phone.create(options)})
    assert done.status_code == 200, done.text
    return person_id, phone


def sign_as(client, proposal_id: str, person_id: str, phone: Authenticator, expect: int = 200) -> dict:
    options = client.post(f"/api/proposals/{proposal_id}/signatures/options", json={"person_id": person_id})
    if options.status_code != 200:
        assert options.status_code == expect, options.text
        return options.json()
    r = client.post(f"/api/proposals/{proposal_id}/signatures",
                    json={"credential": phone.get(options.json()), "decision": "approve"})
    assert r.status_code == expect, r.text
    return r.json()
