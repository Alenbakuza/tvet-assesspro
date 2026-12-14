"""A minimal cron matcher for the local scheduler (production uses Celery beat or Kubernetes CronJobs)."""
from __future__ import annotations

from datetime import datetime


def _field(spec: str, value: int, lo: int, hi: int) -> bool:
    for part in spec.split(","):
        step = 1
        if "/" in part:
            part, s = part.split("/")
            step = int(s)
        if part == "*":
            start, end = lo, hi
        elif "-" in part:
            a, b = part.split("-")
            start, end = int(a), int(b)
        else:
            start = end = int(part)
        if start <= value <= end and (value - start) % step == 0:
            return True
    return False


def matches(cron: str, at: datetime) -> bool:
    minute, hour, dom, month, dow = cron.split()
    return (_field(minute, at.minute, 0, 59) and _field(hour, at.hour, 0, 23) and _field(dom, at.day, 1, 31)
            and _field(month, at.month, 1, 12) and _field(dow, at.isoweekday() % 7, 0, 6))
