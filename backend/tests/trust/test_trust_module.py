"""The trust module's functions through the API and directly: odd patterns flagged once and cleared
by a person, disputes settled in a meeting, her data rights (erasure only after she has left and
two office bearers sign), the daily fingerprint sent to the public log, and incidents."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlmodel import select

from app.core.database import SYSTEM, scoped_session
from app.core.settings import Settings
from app.core.time import now, today
from app.identity.models import Device, PersonRecord
from app.main import create_app
from app.sync.models import DeviceEvent
from app.trust import anchor
from app.trust.anomaly import SILENT_DAYS, scan_sync_health
from app.trust.incident import close_incident, incident_report, main as incident_main, mark_step, open_incident
from app.trust.models import FingerprintPublication
from tests.helpers import WITH_CONSENT, Bearers, member_ids, start_meeting


@pytest.fixture
def c(fresh_db):
    with TestClient(create_app(Settings(database_url=fresh_db, dev_sign_in=True, seed_on_start=True))) as client:
        client.bearers = Bearers(client)          # Sunita, Kamla and Rekha
        client.ids = member_ids(client)
        client.group_id = client.get("/api/group").json()["id"]
        yield client


def error(r) -> str:
    return r.json()["error"]["code"]


def pay(c, meeting_id: str, name: str, paid_by: str | None = None, **amounts) -> dict:
    body = {"member_id": c.ids[name]} | ({"paid_by_member_id": c.ids[paid_by]} if paid_by else {})
    t = c.post(f"/api/meetings/{meeting_id}/turns", json=body).json()
    assert c.post(f"/api/turns/{t['id']}/record", json=amounts).status_code == 200
    assert c.post(f"/api/turns/{t['id']}/confirm", json={"said": "haan"}).status_code == 200
    return t


def count_cash(c, meeting_id: str, off_by: int = 0, reason: str = "") -> None:
    expected = c.get(f"/api/meetings/{meeting_id}/summary").json()["expected_cash"]
    r = c.post(f"/api/meetings/{meeting_id}/cash-count", json={"counted": expected + off_by, "reason": reason})
    assert r.status_code == 200 and r.json()["closed"], r.text


def scan(c) -> dict[str, list[dict]]:
    r = c.post("/api/trust/scan", json={})
    assert r.status_code == 200, r.text
    out: dict[str, list[dict]] = {}
    for f in r.json():
        out.setdefault(f["rule"], []).append(f)
    return out


def her_entry(c, name: str) -> str:
    return next(e["id"] for e in c.get("/api/ledger/entries").json()
                if e["member_id"] == c.ids[name] and e["kind"] == "turn")


# ---- scan_anomalies ----------------------------------------------------------------------------

def test_a_cash_gap_and_money_for_an_absent_member_are_flagged_once_and_cleared_by_a_person(c):
    m = start_meeting(c, c.bearers)["id"]
    marks = c.post(f"/api/meetings/{m}/attendance/marks", json={"marks": [
        {"member_id": c.ids["Anita"], "present": False, "reason": "mayke gayi"}]})
    assert marks.status_code == 200, marks.text
    pay(c, m, "Anita", paid_by="Meena", savings=100)        # absent, and Meena brought it: fine
    pay(c, m, "Kiran", savings=100)
    # The app refuses money for an absent member, and refuses to mark absent a member who paid; the
    # scan catches what got past the app: here, the register changed in the database by hand.
    engine = create_engine(c.app.state.settings.database_url)
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO attendance (meeting_id, member_id, present, late, reason) "
                          "VALUES (:m, :k, false, false, '') ON CONFLICT (meeting_id, member_id) "
                          "DO UPDATE SET present = false"), {"m": m, "k": c.ids["Kiran"]})
    engine.dispose()
    count_cash(c, m, off_by=-50, reason="ek note kam")

    found = scan(c)
    assert set(found) == {"cash_gap", "absent_paid"}
    gap = found["cash_gap"][0]
    assert (gap["detail"]["difference"], gap["detail"]["reason_given"]) == (-50, True)
    assert "पचास रुपये कम" in gap["line"]["speak"] and gap["line"]["show"].endswith("₹50 kam thi.")
    assert [f["member_id"] for f in found["absent_paid"]] == [c.ids["Kiran"]]
    assert "किरण" in found["absent_paid"][0]["line"]["speak"]
    assert "Kiran" not in json.dumps([f["detail"] for f in found["absent_paid"]])     # no names kept

    assert len(scan(c)["cash_gap"]) == 1                     # scanning again raises nothing new
    silent = c.post(f"/api/trust/flags/{gap['id']}/clear", json={"note": "  "})
    assert silent.status_code == 422 and error(silent) == "note_needed"
    cleared = c.post(f"/api/trust/flags/{gap['id']}/clear", json={"note": "Treasurer ne note dhoond liya"}).json()
    assert (cleared["status"], cleared["note"]) == ("cleared", "Treasurer ne note dhoond liya")
    assert "cash_gap" not in scan(c)                         # a cleared flag stays cleared
    assert [f["rule"] for f in c.get("/api/trust/flags").json()] == ["absent_paid"]
    assert {f["rule"] for f in c.get("/api/trust/flags", params={"status": "all"}).json()} == {"cash_gap", "absent_paid"}
    again = c.post(f"/api/trust/flags/{gap['id']}/clear", json={"note": "phir se"})
    assert again.status_code == 409 and error(again) == "flag_cleared"


def test_a_long_run_of_one_same_amount_is_flagged_but_everyone_paying_the_savings_is_not(c):
    m = start_meeting(c, c.bearers)["id"]
    for name in ("Meena", "Kiran", "Pushpa", "Anita", "Savitri", "Gita"):
        pay(c, m, name, savings=100)        # the bylaws' compulsory savings: normal
    assert "same_amounts" not in scan(c)
    for name in ("Lalita", "Meena", "Kiran", "Pushpa", "Anita", "Savitri"):
        pay(c, m, name, savings=150)
    run = scan(c)["same_amounts"][0]
    assert (run["detail"]["count"], run["detail"]["amount"]) == (6, 150)
    assert "लगातार छह दीदियों" in run["line"]["speak"]


def test_many_corrections_in_one_meeting_are_flagged(c):
    m = start_meeting(c, c.bearers)["id"]
    for name in ("Meena", "Kiran", "Pushpa"):
        t = pay(c, m, name, savings=100)
        p = c.post(f"/api/turns/{t['id']}/correct",
                   json={"field": "savings", "amount": 200, "reason": "galat sun liya"}).json()["proposal"]
        assert c.bearers.approve(p["id"], "president", "secretary")["status"] == "executed"
    flag = scan(c)["many_corrections"][0]
    assert flag["detail"]["count"] == 3 and "तीन एंट्री" in flag["line"]["speak"]


def test_a_loan_to_an_office_bearer_above_the_bylaw_limit_is_flagged(c):
    start_meeting(c, c.bearers)
    asked = c.post("/api/assistant/ask", json={"question": "सुनीता को दो सौ का लोन दो"}).json()
    loan = asked["pending_action"]["id"]
    c.post(f"/api/assistant/actions/{loan}/answer", json={"decision": "yes"})
    assert c.bearers.approve(loan, "secretary", "treasurer")["status"] == "executed"
    assert "office_bearer_loan" not in scan(c)              # no limit set yet: ₹200 is not large
    r = c.post(f"/api/groups/{c.group_id}/bylaws", json={
        "rules": {"compulsory_savings": 100, "loan_interest_percent_per_month": 1, "max_loan": 100},
        "effective_from": "2026-01-01", "resolution": "Baithak mein tay hua"})
    assert r.status_code == 200, r.text
    flag = scan(c)["office_bearer_loan"][0]
    assert flag["member_id"] == c.ids["Sunita"]
    assert flag["detail"] == {"amount": 200, "limit": 100, "role": "president"}


def test_the_sync_health_check_flags_refused_events_and_a_silent_group_phone(c):
    engine = c.app.state.engine
    with scoped_session(engine, SYSTEM) as s:
        person = PersonRecord(name="Phone")
        s.add(person)
        s.flush()
        phone = Device(person_id=person.id, kind="group_phone", group_id=c.group_id, public_key="x",
                       app_version="1", bound_by="test")
        s.add(phone)
        s.flush()
        old = now() - timedelta(days=SILENT_DAYS + 5)
        for seq, (status, at) in enumerate((("accepted", old), ("refused", old)), start=1):
            s.add(DeviceEvent(id=f"01JTESTEVENT0000000000000{seq}", device_id=phone.id, person_id=person.id,
                              group_id=c.group_id, seq=seq, prev_hash="0", type="turn.recorded", at=at, hash="h",
                              envelope="{}", received_at=at, status=status, result="{}"))
        s.commit()
        flags = scan_sync_health(s, c.group_id)
        assert [f.rule for f in flags] == ["phone_silent"]               # the refusal is older than a week
        recent = now() - timedelta(days=1)
        s.add(DeviceEvent(id="01JTESTEVENT00000000000003", device_id=phone.id, person_id=person.id,
                          group_id=c.group_id, seq=3, prev_hash="h", type="turn.recorded", at=recent, hash="h3",
                          envelope="{}", received_at=recent, status="refused", code="lock", result="{}"))
        s.commit()
        assert sorted(f.rule for f in scan_sync_health(s, c.group_id)) == ["phone_refused"]   # heard from again
        s.commit()
    shown = {f["rule"]: f for f in c.get("/api/trust/flags").json()}
    assert shown["phone_refused"]["line"]["speak"].startswith("समूह के एक फ़ोन की एक एंट्री")
    assert "phone_silent" in shown


# ---- open_dispute, resolve_dispute -------------------------------------------------------------

def test_a_dispute_is_settled_in_a_meeting_by_an_explanation_or_a_correction(c):
    m = start_meeting(c, c.bearers)["id"]
    pay(c, m, "Anita", savings=100)
    pay(c, m, "Meena", savings=100)
    anita = c.ids["Anita"]

    wrong = c.post(f"/api/members/{anita}/disputes", json={"said": "maine 200 diye", "entry_id": her_entry(c, "Meena")})
    assert wrong.status_code == 409 and error(wrong) == "not_her_entry"
    assert error(c.post(f"/api/members/{anita}/disputes", json={"said": "  "})) == "words_needed"
    first = c.post(f"/api/members/{anita}/disputes", json={"said": "maine 200 diye the",
                                                           "entry_id": her_entry(c, "Anita")}).json()
    assert first["dispute"]["status"] == "open" and first["line"]["speak"].startswith("अनीता जी की शिकायत दर्ज")
    vague = c.post(f"/api/members/{anita}/disputes", json={"said": "bachat kam lag rahi hai"}).json()["dispute"]

    no_entry = c.post(f"/api/disputes/{vague['id']}/resolve", json={"decision": "correct", "said": "sahi hai"})
    assert no_entry.status_code == 422 and error(no_entry) == "entry_needed"
    told = c.post(f"/api/disputes/{vague['id']}/resolve",
                  json={"decision": "explain", "said": "pichhle mahine ki bachat alag likhi hai"}).json()
    assert told["dispute"]["status"] == "explained"
    assert "pichhle mahine ki bachat alag likhi hai" in told["line"]["speak"]

    fixing = c.post(f"/api/disputes/{first['dispute']['id']}/resolve",
                    json={"decision": "correct", "said": "Anita sahi hain"}).json()
    assert fixing["dispute"]["status"] == "correcting" and fixing["proposal"]["kind"] == "correction"
    assert c.post(f"/api/proposals/{fixing['proposal']['id']}/cancel", json={"reason": "galat entry"}).status_code == 200
    reopened = c.get("/api/disputes", params={"member_id": anita, "open_only": True}).json()
    assert [d["id"] for d in reopened] == [first["dispute"]["id"]] and reopened[0]["status"] == "open"

    fixing = c.post(f"/api/disputes/{first['dispute']['id']}/resolve",
                    json={"decision": "correct", "said": "Anita sahi hain"}).json()
    assert c.bearers.approve(fixing["proposal"]["id"], "president", "secretary")["status"] == "executed"
    assert {d["id"]: d["status"] for d in c.get("/api/disputes").json()}[first["dispute"]["id"]] == "corrected"
    settled = c.post(f"/api/disputes/{first['dispute']['id']}/resolve", json={"decision": "explain", "said": "x"})
    assert settled.status_code == 409 and error(settled) == "dispute_settled"


def test_a_dispute_is_not_settled_outside_a_meeting(c):
    m = start_meeting(c, c.bearers)["id"]
    pay(c, m, "Anita", savings=100)
    d = c.post(f"/api/members/{c.ids['Anita']}/disputes", json={"said": "galat hai"}).json()["dispute"]
    count_cash(c, m)
    r = c.post(f"/api/disputes/{d['id']}/resolve", json={"decision": "explain", "said": "sahi hai"})
    assert r.status_code == 409 and error(r) == "needs_meeting"


# ---- data_request ------------------------------------------------------------------------------

def ask(c, member_id: str, kind: str, said: str = "haan", **extra):
    return c.post(f"/api/members/{member_id}/data-requests", json={"kind": kind, "said": said, **extra})


def test_she_sees_everything_kept_about_her_and_corrects_it_after_her_haan(c):
    anita = c.ids["Anita"]
    seen = ask(c, anita, "access", "meri jaankari batao").json()
    assert seen["request"]["status"] == "done" and seen["line"]["speak"].startswith("अनीता जी, आपके बारे में")
    assert seen["data"]["profile"]["name_roman"] == "Anita" and seen["data"]["savings"]
    assert {c["purpose"] for c in seen["data"]["consents"]} >= {"keep_records"}

    no = ask(c, anita, "correction", "nahi", changes={"relation_name": "Ramesh"})
    assert no.status_code == 422 and error(no) == "not_yes"
    bad = ask(c, anita, "correction", changes={"kyc_id_number": "1234"})
    assert bad.status_code == 422 and error(bad) == "fields_not_allowed"
    fixed = ask(c, anita, "correction", changes={"relation_name": "Ramesh", "relation_type": "husband"}).json()
    assert fixed["request"]["detail"] == {"fields": ["relation_name", "relation_type"]}     # never the values
    nominee = ask(c, anita, "nominee", changes={"nominee_name": "Pooja", "nominee_relation": "daughter"}).json()
    assert nominee["line"]["speak"] == "अनीता जी के नॉमिनी अब Pooja हैं।"
    profile = c.get(f"/api/members/{anita}/profile").json()
    assert (profile["relation_name"], profile["nominee_name"]) == ("Ramesh", "Pooja")
    assert [r["kind"] for r in c.get(f"/api/members/{anita}/data-requests").json()] == ["nominee", "correction", "access"]


def test_erasure_waits_until_she_has_left_and_two_office_bearers_sign(c):
    assert error(ask(c, c.ids["Anita"], "erasure")) == "erasure_not_yet"          # active, with savings
    r = c.post("/api/members", json={"name_roman": "Phoolmati", "aliases": ["फूलमती"], **WITH_CONSENT})
    assert r.status_code == 200, r.text
    her = r.json()["id"]
    assert c.patch(f"/api/members/{her}/profile", json={"phones": ["9876543210"]}).status_code == 200
    person = c.post("/api/people", json={"name": "Phoolmati", "phone": "9876543210"}).json()["id"]   # her own phone
    assert c.post(f"/api/people/{person}/roles", json={"role": "member", "member_id": her}).status_code == 200
    assert error(ask(c, her, "erasure")) == "erasure_not_yet"                       # still a member
    left = c.post(f"/api/members/{her}/status", json={"status": "left", "reason": "shaadi ke baad gaon chhoda"})
    assert left.status_code == 200, left.text

    asked = ask(c, her, "erasure").json()
    assert (asked["request"]["status"], asked["proposal"]["kind"]) == ("waiting", "data_erasure")
    assert asked["proposal"]["required_count"] == 2 and "हमेशा के लिए मिटाई" in asked["proposal"]["read_back"]["speak"]
    assert error(ask(c, her, "erasure")) == "erasure_waiting"
    assert c.bearers.approve(asked["proposal"]["id"], "president", "secretary")["status"] == "executed"

    profile = c.get(f"/api/members/{her}/profile").json()
    assert profile["name_roman"].startswith("Erased member") and profile["name_devanagari"] == "हटाया गया सदस्य"
    assert profile["phones"] == [] and profile["status"] == "left"
    done = c.get(f"/api/members/{her}/data-requests").json()[0]
    assert done["status"] == "done" and "profile" in done["detail"]["erased"]
    assert error(ask(c, her, "access", "batao")) == "member_erased"
    with scoped_session(c.app.state.engine, SYSTEM) as s:
        kept = s.get(PersonRecord, person)
        assert (kept.name, kept.phone) == ("Erased", None)          # she was only this member
    assert c.get("/api/books/check").json()["ok"] is True


# ---- publish_daily_fingerprint -----------------------------------------------------------------

def test_the_daily_root_goes_to_the_public_log_once_and_a_failure_is_tried_again(c):
    engine, yesterday = c.app.state.engine, today() - timedelta(days=1)
    sent: list[tuple[str, dict]] = []

    def log(url: str, body: dict) -> str:
        sent.append((url, body))
        return "entry-7"

    def down(url: str, body: dict) -> str:
        raise httpx.ConnectError("no route")

    unset = Settings(database_url="x")
    configured = Settings(database_url="x", fingerprint_log_url="https://log.example/roots")
    with scoped_session(engine, SYSTEM) as s:
        first = anchor.publish_daily_fingerprint(s, yesterday, unset, today=today())
        assert (first.status, first.matches) == ("not_set", True)
        assert anchor.publish_daily_fingerprint(s, yesterday, configured, today=today(), send=down).status == "failed"
        done = anchor.publish_daily_fingerprint(s, yesterday, configured, today=today(), send=log)
        assert (done.status, done.receipt) == ("sent", "entry-7")
        assert sent == [("https://log.example/roots", {"day": yesterday.isoformat(), "root": done.root,
                                                       "seal_count": 0})]
        assert anchor.publish_daily_fingerprint(s, yesterday, configured, today=today(), send=log).status == "sent"
        assert len(sent) == 1                                          # sent once
        caught_up = anchor.publish_due(s, configured, today=today(), send=log)
        assert len(caught_up) == anchor.CATCH_UP_DAYS - 1 and len(sent) == anchor.CATCH_UP_DAYS
        tries = s.exec(select(FingerprintPublication).where(FingerprintPublication.day == yesterday)).all()
        assert [t.status for t in sorted(tries, key=lambda t: t.attempted_at)] == ["not_set", "failed", "sent"]
        s.commit()
    roots = c.get("/api/trust/fingerprints").json()
    assert roots[0]["day"] == yesterday.isoformat() and roots[0]["published"] is True
    assert roots[0]["receipt"] == "entry-7"


# ---- incident ----------------------------------------------------------------------------------

def test_an_incident_shows_its_deadlines_and_closes_only_when_every_step_is_done(c):
    noticed = datetime(2026, 12, 10, 9, 0, tzinfo=timezone.utc)
    with scoped_session(c.app.state.engine, SYSTEM) as s:
        row = open_incident(s, kind="breach", summary="A backup file was readable from outside",
                            personal_data=True, opened_by="operator:test", detected_at=noticed,
                            groups=[c.group_id], members_affected=10)
        report = incident_report(s, row.id, at=noticed + timedelta(hours=7))
        steps = {st.key: st for st in report.steps}
        assert list(steps) == ["contain", "cert_in", "board_intimation", "members", "board_report", "review"]
        assert steps["cert_in"].overdue and steps["cert_in"].due_at == noticed + timedelta(hours=6)
        assert not steps["board_report"].overdue
        assert report.board and "members affected: 10" in report.cert_in
        assert report.member_notice and "पिन, ओटीपी" in report.member_notice.speak
        with pytest.raises(Exception, match="Saare kadam|steps"):
            close_incident(s, row.id)
        for st in steps:
            mark_step(s, row.id, st, by="operator:test", note="done")
        assert close_incident(s, row.id).status == "closed"
        quiet = open_incident(s, kind="outage", summary="Server down for an hour", personal_data=False,
                              opened_by="operator:test")
        assert [st.key for st in incident_report(s, quiet.id).steps] == ["contain", "cert_in", "review"]
        s.commit()


def test_the_operator_command_opens_and_lists_incidents(c, monkeypatch, capsys):
    from app.core import settings as settings_module

    monkeypatch.setattr(settings_module, "get_settings", lambda: c.app.state.settings)
    assert incident_main(["open", "--kind", "loss", "--summary", "A tablet was lost"]) == 0
    assert "[open] cert_in" in capsys.readouterr().out
    assert incident_main(["list"]) == 0
    assert "A tablet was lost" in capsys.readouterr().out
    assert incident_main(["done", "01JZZZZZZZZZZZZZZZZZZZZZZZ", "contain"]) == 2
