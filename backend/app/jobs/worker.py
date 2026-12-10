"""The worker: runs each scheduled job once per slot, from the same PostgreSQL database.

Every TICK seconds it asks, for each job, whether its latest slot has a job_run row. If not, it
inserts one (status "running"); the unique (job, slot) key means only one worker wins, however
many run. The job then runs and the row says "ok" with its counts, or "failed" with the error's
type. A failed job is not retried within its slot: the next slot runs it again.

It does not migrate the database: the app does that on start. Until the database is at the
newest revision the worker waits, so it never runs against old tables.
"""

from __future__ import annotations

import json
import logging
import os
import signal
import socket
import threading
from dataclasses import dataclass
from datetime import datetime

from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Engine
from sqlmodel import select

from ..core.database import SYSTEM, alembic_config, scoped_session
from ..core.ids import new_id
from ..core.settings import Settings
from ..core.time import now
from .models import FAILED, OK, RUNNING, JobRun
from .schedule import Job, schedule, slot_of

TICK = 30.0                 # seconds between looks at the schedule
log = logging.getLogger("lekhasakhi.jobs")


def worker_name() -> str:
    return f"{socket.gethostname()}:{os.getpid()}"[:120]


def database_ready(engine: Engine, settings: Settings) -> bool:
    """The database is at the newest migration (the app migrates it on start)."""
    head = ScriptDirectory.from_config(alembic_config(settings.database_url)).get_current_head()
    with engine.connect() as conn:
        return MigrationContext.configure(conn).get_current_revision() == head


def claim(engine: Engine, job: str, slot: datetime, worker: str) -> str | None:
    """Take this slot of this job, if nobody has. Returns the run's id, or None."""
    table = JobRun.__table__  # type: ignore[attr-defined]
    run_id = new_id()
    with scoped_session(engine, SYSTEM) as session:
        stmt = insert(table).values(id=run_id, job=job, slot=slot, status=RUNNING, worker=worker,
                                    started_at=now(), detail="{}").on_conflict_do_nothing(constraint="job_run_once")
        won = session.execute(stmt.returning(table.c.id)).first() is not None
        session.commit()
    return run_id if won else None


def finish(engine: Engine, run_id: str, status: str, detail: dict) -> None:
    table = JobRun.__table__  # type: ignore[attr-defined]
    with scoped_session(engine, SYSTEM) as session:
        session.execute(update(table).where(table.c.id == run_id).values(
            status=status, finished_at=now(), detail=json.dumps(detail, sort_keys=True)))
        session.commit()


@dataclass(frozen=True)
class Ran:
    job: str
    slot: datetime
    status: str
    detail: dict


def run_job(engine: Engine, settings: Settings, job: Job, slot: datetime, at: datetime,
            worker: str | None = None) -> Ran | None:
    """Claim the slot and run it. None if another worker already has it."""
    run_id = claim(engine, job.name, slot, worker or worker_name())
    if run_id is None:
        return None
    try:
        detail, status = job.run(engine, settings, at), OK
    except Exception as exc:   # recorded and logged; the worker keeps going
        log.exception("Job %s failed.", job.name)
        detail, status = {"error": type(exc).__name__}, FAILED
    finish(engine, run_id, status, detail)
    return Ran(job.name, slot, status, detail)


def run_due(engine: Engine, settings: Settings, at: datetime | None = None,
            jobs: list[Job] | None = None) -> list[Ran]:
    """One look at the schedule: every job whose latest slot has not run yet, runs now."""
    at = at or now()
    out = []
    for job in jobs if jobs is not None else schedule(settings):
        ran = run_job(engine, settings, job, slot_of(job, at, settings.tz), at)
        if ran is not None:
            out.append(ran)
            log.info("Job %s: %s %s", ran.job, ran.status, ran.detail)
    return out


def run_now(engine: Engine, settings: Settings, name: str) -> Ran:
    """An operator runs one job by hand: its slot is this moment, so it never takes a scheduled one."""
    job = next((j for j in schedule(settings) if j.name == name), None)
    if job is None:
        raise ValueError(f"no job named {name!r}")
    at = now()
    ran = run_job(engine, settings, job, at, at, worker=f"{worker_name()}:by-hand")
    if ran is None:      # only if another hand run started in the same microsecond
        raise RuntimeError(f"{name} is already running")
    return ran


def serve(engine: Engine, settings: Settings, stop: threading.Event | None = None, tick: float = TICK) -> None:
    """Run until stopped (SIGTERM or SIGINT, or `stop`)."""
    stop = stop or threading.Event()
    if threading.current_thread() is threading.main_thread():
        for sig in (signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, lambda *_: stop.set())
    log.info("Worker %s started: %s", worker_name(), ", ".join(j.name for j in schedule(settings)))
    while not stop.is_set():
        try:
            if database_ready(engine, settings):
                run_due(engine, settings)
            else:
                log.info("Waiting for the app to migrate the database.")
        except Exception:      # the database restarting, say: try again next tick
            log.exception("Worker tick failed; trying again in %s seconds.", tick)
        stop.wait(tick)
    log.info("Worker stopped.")


def last_runs(engine: Engine) -> list[JobRun]:
    """The latest run of each job, for `python -m app.jobs --status`."""
    with scoped_session(engine, SYSTEM) as session:
        rows = session.exec(select(JobRun).order_by(JobRun.started_at.desc()).limit(200)).all()  # type: ignore[attr-defined]
        latest: dict[str, JobRun] = {}
        for row in rows:
            latest.setdefault(row.job, row)
        return list(latest.values())
