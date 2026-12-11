"""The worker: each job runs once per slot however many workers run, a failing job is recorded and
never stops the others, and the real schedule's jobs run against a real group."""

from __future__ import annotations

import json
from datetime import datetime, time, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlmodel import select

from app.core.database import SYSTEM, scoped_session
from app.core.settings import Settings
from app.jobs.__main__ import main as jobs_main
from app.jobs.models import JobRun
from app.jobs.schedule import Job, schedule, slot_of
from app.jobs.worker import claim, database_ready, run_due, run_now
from app.main import create_app
from app.trust.models import TrustFlag

IST = "Asia/Kolkata"


@pytest.fixture
def c(fresh_db):
    with TestClient(create_app(Settings(database_url=fresh_db, dev_sign_in=True, seed_on_start=True))) as client:
        yield client


def runs(engine) -> list[JobRun]:
    with scoped_session(engine, SYSTEM) as s:
        return list(s.exec(select(JobRun).order_by(JobRun.started_at)).all())


def test_a_slot_is_the_last_time_the_job_fell_due():
    every = Job("x", lambda *_: {}, every=timedelta(minutes=5))
    at = datetime(2026, 12, 11, 10, 7, 30, tzinfo=timezone.utc)
    assert slot_of(every, at, IST) == datetime(2026, 12, 11, 10, 5, tzinfo=timezone.utc)
    nightly = Job("y", lambda *_: {}, daily_at=time(1, 30))
    # 01:00 in India is before 01:30: the last slot was the night before (20:00 UTC = 01:30 India).
    assert slot_of(nightly, datetime(2026, 12, 10, 19, 30, tzinfo=timezone.utc), IST) == \
        datetime(2026, 12, 9, 20, 0, tzinfo=timezone.utc)
    assert slot_of(nightly, datetime(2026, 12, 10, 21, 0, tzinfo=timezone.utc), IST) == \
        datetime(2026, 12, 10, 20, 0, tzinfo=timezone.utc)


def test_each_slot_runs_once_and_a_failing_job_never_stops_the_others(c):
    engine, settings = c.app.state.engine, c.app.state.settings
    calls: list[str] = []

    def good(engine, settings, at):
        calls.append("good")
        return {"done": 1}

    def bad(engine, settings, at):
        calls.append("bad")
        raise RuntimeError("database restarting")

    jobs = [Job("bad", bad, every=timedelta(hours=1)), Job("good", good, every=timedelta(hours=1))]
    at = datetime(2026, 12, 11, 10, 7, tzinfo=timezone.utc)
    first = run_due(engine, settings, at, jobs)
    assert [(r.job, r.status) for r in first] == [("bad", "failed"), ("good", "ok")]
    assert run_due(engine, settings, at + timedelta(minutes=20), jobs) == []       # same slot: nothing
    assert [r.job for r in run_due(engine, settings, at + timedelta(hours=1), jobs)] == ["bad", "good"]
    assert calls == ["bad", "good", "bad", "good"]
    rows = runs(engine)
    assert [json.loads(r.detail) for r in rows if r.job == "bad"] == [{"error": "RuntimeError"}] * 2
    assert all(r.finished_at for r in rows)


def test_two_workers_cannot_both_take_one_slot(c):
    slot = datetime(2026, 12, 11, 10, 0, tzinfo=timezone.utc)
    engine = c.app.state.engine
    assert claim(engine, "anomaly_scan", slot, "a:1") is not None
    assert claim(engine, "anomaly_scan", slot, "b:2") is None


def test_the_real_jobs_run_against_a_group(c):
    engine, settings = c.app.state.engine, c.app.state.settings
    assert database_ready(engine, settings)
    assert [j.name for j in schedule(settings)] == ["expire_proposals", "anomaly_scan", "sync_health",
                                                    "verify_chains", "publish_fingerprint", "meeting_reminders",
                                                    "send_messages"]
    assert "expire_proposals" not in [j.name for j in schedule(Settings(proposal_expiry_seconds=0))]
    done = {r.job: r for r in run_due(engine, settings)}
    assert {name: r.status for name, r in done.items()} == dict.fromkeys(done, "ok") and len(done) == 7
    assert done["verify_chains"].detail == {"groups": 1, "broken": 0, "failed": 0}
    assert done["anomaly_scan"].detail["groups"] == 1
    assert done["publish_fingerprint"].detail == {"days": 1, "sent": 0, "not_set": 1, "failed": 0}
    assert c.get("/api/trust/fingerprints").json()[0]["published"] is False
    assert done["send_messages"].detail == {}                     # nothing queued in the demo group


def test_the_nightly_check_turns_changed_books_into_a_flag(c):
    engine, settings = c.app.state.engine, c.app.state.settings
    owner = create_engine(settings.database_url)
    with owner.begin() as conn:      # what someone with the database password could do
        conn.execute(text("ALTER TABLE journal_entry DISABLE TRIGGER USER"))
        conn.execute(text("UPDATE journal_entry SET narration = 'kuch aur' WHERE seq = 1"))
        conn.execute(text("ALTER TABLE journal_entry ENABLE TRIGGER USER"))
    owner.dispose()
    ran = run_now(engine, settings, "verify_chains")
    assert (ran.status, ran.detail["broken"]) == ("ok", 1)
    with scoped_session(engine, SYSTEM) as s:
        flag = s.exec(select(TrustFlag)).one()
        assert (flag.rule, json.loads(flag.detail)) == ("books_broken", {"problem": "entry_changed", "seq": 1})
    shown = c.get("/api/trust/flags").json()
    assert shown[0]["line"]["speak"].startswith("रात की जाँच में हिसाब में गड़बड़ी मिली")


def test_the_command_runs_a_job_by_hand_and_shows_the_last_runs(c, monkeypatch, capsys):
    from app.core import settings as settings_module

    monkeypatch.setattr(settings_module, "get_settings", lambda: c.app.state.settings)
    import app.jobs.__main__ as entry
    monkeypatch.setattr(entry, "get_settings", lambda: c.app.state.settings)
    assert jobs_main(["--run", "sync_health"]) == 0
    assert capsys.readouterr().out.startswith("sync_health ok")
    assert jobs_main(["--status"]) == 0
    assert "sync_health" in capsys.readouterr().out
