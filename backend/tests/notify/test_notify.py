"""notify: her WhatsApp receipt after "haan" (with her consent), reminders the day before a meeting,
and her balance by phone call, all through a fake Twilio."""

from __future__ import annotations

import base64
from datetime import date, datetime, time, timedelta
from urllib.parse import parse_qs

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlmodel import select

from app.core.database import SYSTEM, scoped_session
from app.core.settings import Settings
from app.core.time import zone
from app.main import create_app
from app.meetings.schedule import next_planned
from app.notify.models import FAILED, LATE, NOT_SET, QUEUED, REMINDER, SENT, Message
from app.notify.service import deliver, queue_reminders, send_due
from app.registry.models import Group
from app.notify.twilio import e164, place_call, send_whatsapp, twiml
from app.voice.providers.base import ProviderError
from tests.helpers import member_ids, start_meeting

TWILIO = dict(twilio_account_sid="ACtest", twilio_auth_token="secret-token",
              twilio_whatsapp_from="whatsapp:+14155238886", twilio_call_from="+15005550006")


class FakeTwilio:
    """Records each request; answers with a SID, or with the status it is told to."""

    def __init__(self, status: int = 201, code: int | None = None):
        self.status, self.code, self.sent = status, code, []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        form = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
        self.sent.append((request.url.path, request.headers["authorization"], form))
        if self.status >= 300:
            return httpx.Response(self.status, json={"message": "no", **({"code": self.code} if self.code else {})})
        return httpx.Response(self.status, json={"sid": f"SM{len(self.sent)}"})

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self)


def noon(day: date) -> datetime:
    """Midday in India: outside quiet hours, whenever the test runs."""
    return datetime.combine(day, time(12), tzinfo=zone())


def make_client(fresh_db, **extra):
    return TestClient(create_app(Settings(database_url=fresh_db, dev_sign_in=True, seed_on_start=True, **extra)))


@pytest.fixture
def c(fresh_db):
    with make_client(fresh_db, **TWILIO) as client:
        yield client


def wants_receipts(client, member_id: str, phone: str = "98765 43210") -> None:
    notice = client.get("/api/consent-notice").json()["version"]
    r = client.post(f"/api/members/{member_id}/consents",
                    json={"purposes": ["whatsapp_receipts"], "said": "haan", "notice_version": notice})
    assert r.status_code == 200, r.text
    assert client.patch(f"/api/members/{member_id}/profile", json={"phones": [phone.replace(" ", "")]}).status_code == 200


def pay(client, meeting_id: str, member_id: str, **amounts) -> None:
    tx = client.post("/api/transactions", json={"meeting_id": meeting_id, "member_id": member_id, **amounts}).json()
    assert client.post(f"/api/transactions/{tx['id']}/confirm").status_code == 200


def messages(engine) -> list[Message]:
    with scoped_session(engine, SYSTEM) as s:
        return list(s.exec(select(Message).order_by(Message.created_at)).all())


# ---- Twilio's API ------------------------------------------------------------------------------

def test_an_indian_mobile_becomes_e164_and_anything_else_is_refused():
    assert [e164(p) for p in ("9876543210", "+91 98765 43210", "09876543210", "919876543210")] == ["+919876543210"] * 4
    assert [e164(p) for p in ("12345", "5876543210", "", "+1 415 555 0100")] == [None] * 4


def test_the_call_script_says_her_sentence_twice_in_a_hindi_voice_and_escapes_it():
    script = twiml("बचत <सौ> & बस")
    assert script.count('<Say language="hi-IN"') == 2 and "&lt;सौ&gt; &amp; बस" in script
    assert script.startswith("<Response>") and '<Pause length="1"/>' in script


def test_whatsapp_and_calls_post_to_the_account_with_basic_auth():
    fake, settings = FakeTwilio(), Settings(**TWILIO)
    assert send_whatsapp(settings, "+919876543210", "namaste", transport=fake.transport) == "SM1"
    assert place_call(settings, "+919876543210", "<Response/>", transport=fake.transport) == "SM2"
    (msg_path, auth, msg), (call_path, _, call) = fake.sent
    assert msg_path == "/2010-04-01/Accounts/ACtest/Messages.json"
    assert auth == "Basic " + base64.b64encode(b"ACtest:secret-token").decode()
    assert msg == {"From": "whatsapp:+14155238886", "To": "whatsapp:+919876543210", "Body": "namaste"}
    assert call_path.endswith("/Calls.json") and call == {"From": "+15005550006", "To": "+919876543210",
                                                          "Twiml": "<Response/>"}


def test_a_refused_key_becomes_a_provider_error_without_the_key():
    with pytest.raises(ProviderError) as caught:
        send_whatsapp(Settings(**TWILIO), "+919876543210", "x", transport=FakeTwilio(401).transport)
    assert caught.value.kind == "rejected" and "secret-token" not in str(caught.value)


# ---- Receipts ----------------------------------------------------------------------------------

def test_her_haan_queues_one_receipt_and_the_worker_sends_her_amounts_without_her_name(c):
    engine, settings = c.app.state.engine, c.app.state.settings
    ids = member_ids(c)
    wants_receipts(c, ids["Meena"])
    meeting = start_meeting(c)
    c.put(f"/api/meetings/{meeting['id']}/attendance", json={"present_member_ids": [ids["Meena"], ids["Rekha"]]})
    pay(c, meeting["id"], ids["Meena"], savings=100, repayment=150)
    pay(c, meeting["id"], ids["Rekha"], savings=100)                 # no consent: no receipt
    queued = messages(engine)
    assert [(m.member_id, m.kind, m.status) for m in queued] == [(ids["Meena"], "receipt", QUEUED)]

    fake = FakeTwilio()
    with scoped_session(engine, SYSTEM) as s:
        assert send_due(s, settings, noon(queued[0].created_at.date()), transport=fake.transport) == {SENT: 1}
    (_, _, form), = fake.sent
    assert form["To"] == "whatsapp:+919876543210"
    assert form["Body"] == ("लेखा सखी: आज की बैठक में आपका बचत ₹100, किस्त ₹150 जमा हुआ। कुल ₹250।\n"
                            "Lekha Sakhi: aaj ki baithak mein aapka bachat ₹100, kisht ₹150 jama hua. Kul ₹250.")
    assert "Meena" not in form["Body"]
    sent = messages(engine)[0]
    assert (sent.status, sent.provider_id, sent.attempts) == (SENT, "SM1", 1) and sent.sent_at is not None
    with scoped_session(engine, SYSTEM) as s:                       # sent once: nothing left to send
        assert send_due(s, settings, noon(sent.created_at.date()), transport=fake.transport) == {}
    log = c.get("/api/messages").json()
    assert [(m["kind"], m["status"]) for m in log] == [("receipt", "sent")] and "body" not in log[0]


def test_without_twilio_keys_a_receipt_is_marked_not_set(fresh_db):
    with make_client(fresh_db) as c:
        engine, settings = c.app.state.engine, c.app.state.settings
        meena = member_ids(c)["Meena"]
        wants_receipts(c, meena)
        meeting = start_meeting(c)
        c.put(f"/api/meetings/{meeting['id']}/attendance", json={"present_member_ids": [meena]})
        pay(c, meeting["id"], meena, savings=100)
        with scoped_session(engine, SYSTEM) as s:
            assert send_due(s, settings, noon(messages(engine)[0].created_at.date())) == {NOT_SET: 1}


def test_a_passing_failure_is_tried_again_and_a_refused_number_is_not(c):
    engine, settings = c.app.state.engine, c.app.state.settings
    ids = member_ids(c)
    for name in ("Meena", "Rekha"):
        wants_receipts(c, ids[name])
    meeting = start_meeting(c)
    c.put(f"/api/meetings/{meeting['id']}/attendance", json={"present_member_ids": [ids["Meena"], ids["Rekha"]]})
    pay(c, meeting["id"], ids["Meena"], savings=100)
    pay(c, meeting["id"], ids["Rekha"], savings=100)
    day = messages(engine)[0].created_at.date()
    with scoped_session(engine, SYSTEM) as s:
        meena, rekha = s.exec(select(Message).order_by(Message.created_at)).all()
        assert deliver(s, settings, meena, day, transport=FakeTwilio(503).transport) == QUEUED
        assert deliver(s, settings, rekha, day, transport=FakeTwilio(400).transport) == FAILED
        for _ in range(2):
            deliver(s, settings, meena, day, transport=FakeTwilio(503).transport)
        assert (meena.status, meena.attempts, meena.error) == (FAILED, 3, "server")
        assert rekha.error == "invalid"
        rekha.status = QUEUED                              # sent again: Twilio's own number is kept, not its words
        assert deliver(s, settings, rekha, day, transport=FakeTwilio(400, code=63007).transport) == FAILED
        assert rekha.error == "invalid:63007"


def test_numbers_pasted_with_spaces_still_go():
    """Twilio's console shows "+1 737 250 8034": the spaces never reach Twilio."""
    from app.notify.twilio import place_call, send_whatsapp
    fake = FakeTwilio()
    spaced = Settings(**{**TWILIO, "twilio_whatsapp_from": "whatsapp:+1 415 523 8886", "twilio_call_from": "+1 (737) 250-8034"})
    send_whatsapp(spaced, "+919876543210", "hi", transport=fake.transport)
    place_call(spaced, "+919876543210", "<Response/>", transport=fake.transport)
    assert [form["From"] for _, _, form in fake.sent] == ["whatsapp:+14155238886", "+17372508034"]


# ---- Reminders ---------------------------------------------------------------------------------

def test_a_reminder_goes_the_day_before_a_planned_meeting_and_never_late(c):
    engine, settings = c.app.state.engine, c.app.state.settings
    ids = member_ids(c)
    wants_receipts(c, ids["Meena"])
    with scoped_session(engine, SYSTEM) as s:
        group_id = s.exec(select(Group.id).where(Group.kind == "shg")).first()
        meeting_day = next_planned(s, group_id, date(2026, 12, 1))
        assert meeting_day is not None
        assert queue_reminders(s, group_id, meeting_day - timedelta(days=2)) == 0     # not tomorrow yet
        assert queue_reminders(s, group_id, meeting_day - timedelta(days=1)) == 1
        assert queue_reminders(s, group_id, meeting_day - timedelta(days=1)) == 1     # the same one, not twice
        s.commit()
    (reminder,) = messages(engine)
    assert (reminder.kind, reminder.ref) == (REMINDER, meeting_day.isoformat())
    fake = FakeTwilio()
    with scoped_session(engine, SYSTEM) as s:
        row = s.get(Message, reminder.id)
        assert deliver(s, settings, row, meeting_day + timedelta(days=1), transport=fake.transport) == LATE
        row.status = QUEUED
        assert deliver(s, settings, row, meeting_day - timedelta(days=1), transport=fake.transport) == SENT
    body = fake.sent[0][2]["Body"]
    assert body.startswith("लेखा सखी: कल ") and "ki baithak hai" in body


# ---- Her balance by phone call -----------------------------------------------------------------

def test_her_phone_rings_with_her_balance_in_hindi(c):
    meena = member_ids(c)["Meena"]
    assert c.post(f"/api/members/{meena}/balance-call").json()["error"]["code"] == "no_phone"
    c.patch(f"/api/members/{meena}/profile", json={"phones": ["9876543210"]})
    fake = FakeTwilio()
    c.app.state.notify_transport = fake.transport
    r = c.post(f"/api/members/{meena}/balance-call")
    assert r.status_code == 200, r.text
    assert r.json() == {"status": "sent", "line": {"speak": "आपके फ़ोन पर कॉल आ रही है।",
                                                   "show": "Aapke phone par call aa rahi hai."}}
    (path, _, form), = fake.sent
    assert path.endswith("/Calls.json") and form["To"] == "+919876543210"
    assert "आपकी कुल बचत" in form["Twiml"] and "Meena" not in form["Twiml"]
    c.app.state.notify_transport = FakeTwilio(400).transport
    refused = c.post(f"/api/members/{meena}/balance-call")
    assert (refused.status_code, refused.json()["error"]["code"]) == (502, "call_failed")
    assert [m["status"] for m in c.get("/api/messages").json()] == ["failed", "sent"]


def test_without_twilio_the_call_says_the_service_is_not_on(fresh_db):
    with make_client(fresh_db) as c:
        meena = member_ids(c)["Meena"]
        c.patch(f"/api/members/{meena}/profile", json={"phones": ["9876543210"]})
        r = c.post(f"/api/members/{meena}/balance-call")
        assert (r.status_code, r.json()["error"]["code"]) == (503, "calls_not_set")
