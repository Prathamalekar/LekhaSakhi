"""The expiry job: every few minutes, unsigned proposals past their time become "expired"
(`expire_old` for every group). Reads also expire their own group's, so nothing waits on the job;
it keeps the statuses true for phones that are only listening. Turned off with
PROPOSAL_EXPIRY_SECONDS=0. The jobs module will take this over.
"""

from __future__ import annotations

import asyncio
import logging

from .proposals import run_expiry

log = logging.getLogger("lekhasakhi.approvals")


async def expiry_loop(engine, every_seconds: int) -> None:
    """Run `run_expiry` every `every_seconds`, until cancelled. One failed run never stops the job."""
    while True:
        await asyncio.sleep(every_seconds)
        try:
            expired = await asyncio.to_thread(run_expiry, engine)
        except Exception:                                   # the database may be restarting: try next time
            log.exception("Proposal expiry run failed; it runs again in %s seconds.", every_seconds)
            continue
        if expired:
            log.info("Expired %d unsigned proposal(s).", expired)
