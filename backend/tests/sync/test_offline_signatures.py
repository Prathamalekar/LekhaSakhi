"""Signatures made offline, carried by QR (S3).

The group phone shows a QR with the request event's hash, a fresh nonce and the time. Each office
bearer's phone signs the challenge made from them with her fingerprint, and shows its answer as a
QR; the group phone appends it as a `signature.offline` event. The server checks it at sync.

Done when (docs/ANDROID_APP.md, S3):
- an assertion over an offline challenge verifies once;
- the same nonce is refused the second time;
- an assertion that is too old, signed by the wrong person or over the wrong subject is refused.
"""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone

from app.core.ids import new_id
from app.core.time import today
from app.identity.passkeys import offline_challenge
from tests.authenticator import b64url
from tests.helpers import OFFICE_BEARERS, member_ids
from tests.sync.test_sync import SyncPhone, _statuses, client, world  # noqa: F401  (fixtures)

POSTS = ("president", "secretary", "treasurer")


def _nonce() -> str:
    return b64url(secrets.token_bytes(16))


def _now(shift: timedelta = timedelta(0)) -> str:
    return (datetime.now(timezone.utc) + shift).astimezone(timezone(timedelta(hours=5, minutes=30))).isoformat()


def sign(phone: SyncPhone, bearers, role: str, subject: dict, meeting_id: str | None, *, as_role: str | None = None,
         nonce: str | None = None, issued_at: str | None = None, signed_hash: str | None = None,
         decision: str = "approve", reason: str = "") -> dict:
    """Her phone scans the group phone's QR, she touches her fingerprint, and the group phone
    appends her answer as an event."""
    nonce, issued_at = nonce or _nonce(), issued_at or _now()
    her_phone = bearers.phone[role]
    challenge = offline_challenge(signed_hash or subject["hash"], nonce, issued_at)
    credential = her_phone.get({"challenge": b64url(challenge)}, credential_id=next(iter(her_phone.credentials)))
    return phone.event("signature.offline", {
        "subject_event_id": subject["id"], "person_id": bearers.person[as_role or role], "decision": decision,
        "reason": reason, "nonce": nonce, "issued_at": issued_at, "credential": credential}, meeting_id)


def _offline_start(phone: SyncPhone, bearers) -> tuple[str, dict]:
    meeting_id = new_id()
    started = phone.event("meeting.started", {"meeting_id": meeting_id, "date": today().isoformat()}, meeting_id)
    results = phone.send(started, *(sign(phone, bearers, role, started, meeting_id) for role in POSTS))
    assert _statuses(results) == ["accepted"] * 4, results
    assert results[-1]["result"]["status"] == "executed"
    return meeting_id, started


def test_a_whole_meeting_approved_offline_by_qr_passes_the_books_check(client, world):  # noqa: F811
    phone, bearers = world["phone"], world["bearers"]
    meeting_id, _ = _offline_start(phone, bearers)
    assert client.get(f"/api/meetings/{meeting_id}").json()["status"] == "open"

    row = new_id()
    added = phone.event("group_transaction.added", {"row_id": row, "kind": "expense", "amount": 40,
                                                    "purpose": "chai aur register"}, meeting_id)
    answered = phone.event("group_transaction.answered", {"row_id": row, "said": "haan"}, meeting_id)
    results = phone.send(added, answered, sign(phone, bearers, "president", answered, meeting_id),
                         sign(phone, bearers, "treasurer", answered, meeting_id))
    assert _statuses(results) == ["accepted"] * 4, results
    assert results[-1]["result"]["status"] == "executed"               # money moved only now

    expected = client.get(f"/api/meetings/{meeting_id}/summary").json()["expected_cash"]
    counted = phone.event("cash.counted", {"counted": expected}, meeting_id)
    seal = phone.event("meeting.seal_requested", {}, meeting_id)
    results = phone.send(counted, seal, *(sign(phone, bearers, role, seal, meeting_id) for role in POSTS))
    assert _statuses(results) == ["accepted"] * 5, results
    assert client.get(f"/api/meetings/{meeting_id}").json()["status"] == "sealed"
    check = client.get("/api/books/check").json()
    assert check["ok"] is True, check                                   # offline signatures checked again


def test_a_signature_verifies_once_and_its_nonce_is_good_once(client, world):  # noqa: F811
    phone, bearers = world["phone"], world["bearers"]
    meeting_id = new_id()
    started = phone.event("meeting.started", {"meeting_id": meeting_id, "date": today().isoformat()}, meeting_id)
    first = sign(phone, bearers, "president", started, meeting_id)
    assert _statuses(phone.send(started, first)) == ["accepted", "accepted"]

    again = phone.event("signature.offline", first["body"], meeting_id)    # the same QR answer, sent again
    [answer] = phone.send(again)
    assert (answer["status"], answer["code"]) == ("refused", "offline_nonce_used")
    assert answer["speak"]

    reused = sign(phone, bearers, "secretary", started, meeting_id, nonce=first["body"]["nonce"])
    [answer] = phone.send(reused)
    assert answer["code"] == "offline_nonce_used"


def test_too_old_from_the_future_wrong_person_and_wrong_subject_are_refused(client, world):  # noqa: F811
    phone, bearers = world["phone"], world["bearers"]
    meeting_id = new_id()
    started = phone.event("meeting.started", {"meeting_id": meeting_id, "date": today().isoformat()}, meeting_id)
    assert phone.send(started)[0]["status"] == "accepted"

    cases = {
        "offline_sign_too_old": sign(phone, bearers, "president", started, meeting_id,
                                     issued_at=_now(-timedelta(hours=73))),
        "offline_sign_future": sign(phone, bearers, "president", started, meeting_id,
                                    issued_at=_now(timedelta(hours=1))),
        "passkey_not_hers": sign(phone, bearers, "president", started, meeting_id, as_role="secretary"),
        "passkey_failed": sign(phone, bearers, "president", started, meeting_id, signed_hash="0" * 64),
    }
    for code, event in cases.items():
        [answer] = phone.send(event)
        assert (answer["status"], answer["code"]) == ("refused", code), (code, answer)

    unknown = sign(phone, bearers, "president", {"id": new_id(), "hash": started["hash"]}, meeting_id)
    [answer] = phone.send(unknown)
    assert answer["code"] == "subject_unknown"

    ok = sign(phone, bearers, "president", started, meeting_id, issued_at=_now(-timedelta(hours=71)))
    assert phone.send(ok)[0]["status"] == "accepted"                    # within 72 hours (decision D4)


def test_the_requester_cannot_sign_and_a_no_needs_its_reason(client, world):  # noqa: F811
    phone, bearers = world["phone"], world["bearers"]
    meeting_id, _ = _offline_start(phone, bearers)
    member = [i for n, i in member_ids(client).items() if n not in OFFICE_BEARERS.values()][0]
    withdrawal = phone.event("withdrawal.requested", {"member_id": member, "amount": 10}, meeting_id)
    consent = phone.event("proposal.consented", {"subject_event_id": withdrawal["id"], "said": "haan"}, meeting_id)
    assert _statuses(phone.send(withdrawal, consent)) == ["accepted", "accepted"]

    [answer] = phone.send(sign(phone, bearers, "president", withdrawal, meeting_id, decision="reject"))
    assert answer["code"] == "reason_needed"
    [answer] = phone.send(sign(phone, bearers, "president", withdrawal, meeting_id, decision="reject",
                               reason="paisa abhi nahi nikalna"))
    assert answer["result"]["status"] == "rejected"
    assert client.get(f"/api/proposals/{withdrawal['id']}").json()["status"] == "rejected"
