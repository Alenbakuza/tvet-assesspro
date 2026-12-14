"""Worker entry point.

    python -m assess.workers list            # jobs and schedules
    python -m assess.workers run <job>       # run one job now
    python -m assess.workers scheduler       # scheduler loop (SAST cron times)
"""
from __future__ import annotations

import argparse
import asyncio
from datetime import datetime

from assess.observability import configure_logging
from assess.shared.clock import SAST
from assess.shared.db import dispose_engine
from assess.workers.jobs import JOBS, run_job
from assess.workers.schedule import matches


async def scheduler_loop(stop: asyncio.Event | None = None) -> None:
    last = None
    while stop is None or not stop.is_set():
        now = datetime.now(SAST).replace(second=0, microsecond=0)
        if now != last:
            last = now
            for job in JOBS.values():
                if matches(job.schedule, now):
                    await run_job(job.name)
        try:
            if stop is not None:
                await asyncio.wait_for(stop.wait(), timeout=5)
            else:
                await asyncio.sleep(5)
        except TimeoutError:
            pass


def main() -> None:
    configure_logging()
    ap = argparse.ArgumentParser(prog="assess.workers")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    r = sub.add_parser("run")
    r.add_argument("job", choices=sorted(JOBS))
    sub.add_parser("scheduler")
    args = ap.parse_args()
    if args.cmd == "list":
        for j in JOBS.values():
            print(f"{j.name:20} {j.schedule:15} {j.description}")
    elif args.cmd == "run":
        async def once() -> None:
            print(await run_job(args.job))
            await dispose_engine()
        asyncio.run(once())
    else:
        asyncio.run(scheduler_loop())


if __name__ == "__main__":
    main()
