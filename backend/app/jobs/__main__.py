"""`python -m app.jobs`: the worker. Same image as the app; Docker Compose runs it as `worker`.

    python -m app.jobs              run until stopped
    python -m app.jobs --once       look at the schedule once and exit
    python -m app.jobs --run NAME   run one job now, outside the schedule
    python -m app.jobs --status     the latest run of each job
"""

from __future__ import annotations

import argparse
import json
import logging

from ..core.database import make_engine
from ..core.settings import get_settings
from .schedule import schedule
from .worker import last_runs, run_due, run_now, serve


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(prog="python -m app.jobs", description="The scheduled jobs' worker.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--once", action="store_true")
    mode.add_argument("--run", choices=[j.name for j in schedule(settings)])
    mode.add_argument("--status", action="store_true")
    args = parser.parse_args(argv)
    logging.basicConfig(level=settings.log_level.upper(), format="%(levelname)s %(name)s: %(message)s")

    engine = make_engine(settings.database_url)
    try:
        if args.status:
            for row in last_runs(engine):
                print(f"{row.job:20} {row.status:8} slot {row.slot.isoformat()}  {row.detail}")
        elif args.run:
            ran = run_now(engine, settings, args.run)
            print(ran.job, ran.status, json.dumps(ran.detail))
            return 0 if ran.status == "ok" else 1
        elif args.once:
            for ran in run_due(engine, settings):
                print(ran.job, ran.status, json.dumps(ran.detail))
        else:
            serve(engine, settings)
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
