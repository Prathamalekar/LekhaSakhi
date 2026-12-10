"""`publish_daily_fingerprint`: make tampering visible outside the server.

The day's root (ledger.daily_fingerprint: a Merkle root over every seal made that day) is stored
and served to federations (GET /trust/fingerprints: hashes only, to anyone signed in), and sent to
an append-only public log at FINGERPRINT_LOG_URL. Unset, each try is recorded "not_set" and the
nightly job tries again once it is set. Only the day, the root and the seal count leave the
server: never a group's id or any data.

The log takes POST <url> with {"day", "root", "seal_count"} as JSON and answers 2xx, optionally
with {"id": "..."}, its entry's reference, which is kept as the receipt.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta

import httpx
from sqlmodel import Session, select

from ..core.settings import Settings
from ..ledger.fingerprint import daily_fingerprint
from ..ledger.models import DailyFingerprint
from .models import FingerprintPublication

PUBLIC_LOG = "public_log"
SENT, NOT_SET, FAILED = "sent", "not_set", "failed"
CATCH_UP_DAYS = 7               # the nightly job retries days not yet sent, this far back

Sender = Callable[[str, dict], str]     # (url, body) -> receipt; raises on failure


def http_sender(timeout: float = 10.0) -> Sender:
    def send(url: str, body: dict) -> str:
        response = httpx.post(url, json=body, timeout=timeout)
        response.raise_for_status()
        try:
            data = response.json()
        except ValueError:
            return ""
        return str(data.get("id", ""))[:200] if isinstance(data, dict) else ""
    return send


@dataclass(frozen=True)
class Published:
    day: date
    root: str
    seal_count: int
    matches: bool               # the stored root still equals a fresh computation
    status: str                 # sent | not_set | failed (this try, or "sent" if sent before)
    receipt: str


def sent_before(session: Session, day: date) -> FingerprintPublication | None:
    return session.exec(select(FingerprintPublication).where(
        FingerprintPublication.day == day, FingerprintPublication.destination == PUBLIC_LOG,
        FingerprintPublication.status == SENT)).first()


def publish_daily_fingerprint(session: Session, day: date, settings: Settings, *, today: date,
                              send: Sender | None = None) -> Published:
    """Compute (or re-check) the day's root and send it to the public log, once. Run it with the
    system scope, as daily_fingerprint needs. A root that no longer matches is never sent."""
    fp = daily_fingerprint(session, day, today=today, tz=settings.tz)
    done = sent_before(session, day)
    if done is not None:
        return Published(day, fp.root, fp.seal_count, fp.matches, SENT, done.receipt)
    if not fp.matches:
        return Published(day, fp.root, fp.seal_count, False, FAILED, "root_changed")
    if not settings.fingerprint_log_url:
        status, receipt = NOT_SET, ""
    else:
        try:
            receipt = (send or http_sender())(settings.fingerprint_log_url,
                                              {"day": day.isoformat(), "root": fp.root, "seal_count": fp.seal_count})
            status = SENT
        except (httpx.HTTPError, OSError) as exc:
            status, receipt = FAILED, type(exc).__name__
    session.add(FingerprintPublication(day=day, root=fp.root, destination=PUBLIC_LOG, status=status, receipt=receipt))
    session.flush()
    return Published(day, fp.root, fp.seal_count, fp.matches, status, receipt)


def publish_due(session: Session, settings: Settings, *, today: date, send: Sender | None = None) -> list[Published]:
    """The nightly job: every day of the last week gets its root stored (a worker that was down
    catches up), and each one not yet sent is sent. With no log set, only yesterday's try is
    recorded, so an unset log adds one "not_set" row a night, not seven."""
    out = []
    for back in range(CATCH_UP_DAYS, 0, -1):
        day = today - timedelta(days=back)
        if sent_before(session, day) is not None:
            continue
        if settings.fingerprint_log_url or back == 1:
            out.append(publish_daily_fingerprint(session, day, settings, today=today, send=send))
        else:
            daily_fingerprint(session, day, today=today, tz=settings.tz)
    return out


@dataclass(frozen=True)
class DayRoot:
    day: date
    root: str
    seal_count: int
    published: bool
    receipt: str


def recent_roots(session: Session, limit: int = 30) -> list[DayRoot]:
    """The latest days' roots, newest first, and whether each reached the public log."""
    rows = session.exec(select(DailyFingerprint).order_by(DailyFingerprint.day.desc())  # type: ignore[attr-defined]
                        .limit(max(1, min(limit, 366)))).all()
    out = []
    for row in rows:
        done = sent_before(session, row.day)
        out.append(DayRoot(row.day, row.root, row.seal_count, done is not None, done.receipt if done else ""))
    return out
