"""jobs' one table: every run of a scheduled job.

A run is claimed by inserting its (job, slot) row: the unique key lets exactly one worker run a
slot, however many workers start. The row then says how it ended.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, UniqueConstraint
from sqlmodel import Field, SQLModel

from ..core.ids import ID_LENGTH, new_id
from ..core.time import now

RUNNING, OK, FAILED = "running", "ok", "failed"


class JobRun(SQLModel, table=True):
    __tablename__ = "job_run"  # type: ignore[assignment]
    __table_args__ = (UniqueConstraint("job", "slot", name="job_run_once"),)

    id: str = Field(default_factory=new_id, primary_key=True, max_length=ID_LENGTH)
    job: str
    slot: datetime = Field(sa_type=DateTime(timezone=True))   # the time it was due
    status: str = RUNNING           # running | ok | failed
    worker: str = ""                # host and process that ran it
    started_at: datetime = Field(default_factory=now, sa_type=DateTime(timezone=True))
    finished_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    detail: str = "{}"              # JSON: counts, or the error's type; never member data
