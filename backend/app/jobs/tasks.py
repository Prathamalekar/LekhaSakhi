"""What each scheduled job does. Each runs as the system (every group), in its own transaction per
group, so one group's trouble never stops the others; each returns counts only, for job_run."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime, timedelta

from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from ..core.audit import audit
from ..core.database import SYSTEM, scoped_session
from ..core.settings import Settings
from ..core.time import zone

ACTOR = "job"
SCAN_DAYS = 90              # the anomaly scan looks at the last three months, every hour
log = logging.getLogger("lekhasakhi.jobs")


def _group_ids(engine: Engine) -> list[str]:
    from ..models import Group

    with scoped_session(engine, SYSTEM) as session:
        return list(session.exec(select(Group.id).where(Group.kind == "shg").order_by(Group.id)).all())


def _each_group(engine: Engine, work: Callable[[Session, str], int]) -> dict:
    """Run `work` for every SHG, one transaction each. Returns how many groups, found, failed."""
    found, failed = 0, 0
    groups = _group_ids(engine)
    for group_id in groups:
        try:
            with scoped_session(engine, SYSTEM) as session:
                found += work(session, group_id)
                session.commit()
        except Exception:      # one group's failure is logged and counted; the rest still run
            failed += 1
            log.exception("Job step failed for one group.")
    return {"groups": len(groups), "found": found, "failed": failed}


def expire_proposals(engine: Engine, settings: Settings, at: datetime) -> dict:
    from ..approvals.proposals import run_expiry

    return {"expired": run_expiry(engine)}


def anomaly_scan(engine: Engine, settings: Settings, at: datetime) -> dict:
    from ..trust.anomaly import scan_anomalies

    end = at.astimezone(zone(settings.tz)).date()
    return _each_group(engine, lambda s, g: len(scan_anomalies(s, g, end - timedelta(days=SCAN_DAYS), end)))


def sync_health(engine: Engine, settings: Settings, at: datetime) -> dict:
    from ..trust.anomaly import scan_sync_health

    return _each_group(engine, lambda s, g: len(scan_sync_health(s, g, at)))


def verify_chains(engine: Engine, settings: Settings, at: datetime) -> dict:
    """Nightly: "Hisaab jaanchiye" for every group. A failure becomes a flag and an audit row."""
    from ..trust.anomaly import books_flag
    from ..trust.verify import check_books

    def check(session: Session, group_id: str) -> int:
        result = check_books(session, group_id, settings.webauthn_rp_id)
        if result.ok:
            return 0
        books_flag(session, group_id, result.problem or "unknown", result.seq)
        audit(session, "books_check_failed", ACTOR, group_id, {"problem": result.problem, "seq": result.seq})
        return 1

    out = _each_group(engine, check)
    return {"groups": out["groups"], "broken": out["found"], "failed": out["failed"]}


def publish_fingerprint(engine: Engine, settings: Settings, at: datetime) -> dict:
    """Nightly: the daily fingerprint of the last week's days, sent to the public log."""
    from ..trust.anchor import publish_due

    with scoped_session(engine, SYSTEM) as session:
        done = publish_due(session, settings, today=at.astimezone(zone(settings.tz)).date())
        session.commit()
    return {"days": len(done), "sent": sum(p.status == "sent" for p in done),
            "not_set": sum(p.status == "not_set" for p in done), "failed": sum(p.status == "failed" for p in done)}


def plan_reminders(engine: Engine, settings: Settings, at: datetime) -> dict:
    """Hourly: at each member's hour (never in quiet hours), a reminder of tomorrow's meeting or her
    instalment due tomorrow, to each member who wants one. One per need, however often it runs."""
    from ..notify.service import plan_reminders as plan

    return _each_group(engine, lambda s, g: plan(s, settings, g, at))


def send_messages(engine: Engine, settings: Settings, at: datetime) -> dict:
    """Every minute: send the queued receipts and reminders (not in quiet hours). Counts by status only."""
    from ..notify.service import send_due

    with scoped_session(engine, SYSTEM) as session:
        return send_due(session, settings, at)
