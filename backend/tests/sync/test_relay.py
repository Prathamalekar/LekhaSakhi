"""`relay_events`: the meeting phone's events, carried by QR to someone who can see the books, who
hands them to the server. She only carries them: each is checked against the meeting phone's own
key and chain and runs as its owner, so a carried event counts once and a changed one counts never."""

from __future__ import annotations

from app.core.ids import new_id
from app.core.time import today
from tests.sync.test_sync import SyncPhone, _person, _statuses, client, world  # noqa: F401  (fixtures)


def _relay(courier: SyncPhone, group_id: str, device_id: str, *events: dict, expect: int = 200):
    r = courier.client.post(f"/api/v1/groups/{group_id}/sync/relay", headers=courier.headers,
                            json={"device_id": device_id, "events": list(events)})
    assert r.status_code == expect, r.text
    return r.json()["results"] if expect == 200 else r.json()


def _started(phone: SyncPhone) -> dict:
    meeting_id = new_id()
    return phone.event("meeting.started", {"meeting_id": meeting_id, "date": today().isoformat()}, meeting_id)


def _courier(client, group_id: str, role: str = "crp") -> SyncPhone:  # noqa: F811
    return SyncPhone(client, _person(client, "Kamla", role), group_id)


def test_carried_events_count_once_and_as_the_meeting_phone(client, world):  # noqa: F811
    phone, group_id = world["phone"], world["group_id"]
    courier = _courier(client, group_id)
    started = _started(phone)
    [answer] = _relay(courier, group_id, phone.phone.device_id, started)
    assert answer["status"] == "accepted", answer
    assert client.get(f"/api/v1/meetings/{started['meeting_id']}", headers=courier.headers).status_code == 200
    # The meeting phone finds the network later and sends the same event: it is a duplicate.
    assert _statuses(phone.send(started)) == ["duplicate"]
    # And its next event follows on in its own chain, as if it had sent the first itself.
    [after] = phone.send(phone.event("meeting.closed", {}, started["meeting_id"]))
    assert after.get("code") not in ("sync_seq_gap", "sync_prev_hash"), after


def test_a_changed_event_or_one_of_another_group_is_refused(client, world):  # noqa: F811
    phone, group_id = world["phone"], world["group_id"]
    courier = _courier(client, group_id)
    changed = _started(phone)
    changed["body"]["date"] = "2026-01-01"
    assert _relay(courier, group_id, phone.phone.device_id, changed)[0]["code"] == "sync_bad_hash"
    other = dict(_started(phone), group_id=new_id())
    assert _relay(courier, group_id, phone.phone.device_id, other)[0]["code"] == "sync_not_in_group"


def test_only_someone_who_sees_the_books_carries_and_not_for_her_own_phone(client, world):  # noqa: F811
    phone, group_id = world["phone"], world["group_id"]
    member = _courier(client, group_id, role="member")
    _relay(member, group_id, phone.phone.device_id, _started(phone), expect=403)
    courier = _courier(client, group_id)
    own = _started(courier)
    assert _relay(courier, group_id, courier.phone.device_id, own)[0]["code"] == "sync_wrong_device"
