"""The schedule: which job runs when, and the slot each run belongs to.

A job runs every so often (`every`) or once a day at an India time (`daily_at`). Its slot is the
moment it last fell due; a worker runs a slot once (jobs.worker claims it in job_run), so a
worker that was down runs the latest slot when it comes back, not every one it missed. The jobs
that need to catch up (the fingerprint) look back themselves.

The spec's list, and what is not here yet:
- every few minutes: expire stale proposals; every minute, send queued messages (`notify`).
  Retrying LokOS pushes waits for LokOS access.
- daily, in the morning: WhatsApp reminders for tomorrow's meetings (queued, then sent).
- hourly: the anomaly scan and the sync health check.
- nightly: verify every chain, publish the daily fingerprint. LokOS exports and the comparison
  wait for LokOS access; encrypted backups are the hosting's (managed PostgreSQL in India).
- monthly and quarterly: monthly reports wait for `reports`, new rates for `planner`; the test
  restore and the key-rotation check go with the hosting's backups.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone

from sqlalchemy.engine import Engine

from ..core.settings import Settings
from ..core.time import zone

JobFn = Callable[[Engine, Settings, datetime], dict]
EPOCH = datetime(2026, 1, 1, tzinfo=timezone.utc)
NIGHTLY = time(1, 30)       # India time: after midnight, so "yesterday" is over everywhere
MORNING = time(9, 0)        # India time: reminders for tomorrow's meetings


@dataclass(frozen=True)
class Job:
    name: str
    run: JobFn
    every: timedelta | None = None
    daily_at: time | None = None


def slot_of(job: Job, at: datetime, tz: str) -> datetime:
    """The moment this job last fell due, at or before `at` (timezone-aware, UTC)."""
    if job.every is not None:
        steps = (at - EPOCH) // job.every
        return EPOCH + steps * job.every
    if job.daily_at is None:
        raise ValueError(f"job {job.name!r} has neither `every` nor `daily_at`")
    local = at.astimezone(zone(tz))
    due = datetime.combine(local.date(), job.daily_at, tzinfo=zone(tz))
    if due > local:
        due -= timedelta(days=1)
    return due.astimezone(timezone.utc)


def schedule(settings: Settings) -> list[Job]:
    from . import tasks

    jobs = [Job("anomaly_scan", tasks.anomaly_scan, every=timedelta(hours=1)),
            Job("sync_health", tasks.sync_health, every=timedelta(hours=1)),
            Job("verify_chains", tasks.verify_chains, daily_at=NIGHTLY),
            Job("publish_fingerprint", tasks.publish_fingerprint, daily_at=NIGHTLY),
            Job("meeting_reminders", tasks.meeting_reminders, daily_at=MORNING),
            Job("send_messages", tasks.send_messages, every=timedelta(minutes=1))]
    if settings.proposal_expiry_seconds:
        jobs.insert(0, Job("expire_proposals", tasks.expire_proposals,
                           every=timedelta(seconds=settings.proposal_expiry_seconds)))
    return jobs
