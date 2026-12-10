"""The sync module (S2): a phone's signed events, the change feed and a new phone's snapshot.

Done when (docs/ANDROID_APP.md, S2):
- a whole meeting's events, posted again, leave the books the same and every answer `duplicate`;
- a gap in seq, a bad signature, a revoked phone and a second writer to a locked meeting are
  each refused with a code;
- `changes_since` returns only her groups' rows.
"""

from __future__ import annotations

from datetime import date

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlmodel import Session

from app.core.hashing import canonical_json, sha256_hex
from app.core.ids import new_id
from app.core.settings import Settings
from app.core.time import today
from app.main import create_app
from app.models import Group, Member
from app.registry.bylaws import set_bylaws
from tests.authenticator import b64url
from tests.helpers import OFFICE_BEARERS, bearers_of, member_ids
from tests.identity.phones import Phone

EVENT_PREFIX = b"lekhasakhi:event:"


class SyncPhone:
    """A phone's event log: each event signed with its key, chained to the one before."""

    def __init__(self, client, person_id: str, group_id: str, kind: str = "personal"):
        self.phone = Phone()
        r = self.phone.bind(client, person_id, kind=kind)
        assert r.status_code == 200, r.text
        self.headers = {"Authorization": f"Bearer {self.phone.sign_in(client).json()['access_token']}"}
        self.client, self.group_id = client, group_id
        self.seq, self.prev = 0, "0" * 64

    def event(self, type_: str, body: dict, meeting_id: str | None = None, *, key=None, seq: int | None = None,
              advance: bool = True) -> dict:
        env = {"id": new_id(), "device_id": self.phone.device_id, "seq": seq or self.seq + 1,
               "prev_hash": self.prev, "type": type_, "group_id": self.group_id, "meeting_id": meeting_id,
               "at": "2026-12-10T10:31:02+05:30", "body": body}
        env["hash"] = sha256_hex(canonical_json(env))
        signer = key or self.phone.key
        env["signature"] = b64url(signer.sign(EVENT_PREFIX + bytes.fromhex(env["hash"]), ec.ECDSA(hashes.SHA256())))
        if advance:
            self.seq, self.prev = env["seq"], env["hash"]
        return env

    def send(self, *events: dict, expect: int = 200) -> list[dict]:
        r = self.client.post("/api/v1/sync/events", headers=self.headers,
                             json={"device_id": self.phone.device_id, "events": list(events)})
        assert r.status_code == expect, r.text
        return r.json()["results"] if expect == 200 else r.json()

    def get(self, path: str):
        return self.client.get(f"/api/v1{path}", headers=self.headers)


@pytest.fixture
def client(fresh_db):
    with TestClient(create_app(Settings(database_url=fresh_db, dev_sign_in=True, seed_on_start=True))) as c:
        yield c


def _person(client, name: str, role: str, member_id: str | None = None) -> str:
    person_id = client.post("/api/people", json={"name": name}).json()["id"]
    r = client.post(f"/api/people/{person_id}/roles", json={"role": role, "member_id": member_id})
    assert r.status_code == 200, r.text
    return person_id


@pytest.fixture
def world(client):
    """The demo group, its office bearers with passkeys, and the group phone in the bookkeeper's name."""
    bearers = bearers_of(client)
    group_id = client.get("/api/group").json()["id"]
    keeper = _person(client, "Lata", "bookkeeper")
    return {"bearers": bearers, "group_id": group_id, "keeper": keeper,
            "phone": SyncPhone(client, keeper, group_id, kind="group_phone")}


def _books(owner_engine) -> dict[str, int]:
    with owner_engine.connect() as conn:
        return {table: conn.execute(text(f'SELECT count(*) FROM "{table}"')).scalar()
                for table in ("journal_entry", "posting", "transaction", "proposal", "device_event", "turn")}


def _statuses(results: list[dict]) -> list[str]:
    return [r["status"] for r in results]


def _start(phone: SyncPhone, bearers) -> str:
    """meeting.started from the phone; the three office bearers open it on their own phones."""
    meeting_id = new_id()
    [started] = phone.send(phone.event("meeting.started", {"meeting_id": meeting_id, "date": today().isoformat()},
                                       meeting_id))
    assert started["status"] == "accepted", started
    assert started["result"]["meeting_id"] == meeting_id
    bearers.approve(started["result"]["opening_proposal_id"])
    return meeting_id


def test_a_whole_meeting_posted_twice_leaves_the_books_the_same(client, world, owner_engine):
    phone, bearers = world["phone"], world["bearers"]
    snapshot = phone.get("/sync/snapshot").json()
    savings = {d["member_id"]: d["savings"] for d in snapshot["dues"]}
    ids = member_ids(client)
    first, second = [ids[n] for n in ids if n not in OFFICE_BEARERS.values()][:2]

    events = [phone.event("meeting.started", {"meeting_id": (meeting_id := new_id()), "date": today().isoformat()},
                          meeting_id)]
    [started] = phone.send(*events)
    bearers.approve(started["result"]["opening_proposal_id"])
    assert client.get(f"/api/meetings/{meeting_id}").json()["status"] == "open"

    turn_a, turn_b, row = new_id(), new_id(), new_id()
    part = [
        phone.event("attendance.marked", {"marks": [{"member_id": first, "present": True},
                                                    {"member_id": second, "present": True, "late": True}]},
                    meeting_id),
        phone.event("turn.started", {"turn_id": turn_a, "member_id": first}, meeting_id),
        phone.event("turn.recorded", {"turn_id": turn_a, "savings": savings[first], "transcript": "sau rupaye",
                                      "confidence": 920, "alternatives": [{"text": "sau", "confidence": 910}]},
                    meeting_id),
        phone.event("turn.confirmed", {"turn_id": turn_a, "said": "haan"}, meeting_id),
        phone.event("turn.started", {"turn_id": turn_b, "member_id": second}, meeting_id),
        phone.event("turn.recorded", {"turn_id": turn_b, "savings": savings[second]}, meeting_id),
        phone.event("turn.confirmed", {"turn_id": turn_b, "said": "haan"}, meeting_id),
        phone.event("group_transaction.added", {"row_id": row, "kind": "expense", "amount": 40,
                                                "purpose": "chai aur register"}, meeting_id),
        phone.event("group_transaction.answered", {"row_id": row, "said": "haan"}, meeting_id),
    ]
    withdrawal = phone.event("withdrawal.requested", {"member_id": first, "amount": 10}, meeting_id)
    part += [withdrawal, phone.event("proposal.consented", {"subject_event_id": withdrawal["id"], "said": "haan"},
                                     meeting_id),
             phone.event("utterance.recorded", {"utterance_id": new_id(), "text": "agli baithak somvar ko",
                                                "confidence": 800}, meeting_id)]
    events += part
    results = phone.send(*part)
    assert _statuses(results) == ["accepted"] * len(part), results
    assert results[2]["result"]["lines"]["read_back"]["speak"]          # her amount, read back to her
    assert results[9]["result"]["proposal_id"] == withdrawal["id"]      # the event's id is the proposal's
    assert results[10]["result"]["status"] == "waiting"
    assert client.get(f"/api/turns/{turn_a}").json()["id"] == turn_a    # the phone's ids are kept

    expense = results[8]["result"]["proposal_id"]                       # money out: a proposal, not a posting
    for proposal_id in (expense, withdrawal["id"]):                     # money goes out only once they sign
        for role in ("president", "secretary"):
            bearers.sign(proposal_id, role)
    expected = client.get(f"/api/meetings/{meeting_id}/summary").json()["expected_cash"]
    end = [phone.event("cash.counted", {"counted": expected}, meeting_id),
           phone.event("meeting.seal_requested", {}, meeting_id)]
    events += end
    results = phone.send(*end)
    assert _statuses(results) == ["accepted", "accepted"], results
    assert results[0]["result"]["closed"] is True
    assert client.get(f"/api/meetings/{meeting_id}").json()["status"] == "closed"

    books = _books(owner_engine)
    again = phone.send(*events)
    assert _statuses(again) == ["duplicate"] * len(events)
    assert [a["first_status"] for a in again] == ["accepted"] * len(events)
    stored = {e["id"]: a for e, a in zip(events, again)}
    assert stored[withdrawal["id"]]["result"]["proposal_id"] == withdrawal["id"]   # the stored answer, again
    assert all("lines" not in (a.get("result") or {}) for a in again)  # what was said back is not kept
    assert _books(owner_engine) == books


def test_a_gap_a_bad_signature_a_changed_event_and_a_reused_id_are_refused(client, world, owner_engine):
    phone = world["phone"]
    body = {"meeting_id": (meeting_id := new_id()), "date": today().isoformat()}

    gap = phone.event("meeting.started", body, meeting_id, seq=2, advance=False)
    after = phone.event("meeting.started", body, meeting_id, seq=3, advance=False)
    results = phone.send(gap, after)
    assert [(r["status"], r["code"]) for r in results] == [("refused", "sync_seq_gap"),
                                                           ("refused", "sync_after_refused")]
    assert results[0]["speak"] and results[0]["show"]                   # said aloud, in her language

    forged = phone.event("meeting.started", body, meeting_id, key=ec.generate_private_key(ec.SECP256R1()),
                         advance=False)
    assert phone.send(forged)[0]["code"] == "sync_bad_signature"

    changed = phone.event("meeting.started", body, meeting_id, advance=False)
    changed["body"] = {**body, "date": "2026-01-01"}                    # changed after it was signed
    assert phone.send(changed)[0]["code"] == "sync_bad_hash"

    wrong_prev = phone.event("meeting.started", body, meeting_id, advance=False)
    wrong_prev["prev_hash"] = "f" * 64
    wrong_prev["hash"] = sha256_hex(canonical_json({k: v for k, v in wrong_prev.items()
                                                    if k not in ("hash", "signature")}))
    wrong_prev["signature"] = b64url(phone.phone.key.sign(EVENT_PREFIX + bytes.fromhex(wrong_prev["hash"]),
                                                          ec.ECDSA(hashes.SHA256())))
    assert phone.send(wrong_prev)[0]["code"] == "sync_prev_hash"
    assert _books(owner_engine)["device_event"] == 0                    # none of them can be trusted

    good = phone.event("meeting.started", body, meeting_id)
    assert phone.send(good)[0]["status"] == "accepted"
    reused = phone.event("meeting.started", body, meeting_id, advance=False)
    reused["id"] = good["id"]
    reused["hash"] = sha256_hex(canonical_json({k: v for k, v in reused.items() if k not in ("hash", "signature")}))
    reused["signature"] = b64url(phone.phone.key.sign(EVENT_PREFIX + bytes.fromhex(reused["hash"]),
                                                      ec.ECDSA(hashes.SHA256())))
    assert phone.send(reused)[0]["code"] == "sync_event_id_reused"


def test_a_second_phone_cannot_write_in_a_meeting_another_phone_started(client, world):
    phone, bearers = world["phone"], world["bearers"]
    meeting_id = _start(phone, bearers)
    member = [i for n, i in member_ids(client).items() if n not in OFFICE_BEARERS.values()][0]
    other = SyncPhone(client, _person(client, "Meena", "bookkeeper"), world["group_id"])
    [answer] = other.send(other.event("turn.started", {"turn_id": new_id(), "member_id": member}, meeting_id))
    assert (answer["status"], answer["code"]) == ("refused", "meeting_locked")
    assert answer["speak"]

    # Stored as refused: it keeps its place in that phone's chain, and needs the office bearers' attention.
    changes = phone.get("/sync/changes?cursor=0").json()["changes"]
    assert any(c["entity"] == "device_event" and c["entity_id"] == answer["id"] for c in changes)
    [nxt] = other.send(other.event("turn.started", {"turn_id": new_id(), "member_id": member}, meeting_id))
    assert nxt["code"] == "meeting_locked"                              # its seq follows the refused one


def test_a_retired_phone_and_another_phones_batch_are_refused(client, world, owner_engine):
    phone = world["phone"]
    event = phone.event("meeting.started", {"meeting_id": (m := new_id()), "date": today().isoformat()}, m,
                        advance=False)
    r = client.post("/api/v1/sync/events", headers=phone.headers, json={"device_id": new_id(), "events": [event]})
    assert (r.status_code, r.json()["error"]["code"]) == (403, "sync_wrong_device")
    r = client.post("/api/v1/sync/events", json={"device_id": phone.phone.device_id, "events": [event]})
    assert (r.status_code, r.json()["error"]["code"]) == (403, "sync_wrong_device")   # the browser has no key

    with owner_engine.begin() as conn:                  # the phone is retired (two office bearers and the CRP)
        conn.execute(text("UPDATE device SET revoked_at = now() WHERE id = :id"), {"id": phone.phone.device_id})
    error = phone.send(event, expect=401)["error"]
    assert error["code"] == "device_revoked" and error["speak"]


def test_a_batch_too_big_is_refused_whole(client, world):
    phone = world["phone"]
    events = [phone.event("meeting.closed", {}, None, advance=False) for _ in range(51)]
    assert phone.send(*events, expect=413)["error"]["code"] == "sync_batch_too_big"


def test_an_event_runs_with_its_online_twins_role_check(client, world):
    ids = member_ids(client)
    her = [i for n, i in ids.items() if n not in OFFICE_BEARERS.values()][0]
    mine = SyncPhone(client, _person(client, "Radha", "member", her), world["group_id"])
    [answer] = mine.send(mine.event("meeting.started", {"meeting_id": (m := new_id()), "date": today().isoformat()},
                                    m))
    assert (answer["status"], answer["code"]) == ("refused", "not_allowed")


def test_an_id_the_phone_made_cannot_name_another_row(client, world):
    phone, bearers = world["phone"], world["bearers"]
    meeting_id = _start(phone, bearers)
    member = [i for n, i in member_ids(client).items() if n not in OFFICE_BEARERS.values()][0]
    [answer] = phone.send(phone.event("turn.started", {"turn_id": meeting_id, "member_id": member}, meeting_id))
    assert answer["status"] == "accepted"               # a turn and a meeting are different tables
    [answer] = phone.send(phone.event("group_transaction.added", {"row_id": answer["result"]["turn_id"],
                                                                  "kind": "expense", "amount": 5, "purpose": "pen"},
                                      meeting_id))
    assert answer["status"] == "accepted"
    [answer] = phone.send(phone.event("turn.started", {"turn_id": meeting_id, "member_id": member}, meeting_id))
    assert (answer["status"], answer["code"]) == ("refused", "id_taken")


def test_changes_are_only_her_groups_and_only_what_she_may_read(client, world, owner_engine):
    phone, bearers = world["phone"], world["bearers"]
    with Session(owner_engine) as s:                    # another SHG, on the same server
        other = Group(name="Pragati SHG")
        s.add(other)
        s.flush()
        set_bylaws(s, other.id, {}, effective_from=date(2026, 1, 1), resolution="test", set_by="test")
        s.add(Member(group_id=other.id, name_roman="Pragati didi", name_devanagari="दीदी"))
        s.commit()
        other_id = other.id
    _start(phone, bearers)

    seen, cursor = [], 0
    while True:                                         # page by page, as the phone does
        page = phone.get(f"/sync/changes?cursor={cursor}&limit=50").json()
        seen += page["changes"]
        assert page["cursor"] >= cursor
        cursor = page["cursor"]
        if not page["more"]:
            break
    assert seen and {c["group_id"] for c in seen} == {world["group_id"]}
    assert other_id not in {c["group_id"] for c in seen}
    assert {"meeting", "proposal", "member"} <= {c["entity"] for c in seen}
    assert [c["seq"] for c in seen] == sorted(c["seq"] for c in seen)
    assert phone.get(f"/sync/changes?cursor={cursor}").json()["changes"] == []

    her = [i for n, i in member_ids(client).items() if n not in OFFICE_BEARERS.values()][0]
    mine = SyncPhone(client, _person(client, "Radha", "member", her), world["group_id"])
    changes = mine.get("/sync/changes?cursor=0").json()["changes"]
    assert changes
    assert all(c["entity"] in ("group", "member", "meeting", "bylaws") or c["member_id"] == her for c in changes)


def test_a_new_phone_gets_its_starting_state(client, world):
    phone, bearers = world["phone"], world["bearers"]
    before = phone.get("/sync/snapshot").json()
    assert before["meeting"] is None and before["members"] and before["dues"]
    assert before["bylaws"]["rules"]["compulsory_savings"] == before["dues"][0]["savings"]
    assert len(before["phrases_version"]) == 16
    held = {p["member_id"]: p for p in before["positions"]}          # for the kisht rules offline
    assert set(held) == {d["member_id"] for d in before["dues"]}
    for member_id, p in held.items():
        position = client.get(f"/api/v1/ledger/positions/{member_id}").json()
        assert (p["savings_total"], p["loan"]) == (position["savings_total"], position["loan"])
    meeting_id = _start(phone, bearers)
    after = phone.get("/sync/snapshot").json()
    assert after["meeting"]["id"] == meeting_id and after["meeting"]["device_id"] == phone.phone.device_id
    assert after["cursor"] > before["cursor"]
    assert phone.get(f"/sync/changes?cursor={after['cursor']}").json()["changes"] == []
    r = client.get("/api/v1/sync/snapshot")             # the browser: no bound phone
    assert (r.status_code, r.json()["error"]["code"]) == (403, "sync_wrong_device")


SAME = ("verified", "present", "late", "paid_by", "totals", "by_member", "collected", "cash", "bank")


def _what_the_seal_covers(client, meeting_id: str) -> dict:
    totals = client.get(f"/api/meetings/{meeting_id}/totals").json()
    return {**{k: totals[k] for k in SAME},
            "group_transactions": [{k: v for k, v in g.items() if k != "id"} for g in totals["group_transactions"]]}


def test_a_meeting_from_events_equals_the_same_meeting_held_online(client, world):
    """Build plan, S2: the same meeting, once online and once from the phone's events."""
    phone, bearers = world["phone"], world["bearers"]
    ids = member_ids(client)
    first, second = [ids[n] for n in ids if n not in OFFICE_BEARERS.values()][:2]
    savings = {d["member_id"]: d["savings"] for d in phone.get("/sync/snapshot").json()["dues"]}
    marks = [{"member_id": first, "present": True}, {"member_id": second, "present": True, "late": True}]

    def settle(meeting_id: str, proposal_id: str) -> int:
        """Two office bearers sign the expense; the cash the box should hold."""
        for role in ("president", "secretary"):
            bearers.sign(proposal_id, role)
        return client.get(f"/api/meetings/{meeting_id}/summary").json()["expected_cash"]

    # Online, through the routes the web app calls.
    online = client.post("/api/meetings", json={}).json()
    bearers.approve(online["opening_proposal_id"])
    online_id = online["id"]
    assert client.post(f"/api/meetings/{online_id}/attendance/marks", json={"marks": marks}).status_code == 200
    for member in (first, second):
        turn = client.post(f"/api/meetings/{online_id}/turns", json={"member_id": member}).json()["id"]
        assert client.post(f"/api/turns/{turn}/record", json={"savings": savings[member]}).status_code == 200
        assert client.post(f"/api/turns/{turn}/confirm", json={"said": "haan"}).status_code == 200
    row = client.post(f"/api/meetings/{online_id}/group-transactions",
                      json={"kind": "expense", "amount": 40, "purpose": "chai aur register"}).json()["id"]
    proposal = client.post(f"/api/group-transactions/{row}/confirm", json={"said": "haan"}).json()["proposal_id"]
    expected = settle(online_id, proposal)
    assert client.post(f"/api/meetings/{online_id}/cash-count", json={"counted": expected}).json()["closed"]

    # The same meeting from the group phone's events.
    meeting_id = _start(phone, bearers)
    events = [phone.event("attendance.marked", {"marks": marks}, meeting_id)]
    for member in (first, second):
        turn = new_id()
        events += [phone.event("turn.started", {"turn_id": turn, "member_id": member}, meeting_id),
                   phone.event("turn.recorded", {"turn_id": turn, "savings": savings[member]}, meeting_id),
                   phone.event("turn.confirmed", {"turn_id": turn, "said": "haan"}, meeting_id)]
    row = new_id()
    events += [phone.event("group_transaction.added", {"row_id": row, "kind": "expense", "amount": 40,
                                                       "purpose": "chai aur register"}, meeting_id),
               phone.event("group_transaction.answered", {"row_id": row, "said": "haan"}, meeting_id)]
    results = phone.send(*events)
    assert _statuses(results) == ["accepted"] * len(events), results
    expected = settle(meeting_id, results[-1]["result"]["proposal_id"])
    [counted] = phone.send(phone.event("cash.counted", {"counted": expected}, meeting_id))
    assert counted["result"]["closed"] is True

    held = _what_the_seal_covers(client, online_id)
    assert held["collected"] == savings[first] + savings[second] and held["group_transactions"]
    assert _what_the_seal_covers(client, meeting_id) == held
