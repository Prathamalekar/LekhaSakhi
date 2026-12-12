"""notify, part two: her choices said aloud and kept after "haan"; reminders at her hour, never in quiet
hours, one per need (a meeting, or an instalment due); and a voice note Twilio fetches with a one-off
token, spoken from the books in words."""

from __future__ import annotations

import json
from datetime import datetime, time, timedelta
from urllib.parse import urlparse

import pytest
from sqlmodel import select

from app.core.database import SYSTEM, make_engine, scoped_session
from app.core.settings import Settings
from app.core.time import now, zone
from app.identity.consent import record_consent
from app.meetings.schedule import next_planned
from app.models import Member
from app.notify import preferences as prefs
from app.notify.models import DUE, QUEUED, REMINDER, SENT, VOICE_NOTE, Message, Preference
from app.notify.service import deliver, plan_reminders, queue_receipt, queue_reminders, send_due
from app.routes.speech import get_speaker
from tests.helpers import member_ids
from tests.loans.test_loans_module import DUE as DUE_DAYS, _group, _loan_through_proposals, clock  # noqa: F401
from tests.notify.test_notify import TWILIO, FakeTwilio, make_client, messages, pay, start_meeting, wants_receipts

VOICE = dict(TWILIO, sarvam_api_key="sk-test", public_url="https://sakhi.example.in")


def at(day, hour: int) -> datetime:
    return datetime.combine(day, time(hour), tzinfo=zone())


class FakeSpeaker:
    name = "fake"

    def __init__(self):
        self.said = []

    def synthesize(self, text, speech_code, model, speaker, pace=1.0, codec="wav"):
        self.said.append((text, speech_code, codec))
        return b"ID3fake-mp3"


# ---- Hearing her choices -------------------------------------------------------------------------

@pytest.mark.parametrize("words, heard", [
    ("मुझे आवाज़ वाला संदेश चाहिए, शाम छह बजे", {"channel": VOICE_NOTE, "remind_hour": 18}),
    ("mujhe awaaz wala message chahiye subah aath baje", {"channel": VOICE_NOTE, "remind_hour": 8}),
    ("likh kar bhejo, marathi mein", {"channel": "whatsapp", "language": "mr"}),
    ("संदेश बंद करो", {"channel": "none"}),
    ("dopahar 2 baje", {"remind_hour": 14}),
    ("हिंदी में", {"language": "hi"}),
    ("हिंदी नहीं मराठी", {}),                      # two languages: unclear, so neither
    ("कल मिलते हैं", {}),
])
def test_her_words_become_choices_by_fixed_rules(words, heard):
    assert prefs.hear(words) == heard


def test_quiet_hours_are_nine_at_night_to_eight_in_the_morning():
    assert [h for h in range(24) if not prefs.quiet(h)] == list(range(8, 21))


# ---- Her choices over the API ------------------------------------------------------------------

def test_her_choices_are_read_back_and_count_only_after_haan(fresh_db):
    with make_client(fresh_db) as c:
        meena = member_ids(c)["Meena"]
        url = f"/api/members/{meena}/message-preferences"
        first = c.get(url).json()
        assert (first["id"], first["channel"], first["remind_hour"]) == (None, "whatsapp", 9)

        draft = c.post(url, json={"words": "आवाज़ वाला संदेश, शाम छह बजे"}).json()
        assert (draft["channel"], draft["remind_hour"], draft["status"]) == (VOICE_NOTE, 18, "draft")
        assert draft["lines"][0]["speak"] == "आपके संदेश: आवाज़ वाला संदेश, हिंदी में। याद दिलाने का समय शाम छह बजे।"
        assert draft["lines"][-1]["speak"] == "सही है?"
        assert c.get(url).json()["channel"] == "whatsapp"                     # not before her "haan"

        answer = f"/api/notify/preferences/{draft['id']}/answer"
        assert c.post(answer, json={"text": "pata nahi"}).json()["result"] == "unclear"
        assert c.post(answer, json={"text": "haan"}).json()["result"] == "kept"
        assert c.post(answer, json={"text": "haan"}).json()["result"] == "already"
        now_kept = c.get(url).json()
        assert (now_kept["id"], now_kept["channel"], now_kept["remind_hour"]) == (draft["id"], VOICE_NOTE, 18)

        no = c.post(url, json={"channel": "none"}).json()
        assert c.post(f"/api/notify/preferences/{no['id']}/answer", json={"text": "nahi"}).json()["result"] == "dropped"
        assert c.get(url).json()["channel"] == VOICE_NOTE                       # "na" keeps the old ones


@pytest.mark.parametrize("body, code", [
    ({"words": "kal milte hain"}, "preferences_unclear"),
    ({"words": "raat das baje"}, "quiet_hours"),
    ({"remind_hour": 7}, "quiet_hours"),
    ({"language": "ta"}, "language_unknown"),
])
def test_an_unclear_choice_or_a_quiet_hour_is_refused_aloud(fresh_db, body, code):
    with make_client(fresh_db) as c:
        r = c.post(f"/api/members/{member_ids(c)['Meena']}/message-preferences", json=body)
        assert r.status_code == 422 and r.json()["error"]["code"] == code


# ---- Reminders at her hour, never in quiet hours -------------------------------------------------

def _choose(s, member_id: str, **choice) -> None:
    member = s.get(Member, member_id)
    row = prefs.set_preferences(s, member, by="test", **choice)
    assert prefs.answer_preferences(s, row, "yes", "test") == "kept"


def test_a_meeting_reminder_waits_for_her_hour_and_never_goes_at_night(fresh_db):
    with make_client(fresh_db, **TWILIO) as c:
        engine, settings = c.app.state.engine, c.app.state.settings
        ids = member_ids(c)
        for name in ("Meena", "Rekha"):
            wants_receipts(c, ids[name])
        with scoped_session(engine, SYSTEM) as s:
            group_id = s.get(Member, ids["Meena"]).group_id
            meeting_day = next_planned(s, group_id, now().date())
            eve = meeting_day - timedelta(days=1)
            _choose(s, ids["Rekha"], remind_hour=18)
            assert plan_reminders(s, settings, group_id, at(eve, 6)) == 0           # quiet hours
            assert plan_reminders(s, settings, group_id, at(eve, 10)) == 1          # Meena at 9; Rekha waits
            assert plan_reminders(s, settings, group_id, at(eve, 18)) == 2          # Rekha's hour
            assert plan_reminders(s, settings, group_id, at(eve, 22)) == 0
            s.commit()
        rows = messages(engine)
        assert sorted((m.member_id, m.kind, m.ref) for m in rows) == sorted(
            (ids[n], REMINDER, meeting_day.isoformat()) for n in ("Meena", "Rekha"))   # one each, not three

        fake = FakeTwilio()
        with scoped_session(engine, SYSTEM) as s:
            assert send_due(s, settings, at(eve, 23), transport=fake.transport) == {}   # held for the morning
            assert send_due(s, settings, at(meeting_day, 7), transport=fake.transport) == {}
            assert send_due(s, settings, at(eve, 19), transport=fake.transport) == {SENT: 2}


def test_her_instalment_due_tomorrow_is_reminded_once_with_its_amount(fresh_db, clock):
    engine = make_engine(fresh_db)
    try:
        with scoped_session(engine, SYSTEM) as s:
            group_id, (asha, *_rest) = _group(s)
            loan = _loan_through_proposals(s, clock, group_id, asha, 12_000, 8)
            member = s.get(Member, asha)
            member.phones = json.dumps(["9876543210"])
            record_consent(s, member, ["whatsapp_receipts"], "haan", recorded_by="test")
            due_day = DUE_DAYS[0]
            meeting = next_planned(s, group_id, due_day - timedelta(days=1)) == due_day
            assert queue_reminders(s, group_id, due_day - timedelta(days=2)) == 0     # not tomorrow yet
            assert queue_reminders(s, group_id, due_day - timedelta(days=1)) == 1
            assert queue_reminders(s, group_id, due_day - timedelta(days=1)) == 1     # the same need, once
            (row,) = s.exec(select(Message).where(Message.member_id == asha)).all()
            assert (row.kind, row.ref) == (REMINDER if meeting else DUE, due_day.isoformat())
            fake = FakeTwilio()
            settings = Settings(**TWILIO)
            assert deliver(s, settings, row, due_day - timedelta(days=1), transport=fake.transport) == SENT
            body = fake.sent[0][2]["Body"]
            assert loan.id and "किस्त ₹" in body and ("ko aapki kisht ₹" in body or "Us din aapki kisht ₹" in body)
            row.status = QUEUED
            assert deliver(s, settings, row, due_day + timedelta(days=1), transport=fake.transport) == "late"
    finally:
        engine.dispose()


# ---- Voice notes -------------------------------------------------------------------------------

def test_a_voice_note_goes_as_audio_twilio_fetches_once_with_her_amounts_in_words(fresh_db):
    with make_client(fresh_db, **VOICE) as c:
        engine, settings = c.app.state.engine, c.app.state.settings
        speaker = FakeSpeaker()
        c.app.dependency_overrides[get_speaker] = lambda: speaker
        meena = member_ids(c)["Meena"]
        wants_receipts(c, meena)
        url = f"/api/members/{meena}/message-preferences"
        draft = c.post(url, json={"words": "awaaz wala sandesh"}).json()
        c.post(f"/api/notify/preferences/{draft['id']}/answer", json={"text": "haan"})
        meeting = start_meeting(c)
        c.put(f"/api/meetings/{meeting['id']}/attendance", json={"present_member_ids": [meena]})
        pay(c, meeting["id"], meena, savings=100)
        (queued,) = messages(engine)
        assert queued.channel == VOICE_NOTE

        fake = FakeTwilio()
        with scoped_session(engine, SYSTEM) as s:
            assert send_due(s, settings, at(queued.created_at.date(), 12), transport=fake.transport) == {SENT: 1}
        form = fake.sent[0][2]
        media = urlparse(form["MediaUrl"])
        assert (media.scheme, media.netloc) == ("https", "sakhi.example.in")
        assert media.path.startswith("/api/v1/notify/voice/") and media.path.endswith(".mp3")
        token = media.path.rsplit("/", 1)[1].removesuffix(".mp3")
        sent = messages(engine)[0]
        assert token not in sent.media_hash and len(sent.media_hash) == 64     # only its hash is kept
        assert "₹100" in form["Body"]                                          # the words come too

        audio = c.get(media.path, headers={"Authorization": ""})
        assert audio.status_code == 200 and audio.headers["content-type"] == "audio/mpeg"
        assert audio.content == b"ID3fake-mp3" and audio.headers["cache-control"] == "no-store"
        (said, code, codec), = speaker.said
        assert codec == "mp3" and code == "hi-IN" and "बचत सौ" in said and "₹" not in said and "100" not in said
        assert c.get("/api/v1/notify/voice/not-a-token.mp3").status_code == 404

        with scoped_session(engine, SYSTEM) as s:                   # two days on, the address is gone
            row = s.get(Message, sent.id)
            row.created_at = now() - timedelta(days=3)
            s.commit()
        assert c.get(media.path).status_code == 404


def test_without_a_public_address_or_a_voice_a_voice_note_is_not_set(fresh_db):
    with make_client(fresh_db, **TWILIO) as c:
        engine, settings = c.app.state.engine, c.app.state.settings
        meena = member_ids(c)["Meena"]
        wants_receipts(c, meena)
        with scoped_session(engine, SYSTEM) as s:
            _choose(s, meena, channel=VOICE_NOTE)
            message = queue_receipt(s, s.get(Member, meena), "entry-1", by="test")
            assert message is not None and message.channel == VOICE_NOTE
            assert deliver(s, settings, message, now().date()) == "not_set"
        assert c.get("/api/config").json()["providers"]["voice_notes"]["active"] == "none"


def test_no_messages_means_none_are_queued(fresh_db):
    with make_client(fresh_db, **TWILIO) as c:
        engine = c.app.state.engine
        meena = member_ids(c)["Meena"]
        wants_receipts(c, meena)
        with scoped_session(engine, SYSTEM) as s:
            _choose(s, meena, channel="none")
            assert queue_receipt(s, s.get(Member, meena), "entry-1", by="test") is None
            assert s.exec(select(Preference)).first() is not None
