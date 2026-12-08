"""Who did what: the append-only audit log.

Each row has a kind, an actor (a person id), a target and a small JSON detail. A database
trigger refuses UPDATE and DELETE on audit_log, and the app role may only INSERT into it.
Never put an amount together with a member's name in the detail: ids, paths and statuses only.

Every write request to /api is recorded by the middleware below (method, path, status and the
person), so a write leaves a trace even before each module records its own audit rows.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime

from fastapi import FastAPI, Request
from sqlalchemy import DateTime, text
from sqlalchemy.engine import Engine
from sqlmodel import Field, SQLModel
from starlette.concurrency import run_in_threadpool

from .database import SYSTEM, scoped_session
from .ids import ID_LENGTH, new_id
from .time import now

WRITE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
ANONYMOUS = "anonymous"
log = logging.getLogger("lekhasakhi.audit")


class AuditLog(SQLModel, table=True):
    """One audit row. Made by the first migration; written only through `audit`."""
    __tablename__ = "audit_log"  # type: ignore[assignment]

    id: str = Field(default_factory=new_id, primary_key=True, max_length=ID_LENGTH)
    created_at: datetime = Field(default_factory=now, sa_type=DateTime(timezone=True))
    kind: str
    actor: str
    target: str
    detail: str = "{}"  # JSON


def audit(session, kind: str, actor: str, target: str, detail: dict | None = None) -> str:
    """Append one audit row through `session` (a Session or Connection). Returns its id."""
    row_id = new_id()
    session.execute(
        text("INSERT INTO audit_log (id, created_at, kind, actor, target, detail) "
             "VALUES (:id, :created_at, :kind, :actor, :target, :detail)"),
        {"id": row_id, "created_at": now(), "kind": kind, "actor": actor, "target": target,
         "detail": json.dumps(detail or {}, ensure_ascii=False, sort_keys=True)})
    return row_id


def _record_write(engine: Engine, actor: str, method: str, path: str, status: int) -> None:
    with scoped_session(engine, SYSTEM) as session:
        audit(session, "api_write", actor, path, {"method": method, "status": status})
        session.commit()


def install_audit(app: FastAPI) -> None:
    """Record every write request to /api once its response is ready."""

    @app.middleware("http")
    async def _audit_writes(request: Request, call_next):
        response = await call_next(request)
        if request.method in WRITE_METHODS and request.url.path.startswith("/api/"):
            person = getattr(request.state, "person", None)
            actor = person.id if person is not None else ANONYMOUS
            try:
                await run_in_threadpool(_record_write, request.app.state.engine, actor,
                                        request.method, request.url.path, response.status_code)
            except Exception:  # the write itself already happened; never turn it into an error page
                log.exception("Could not record the audit row for %s %s", request.method, request.url.path)
        return response
