"""Safe retries: a write sent again with the same `Idempotency-Key` gets the first answer back.

A phone that loses its connection after tapping "haan" cannot know whether the server heard it.
It sends the write again with the same key (the app uses its event id), and the server replies
with what it answered the first time, so a payment is never recorded twice.

- Only writes (POST, PUT, PATCH, DELETE) to /api, and only when the header is there.
- The key belongs to the person sending it: another person's same key is a different request.
- The same key with a different method, path or body is refused (422 idempotency_key_reused).
- While the first request is still running, a repeat is refused (409 idempotency_in_progress).
- Answers below 500 are kept for 24 hours; a 5xx is not kept, so the retry runs again.
- A replayed answer carries `Idempotent-Replayed: true`.

The rows are read and written only with the system scope, never by a person's request.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import DateTime, LargeBinary, UniqueConstraint
from sqlalchemy.exc import IntegrityError
from sqlmodel import Field, SQLModel, delete, select
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers
from starlette.responses import Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .database import SYSTEM, scoped_session
from .errors import ApiError, error_response
from .ids import ID_LENGTH, new_id
from .phrases import say
from .time import now

HEADER = "idempotency-key"
KEY = re.compile(r"^[A-Za-z0-9_.:-]{8,100}$")
LIFETIME = timedelta(hours=24)
WRITES = frozenset({"POST", "PUT", "PATCH", "DELETE"})
MAX_KEPT = 1_000_000                    # bytes: a larger answer is not kept (writes answer small)
IN_PROGRESS, DONE = "in_progress", "done"


class IdempotentRequest(SQLModel, table=True):
    """One write, by one person, under one key, and the answer it got."""
    __tablename__ = "idempotent_request"  # type: ignore[assignment]
    __table_args__ = (UniqueConstraint("person_id", "key", name="idempotent_request_once"),)

    id: str = Field(default_factory=new_id, primary_key=True, max_length=ID_LENGTH)
    person_id: str                        # a person's id, or the development user's
    key: str = Field(max_length=100)
    method: str
    path: str
    request_hash: str                     # sha256 of method, path and body
    status: str = IN_PROGRESS             # in_progress | done
    response_status: int | None = None
    response_type: str = ""
    response_body: bytes | None = Field(default=None, sa_type=LargeBinary)
    created_at: datetime = Field(default_factory=now, sa_type=DateTime(timezone=True))
    expires_at: datetime = Field(sa_type=DateTime(timezone=True), index=True)


@dataclass(frozen=True)
class Answer:
    status: int
    content_type: str
    body: bytes


@dataclass(frozen=True)
class Claim:
    row_id: str | None = None             # ours to run
    replay: Answer | None = None          # what was answered the first time
    refuse: tuple[int, str, str] | None = None   # status, code, phrase key


def request_hash(method: str, path: str, body: bytes) -> str:
    return hashlib.sha256(method.encode() + b"\0" + path.encode() + b"\0" + body).hexdigest()


def claim(engine, person_id: str, key: str, method: str, path: str, digest: str) -> Claim:
    """Take the key for this request, or say what was answered under it before."""
    with scoped_session(engine, SYSTEM) as session:
        moment = now()
        stale = delete(IdempotentRequest).where(IdempotentRequest.person_id == person_id,  # type: ignore[arg-type]
                                                IdempotentRequest.expires_at <= moment)
        session.exec(stale)  # type: ignore[call-overload]
        row = session.exec(select(IdempotentRequest).where(IdempotentRequest.person_id == person_id,
                                                           IdempotentRequest.key == key)).first()
        if row is None:
            row = IdempotentRequest(person_id=person_id, key=key, method=method, path=path, request_hash=digest,
                                    created_at=moment, expires_at=moment + LIFETIME)
            session.add(row)
            try:
                session.commit()
            except IntegrityError:             # the same key, sent twice at once
                session.rollback()
                return Claim(refuse=(409, "idempotency_in_progress", "idempotency_in_progress"))
            return Claim(row_id=row.id)
        same, done = row.request_hash == digest, row.status == DONE
        answer = Answer(row.response_status or 200, row.response_type, row.response_body or b"") if done else None
        session.commit()
        if not same:
            return Claim(refuse=(422, "idempotency_key_reused", "idempotency_key_reused"))
        if answer is None:
            return Claim(refuse=(409, "idempotency_in_progress", "idempotency_in_progress"))
        return Claim(replay=answer)


def finish(engine, row_id: str, status: int, content_type: str, body: bytes | None) -> None:
    """Keep the answer, or let the key go (a server error, or an answer too large to keep)."""
    with scoped_session(engine, SYSTEM) as session:
        row = session.get(IdempotentRequest, row_id)
        if row is None:
            return
        if status >= 500 or body is None:
            session.delete(row)
        else:
            row.status, row.response_status, row.response_type, row.response_body = DONE, status, content_type, body
            session.add(row)
        session.commit()


def _person_id(scope: Scope, headers: Headers) -> str | None:
    """Who is sending it, the way identity.current_person decides; None lets the route refuse."""
    from ..identity.current import DEV_PERSON, person_from_token

    app = scope["app"]
    kind, _, token = headers.get("authorization", "").partition(" ")
    if kind.lower() == "bearer" and token.strip():
        try:
            return person_from_token(app.state.engine, token.strip()).id
        except ApiError:
            return None
    return DEV_PERSON.id if app.state.settings.dev_sign_in else None


def _refusal(status: int, code: str, phrase_key: str) -> Response:
    line = say(phrase_key)
    return error_response(status, code, line.show, line.speak, line.show)


class IdempotencyMiddleware:
    """Replays the first answer to a write sent again under the same `Idempotency-Key`."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] not in WRITES or not scope["path"].startswith("/api/"):
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        key = headers.get(HEADER)
        if key is None:
            await self.app(scope, receive, send)
            return
        if not KEY.match(key):
            await _refusal(422, "idempotency_key_bad", "idempotency_key_bad")(scope, receive, send)
            return
        person_id = await run_in_threadpool(_person_id, scope, headers)
        if person_id is None:
            await self.app(scope, receive, send)
            return
        body = await _read_body(receive)
        engine = scope["app"].state.engine
        digest = request_hash(scope["method"], scope["path"], body)
        taken = await run_in_threadpool(claim, engine, person_id, key, scope["method"], scope["path"], digest)
        if taken.refuse is not None:
            await _refusal(*taken.refuse)(scope, receive, send)
            return
        if taken.replay is not None:
            first = taken.replay
            replay = Response(content=first.body, status_code=first.status, headers={"Idempotent-Replayed": "true"},
                              media_type=first.content_type or None)
            await replay(scope, receive, send)
            return
        await self._run(scope, receive, send, engine, taken.row_id or "", body)

    async def _run(self, scope: Scope, receive: Receive, send: Send, engine, row_id: str, body: bytes) -> None:
        sent_body = False
        answer: dict = {"status": 500, "type": "", "chunks": [], "size": 0}

        async def again() -> Message:
            nonlocal sent_body
            if not sent_body:
                sent_body = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        async def keep(message: Message) -> None:
            if message["type"] == "http.response.start":
                answer["status"] = message["status"]
                answer["type"] = Headers(raw=message.get("headers", [])).get("content-type", "")
            elif message["type"] == "http.response.body":
                chunk = message.get("body", b"")
                answer["size"] += len(chunk)
                if answer["size"] <= MAX_KEPT:
                    answer["chunks"].append(chunk)
            await send(message)

        try:
            await self.app(scope, again, keep)
        except Exception:
            await run_in_threadpool(finish, engine, row_id, 500, "", None)
            raise
        kept = b"".join(answer["chunks"]) if answer["size"] <= MAX_KEPT else None
        await run_in_threadpool(finish, engine, row_id, answer["status"], answer["type"], kept)


async def _read_body(receive: Receive) -> bytes:
    chunks = []
    while True:
        message = await receive()
        if message["type"] != "http.request":
            break
        chunks.append(message.get("body", b""))
        if not message.get("more_body", False):
            break
    return b"".join(chunks)
