"""The server referee: a synced turn's words read again by the server's parser.

Done when (docs/ANDROID_APP.md, section 9): a mismatch does not refuse the event and the phone's
amounts stand; the turn is marked `recheck`, the bookkeeper sees it, and clears it with a note.
"""

from __future__ import annotations

from app.core.ids import new_id
from tests.helpers import OFFICE_BEARERS, member_ids
from tests.sync.test_sync import _start, client, world  # noqa: F401  (fixtures)


def _member(client) -> str:
    ids = member_ids(client)
    return [ids[n] for n in ids if n not in OFFICE_BEARERS.values()][0]


def _other(client, not_this: str) -> str:
    ids = member_ids(client)
    return [ids[n] for n in ids if n not in OFFICE_BEARERS.values() and ids[n] != not_this][0]


def _turn(world, meeting_id: str, member_id: str, recorded: dict, *, confirm: bool = True) -> tuple[str, dict]:
    phone = world["phone"]
    turn = new_id()
    events = [phone.event("turn.started", {"turn_id": turn, "member_id": member_id}, meeting_id),
              phone.event("turn.recorded", {"turn_id": turn, **recorded}, meeting_id)]
    if confirm:
        events.append(phone.event("turn.confirmed", {"turn_id": turn, "said": "haan"}, meeting_id))
    results = phone.send(*events)
    assert [r["status"] for r in results] == ["accepted"] * len(events), results
    return turn, results[1]["result"]


def test_words_and_amounts_that_agree_leave_no_mark(client, world):
    meeting = _start(world["phone"], world["bearers"])
    member = _member(client)
    _, said = _turn(world, meeting, member, {"savings": 100, "transcript": "सौ रुपये बचत", "source": "browser"})
    assert said["recheck"] is None
    _, total = _turn(world, meeting, _other(client, member), {"savings": 500, "transcript": "पाँच सौ",
                                                                "source": "sarvam"})
    assert total["recheck"] is None          # a total with no split is compared as a total
    assert client.get("/api/rechecks").json() == []


def test_a_mismatch_is_kept_marked_and_cleared_with_a_note(client, world):
    meeting = _start(world["phone"], world["bearers"])
    member = _member(client)
    turn, said = _turn(world, meeting, member, {"savings": 60, "transcript": "सौ रुपये बचत", "source": "browser",
                                                "alternatives": [{"text": "सौ रुपये बचत", "confidence": 910}]})
    assert said["recheck"] == "amounts_differ"
    assert client.get(f"/api/turns/{turn}").json()["recheck"] == "amounts_differ"

    [mark] = client.get("/api/rechecks").json()
    assert mark["turn_id"] == turn and mark["reason"] == "amounts_differ"
    assert mark["recorded"] == {"savings": 60, "repayment": 0, "fine": 0}      # her "haan" stands
    assert mark["heard"]["savings"] == 100 and mark["heard"]["result"] == "clear"
    assert mark["line"]["speak"]

    assert client.post(f"/api/turns/{turn}/recheck/clear", json={"note": "  "}).json()["error"]["code"] \
        == "recheck_note_needed"
    cleared = client.post(f"/api/turns/{turn}/recheck/clear", json={"note": "Kagaz par 60 hai, theek hai"})
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["note"] == "Kagaz par 60 hai, theek hai" and cleared.json()["cleared_at"]
    assert client.get("/api/rechecks").json() == []
    assert client.get(f"/api/turns/{turn}").json()["recheck"] is None
    again = client.post(f"/api/turns/{turn}/recheck/clear", json={"note": "phir se"})
    assert (again.status_code, again.json()["error"]["code"]) == (409, "recheck_none")


def test_words_the_server_cannot_read_are_marked_and_typed_amounts_are_not(client, world):
    meeting = _start(world["phone"], world["bearers"])
    member = _member(client)
    _, unread = _turn(world, meeting, member, {"savings": 100, "transcript": "कुछ नहीं", "source": "browser"})
    assert unread["recheck"] == "not_understood"
    _, typed = _turn(world, meeting, _other(client, member),
                     {"savings": 60, "transcript": "सौ रुपये बचत", "source": "keypad"})
    assert typed["recheck"] is None
    assert [m["reason"] for m in client.get("/api/rechecks").json()] == ["not_understood"]


def test_her_own_correction_before_haan_drops_the_mark_and_an_unfinished_turn_is_not_listed(client, world):
    meeting = _start(world["phone"], world["bearers"])
    member = _member(client)
    phone = world["phone"]
    turn, said = _turn(world, meeting, member, {"savings": 60, "transcript": "सौ रुपये बचत", "source": "browser"},
                       confirm=False)
    assert said["recheck"] == "amounts_differ"
    assert client.get("/api/rechecks").json() == []           # not confirmed yet: nothing to check
    [fixed] = phone.send(phone.event("turn.corrected", {"turn_id": turn, "field": "savings", "amount": 100},
                                     meeting))
    assert fixed["status"] == "accepted", fixed
    assert client.get(f"/api/turns/{turn}").json()["recheck"] is None
