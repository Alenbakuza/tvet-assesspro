"""Background jobs (section 8.5). Every job is idempotent and runs as the system principal with the same
least-privilege database role as the API. Locally they run inside the API process (RUN_SCHEDULER_IN_API)
or with `python -m assess.workers scheduler`; in production as Kubernetes CronJobs from the same image."""
from __future__ import annotations

import json
import traceback
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Any

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from assess.integrations import notify
from assess.modules.analytics.service import assessment_stats
from assess.modules.exam import service as exam
from assess.modules.integrity.service import score_anomalies
from assess.modules.marking.service import auto_mark_attempt
from assess.modules.results.service import send_export
from assess.settings import get_settings
from assess.shared import events, params
from assess.shared import models as m
from assess.shared.clock import SAST, today
from assess.shared.db import unit_of_work

log = structlog.get_logger("assess.jobs")
JobFn = Callable[[AsyncSession], Awaitable[dict[str, Any]]]


@dataclass(frozen=True)
class Job:
    name: str
    schedule: str  # cron in SAST: minute hour day-of-month month day-of-week
    fn: JobFn
    description: str


async def autosubmit(session: AsyncSession) -> dict[str, Any]:
    return {"submitted": await exam.autosubmit_due(session)}


async def disconnected(session: AsyncSession) -> dict[str, Any]:
    return {"offline": await exam.mark_disconnected(session)}


async def outbox_relay(session: AsyncSession, batch: int = 200) -> dict[str, Any]:
    """Transactional outbox to the broker (section 4.7). Without RABBITMQ_URL the stand-in broker appends
    CloudEvents to var/events.jsonl so integrations can be inspected."""
    rows = (await session.execute(text(
        "SELECT * FROM assess.outbox_event WHERE published_at IS NULL AND attempts < 10 ORDER BY time LIMIT :n FOR UPDATE SKIP LOCKED"),
        {"n": batch})).mappings().all()
    sent = 0
    path = Path(get_settings().file_storage_dir).resolve().parent / "events.jsonl"  # noqa: ASYNC240 - local stand-in broker
    path.parent.mkdir(parents=True, exist_ok=True)
    for r in rows:
        try:
            with path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(events.envelope(dict(r)), default=str) + "\n")
            await session.execute(text("UPDATE assess.outbox_event SET published_at = now(), attempts = attempts + 1 WHERE id = :i"),
                                  {"i": r["id"]})
            sent += 1
        except OSError as e:
            await session.execute(text("UPDATE assess.outbox_event SET attempts = attempts + 1, last_error = :e WHERE id = :i"),
                                  {"i": r["id"], "e": str(e)[:300]})
    return {"published": sent}


async def auto_mark(session: AsyncSession) -> dict[str, Any]:
    """Score objective items for newly submitted attempts (FR-AP-MK-01)."""
    ids = (await session.execute(text(
        "SELECT at.id FROM assess.attempt at WHERE at.status IN ('submitted', 'marked') AND NOT EXISTS "
        "(SELECT 1 FROM assess.mark mk WHERE mk.attempt_id = at.id AND mk.role = 'auto') ORDER BY at.submitted_at LIMIT 200"))).scalars().all()
    n = 0
    for aid in ids:
        n += await auto_mark_attempt(session, aid)
    return {"attempts": len(ids), "marks": n}


async def item_stats(session: AsyncSession) -> dict[str, Any]:
    ids = (await session.execute(text(
        "SELECT DISTINCT es.assessment_id FROM assess.exam_session es WHERE es.status = 'closed' AND NOT es.is_practice "
        "AND es.closed_at > now() - interval '120 days'"))).scalars().all()
    for aid in ids:
        await assessment_stats(session, aid, persist=True)
    return {"assessments": len(ids)}


async def anomalies(session: AsyncSession) -> dict[str, Any]:
    return {"new": await score_anomalies(session)}


async def sis_retry(session: AsyncSession) -> dict[str, Any]:
    ids = (await session.execute(text("SELECT id FROM assess.sis_export WHERE status = 'queued' AND attempts < 5 "
                                      "FOR UPDATE SKIP LOCKED"))).scalars().all()
    for i in ids:
        ex = await session.get(m.SisExport, i)
        assert ex is not None
        await send_export(session, ex)
    return {"retried": len(ids)}


async def reminders(session: AsyncSession) -> dict[str, Any]:
    """Evening reminder to candidates sitting tomorrow (FR-AP-EX-03)."""
    rows = (await session.execute(text(
        "SELECT sc.student_id, es.id, es.starts_at, sj.name AS subject, v.name AS venue FROM assess.session_candidate sc "
        "JOIN assess.exam_session es ON es.id = sc.session_id JOIN assess.assessment a ON a.id = es.assessment_id "
        "JOIN core.subject sj ON sj.id = a.subject_id JOIN assess.venue v ON v.id = es.venue_id WHERE sc.status = 'entered' "
        "AND es.status IN ('scheduled', 'released') AND (es.starts_at AT TIME ZONE 'Africa/Johannesburg')::date = :d"),
        {"d": today() + timedelta(days=1)})).mappings().all()
    for r in rows:
        local = r["starts_at"].astimezone(SAST)
        await notify.send(session, person_id=r["student_id"], person_kind="student", template_id="assess.session_reminder",
                          params={"subject": r["subject"], "time": f"{local:%H:%M}", "venue": r["venue"]},
                          dedupe_key=f"rem:{r['id']}:{r['student_id']}", link="/timetable")
    return {"reminders": len(rows)}


async def housekeeping(session: AsyncSession) -> dict[str, Any]:
    """Expire accommodations and unused tokens. Retention of scripts and attempt events is reported for
    the information officer; deletion runs under the owner role in the retention runbook (D-21)."""
    exp = (await session.execute(text(
        "UPDATE assess.accommodation SET status = 'expired' WHERE status = 'active' AND valid_to < current_date"))).rowcount  # type: ignore[attr-defined]
    tok = (await session.execute(text(
        "UPDATE assess.session_candidate SET token_hash = NULL WHERE token_hash IS NOT NULL AND token_used_at IS NULL "
        "AND token_expires_at < now()"))).rowcount  # type: ignore[attr-defined]
    months = int(await params.get(session, "retention.attempt_events_months"))
    due = (await session.execute(text("SELECT count(*) FROM assess.attempt_event WHERE at < now() - make_interval(months => :m)"),
                                 {"m": months})).scalar()
    return {"accommodations_expired": exp, "tokens_cleared": tok, "attempt_events_past_retention": due}


JOBS: dict[str, Job] = {j.name: j for j in [
    Job("autosubmit", "* * * * *", autosubmit, "Submit attempts whose time and grace have ended"),
    Job("mark_disconnected", "* * * * *", disconnected, "Flag silent attempts as offline and alert the invigilator"),
    Job("outbox_relay", "* * * * *", outbox_relay, "Publish outbox events"),
    Job("auto_mark", "*/2 * * * *", auto_mark, "Score objective items of submitted attempts"),
    Job("anomaly_scoring", "*/15 * * * *", anomalies, "Score exam behaviour anomalies"),
    Job("sis_retry", "*/15 * * * *", sis_retry, "Retry queued SIS exports"),
    Job("item_stats", "0 2 * * *", item_stats, "Item and test statistics for recent assessments"),
    Job("reminders", "0 17 * * *", reminders, "Remind candidates of tomorrow's sessions"),
    Job("housekeeping", "30 1 * * *", housekeeping, "Expire accommodations and tokens; report retention"),
]}


async def run_job(name: str) -> dict[str, Any]:
    job = JOBS[name]
    try:
        async with unit_of_work(None) as session:
            result = await job.fn(session)
        if any(v for v in result.values() if isinstance(v, int)):
            log.info("job", job=name, **result)
        return result
    except Exception as e:
        log.error("job_failed", job=name, error=str(e), trace=traceback.format_exc()[-1500:])
        return {"error": str(e)}
