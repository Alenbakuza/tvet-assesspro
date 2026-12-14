"""Invigilation (FR-AP-IV-01..06, BR-AP-04, BR-AP-12): attendance and tokens, session control, time,
locks, failover, incidents and the live monitor."""
from __future__ import annotations

import secrets
import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from assess.modules.exam import service as exam
from assess.modules.exam.domain import ATTEMPT, SESSION, extension_needs_exam_officer
from assess.modules.papers import domain as pd
from assess.modules.papers.service import paper_content
from assess.shared import access, audit, errors, events, params
from assess.shared import models as m
from assess.shared.auth import Principal
from assess.shared.authz import allowed, authorize
from assess.shared.clock import utcnow
from assess.shared.crypto import token_hash
from assess.shared.ids import random_code, uuid7


async def _session(session: AsyncSession, actor: Principal, session_id: uuid.UUID, action: str) -> m.ExamSession:
    await authorize(actor, "session", action, session_id, await access.session_attrs(session, session_id))
    es = await session.get(m.ExamSession, session_id, with_for_update=True)
    assert es is not None
    return es


def _event(session: AsyncSession, es: m.ExamSession, actor: Principal, action: str, reason: str | None = None,
           detail: dict[str, Any] | None = None) -> None:
    session.add(m.SessionEvent(id=uuid7(), session_id=es.id, action=action, reason=reason, actor_id=actor.id, detail=detail,
                               at=utcnow()))


async def _candidate(session: AsyncSession, es: m.ExamSession, candidate_id: uuid.UUID) -> m.SessionCandidate:
    sc = await session.get(m.SessionCandidate, candidate_id, with_for_update=True)
    if sc is None or sc.session_id != es.id:
        raise errors.not_found("That candidate is not in this session.")
    return sc


async def _attempt(session: AsyncSession, es: m.ExamSession, attempt_id: uuid.UUID) -> tuple[m.Attempt, m.SessionCandidate]:
    at = await session.get(m.Attempt, attempt_id, with_for_update=True)
    if at is None:
        raise errors.not_found("We could not find that attempt.")
    sc = await session.get(m.SessionCandidate, at.session_candidate_id)
    if sc is None or sc.session_id != es.id:
        raise errors.not_found("That attempt is not in this session.")
    return at, sc


def _new_token() -> str:
    return random_code(8)


async def _issue_token(session: AsyncSession, sc: m.SessionCandidate) -> dict[str, Any]:
    ttl = int(await params.get(session, "token.ttl_minutes"))
    raw = _new_token()
    now = utcnow()
    sc.token_hash, sc.token_issued_at, sc.token_expires_at, sc.token_used_at = token_hash(raw), now, now + timedelta(minutes=ttl), None
    return {"token": f"{raw[:4]}-{raw[4:]}", "expires_at": sc.token_expires_at, "ttl_minutes": ttl}


async def _ensure_attempt(session: AsyncSession, es: m.ExamSession, sc: m.SessionCandidate) -> m.Attempt:
    at_id = (await session.execute(text("SELECT id FROM assess.attempt WHERE session_candidate_id = :c"), {"c": sc.id})).scalar()
    if at_id:
        at = await session.get(m.Attempt, at_id)
        assert at is not None
        return at
    if es.paper_version_id is None:
        raise errors.paper_not_released("Release the paper before admitting candidates.")
    items = await paper_content(session, es.paper_version_id, include_keys=False)
    seed = secrets.randbits(62)
    order, option_orders = pd.candidate_order(items, seed)
    form = (await session.execute(text("SELECT p.form_code FROM assess.paper_version v JOIN assess.paper p ON p.id = v.paper_id "
                                       "WHERE v.id = :v"), {"v": es.paper_version_id})).scalar()
    at = m.Attempt(id=uuid7(), session_candidate_id=sc.id, status="not_started", form_code=form, item_order=order,
                   option_orders=option_orders, randomisation_seed=seed, individual_extra_min=0, interruptions=0)
    session.add(at)
    sc.form_code = form
    await session.flush()
    if es.started_at:
        at.ends_at = exam.compute_ends(es, sc.extra_minutes, 0)
    return at


async def present(session: AsyncSession, actor: Principal, session_id: uuid.UUID, candidate_id: uuid.UUID, method: str,
                  identity_checked: bool, note: str | None) -> dict[str, Any]:
    """FR-AP-IV-01: identity check, attendance, then a one-time token shown once to the candidate."""
    es = await _session(session, actor, session_id, "attend")
    if es.status in ("scheduled", "closed", "cancelled"):
        raise errors.state_conflict("Attendance opens once the paper is released and closes with the session.")
    if not identity_checked:
        raise errors.field_error("identity_checked", "REQUIRED", "Check the candidate's student card before admitting them.")
    sc = await _candidate(session, es, candidate_id)
    if sc.status == "withdrawn":
        raise errors.state_conflict("This candidate was withdrawn from the session.")
    now = utcnow()
    await session.execute(text(
        "INSERT INTO assess.attendance (session_candidate_id, arrived_at, identity_checked, method, recorded_by, note) "
        "VALUES (:c, :t, true, :m, :by, :n) ON CONFLICT (session_candidate_id) DO UPDATE SET identity_checked = true, "
        "method = EXCLUDED.method, recorded_by = EXCLUDED.recorded_by, note = coalesce(EXCLUDED.note, assess.attendance.note), "
        "updated_at = now(), row_version = assess.attendance.row_version + 1"),
        {"c": sc.id, "t": now, "m": method, "by": actor.id, "n": note})
    late = es.started_at is not None
    sc.status = "present"
    at = await _ensure_attempt(session, es, sc)
    if at.status in ("submitted", "marked"):
        raise errors.attempt_locked("This candidate has already submitted.")
    if at.status == "absent":
        at.status = "not_started"
    tok = await _issue_token(session, sc)
    _event(session, es, actor, "candidate_present", note, {"seat": sc.seat_no, "late": late})
    await audit.record(session, actor, "attendance.recorded", "session_candidate", sc.id, detail={"method": method, "late": late})
    return {**tok, "candidate_id": str(sc.id), "attempt_id": str(at.id), "seat_no": sc.seat_no, "late": late}


async def absent(session: AsyncSession, actor: Principal, session_id: uuid.UUID, candidate_id: uuid.UUID) -> None:
    es = await _session(session, actor, session_id, "attend")
    sc = await _candidate(session, es, candidate_id)
    at_status = (await session.execute(text("SELECT status FROM assess.attempt WHERE session_candidate_id = :c"), {"c": sc.id})).scalar()
    if at_status and at_status not in ("not_started", "absent"):
        raise errors.state_conflict("This candidate has already started.")
    sc.status = "absent"
    sc.token_hash = None
    await session.execute(text("UPDATE assess.attempt SET status = 'absent' WHERE session_candidate_id = :c"), {"c": sc.id})
    _event(session, es, actor, "candidate_absent", None, {"seat": sc.seat_no})


async def new_token(session: AsyncSession, actor: Principal, session_id: uuid.UUID, candidate_id: uuid.UUID,
                    reason: str) -> dict[str, Any]:
    """FR-AP-EX-12 failover: a new token moves the attempt to another workstation. The previous client is
    refused from its next call; saved answers continue on the new one."""
    es = await _session(session, actor, session_id, "attend")
    if es.status in ("closed", "cancelled"):
        raise errors.session_closed("The session is closed.")
    sc = await _candidate(session, es, candidate_id)
    if sc.status != "present":
        raise errors.state_conflict("Record attendance first.")
    tok = await _issue_token(session, sc)
    at_id = (await session.execute(text("SELECT id FROM assess.attempt WHERE session_candidate_id = :c"), {"c": sc.id})).scalar()
    if at_id:
        await exam.log_event(session, at_id, "new_token_issued", {"by": str(actor.id)[:8]})
    _event(session, es, actor, "token_reissued", reason, {"seat": sc.seat_no})
    await audit.record(session, actor, "token.reissued", "session_candidate", sc.id, reason=reason)
    return tok


async def control(session: AsyncSession, actor: Principal, session_id: uuid.UUID, action: str, reason: str | None) -> dict[str, Any]:
    """Start, open, pause, resume, close (FR-AP-IV-02). Starting releases the key for the session."""
    es = await _session(session, actor, session_id, "control")
    now = utcnow()
    if action == "pause" and not (reason or "").strip():
        raise errors.field_error("reason", "REQUIRED", "Give a reason for pausing the session.")
    if action == "start" and es.package_file_id is None:
        raise errors.paper_not_released("Release the paper before starting the session.")
    es.status = SESSION.next(es.status, action)
    if action == "start":
        es.started_at = now
        es.key_released_at = now
        await events.publish(session, actor, "assess.session.started", es.id,
                             {"session_id": es.id, "assessment_id": es.assessment_id, "started_at": now})
    elif action == "pause":
        es.paused_at = now
    elif action == "resume":
        if es.paused_at:
            es.paused_total_sec += int((now - es.paused_at).total_seconds())
        es.paused_at = None
    elif action == "close":
        if es.paused_at:
            es.paused_total_sec += int((now - es.paused_at).total_seconds())
            es.paused_at = None
        es.closed_at = now
        await _close_attempts(session, actor, es)
    await exam.refresh_ends(session, es)
    _event(session, es, actor, action, reason)
    await audit.record(session, actor, f"session.{action}", "session", es.id, reason=reason)
    return {"status": es.status, "started_at": es.started_at, "paused_total_sec": es.paused_total_sec}


async def _close_attempts(session: AsyncSession, actor: Principal, es: m.ExamSession) -> None:
    """Closing submits every open attempt (BR-AP-12) and marks entered candidates who never arrived absent."""
    rows = (await session.execute(text(
        "SELECT at.id FROM assess.attempt at JOIN assess.session_candidate sc ON sc.id = at.session_candidate_id "
        "WHERE sc.session_id = :s AND at.status IN ('in_progress', 'offline', 'locked')"), {"s": es.id})).scalars().all()
    for aid in rows:
        at, sc = await _attempt(session, es, aid)
        await exam.submit(session, actor, aid, kind="auto", loaded=(at, sc, es), actor=actor)
    await session.execute(text(
        "UPDATE assess.attempt SET status = 'absent' WHERE status = 'not_started' AND session_candidate_id IN "
        "(SELECT id FROM assess.session_candidate WHERE session_id = :s)"), {"s": es.id})
    await session.execute(text("UPDATE assess.session_candidate SET status = 'absent', token_hash = NULL WHERE session_id = :s "
                               "AND status = 'entered'"), {"s": es.id})
    await session.execute(text("UPDATE assess.session_candidate SET token_hash = NULL WHERE session_id = :s"), {"s": es.id})
    await session.execute(text("UPDATE assess.monitor_alert SET acknowledged_at = now(), acknowledged_by = :by "
                               "WHERE session_id = :s AND acknowledged_at IS NULL"), {"s": es.id, "by": actor.id})
    if not es.is_practice:
        a = await session.get(m.Assessment, es.assessment_id)
        open_sessions = (await session.execute(text(
            "SELECT count(*) FROM assess.exam_session WHERE assessment_id = :a AND status NOT IN ('closed', 'cancelled') AND id <> :s"),
            {"a": es.assessment_id, "s": es.id})).scalar()
        if a is not None and a.status == "scheduled" and not open_sessions:
            a.status = pd.ASSESSMENT.next(a.status, "written")


async def extend(session: AsyncSession, actor: Principal, session_id: uuid.UUID, minutes: int, reason: str,
                 attempt_ids: list[uuid.UUID]) -> dict[str, Any]:
    """BR-AP-04: invigilators extend up to the limit in total; beyond it needs the exam officer."""
    es = await _session(session, actor, session_id, "control")
    if es.status not in ("started", "paused"):
        raise errors.state_conflict("Time can only be extended while the session is running.")
    limit = int(await params.get(session, "exam.extension_limit_minutes"))
    over_ok = await allowed(actor, "session", "extend_over_limit", session_id, await access.session_attrs(session, session_id))
    if attempt_ids:
        for aid in attempt_ids:
            at, sc = await _attempt(session, es, aid)
            if at.status in ("submitted", "marked", "absent"):
                continue
            if extension_needs_exam_officer(es.extension_min + at.individual_extra_min + minutes, limit) and not over_ok:
                raise errors.forbidden(f"Extensions over {limit} minutes need the exam officer.")
            at.individual_extra_min += minutes
            at.ends_at = exam.compute_ends(es, sc.extra_minutes, at.individual_extra_min)
            await exam.log_event(session, at.id, "time_extended", {"minutes": minutes})
    else:
        if extension_needs_exam_officer(es.extension_min + minutes, limit) and not over_ok:
            raise errors.forbidden(f"Extensions over {limit} minutes need the exam officer.")
        es.extension_min += minutes
        await exam.refresh_ends(session, es)
    _event(session, es, actor, "extend", reason, {"minutes": minutes, "attempts": len(attempt_ids) or "all"})
    await audit.record(session, actor, "session.extended", "session", es.id, detail={"minutes": minutes, "attempts": len(attempt_ids)},
                       reason=reason)
    return {"extension_min": es.extension_min}


async def attempt_action(session: AsyncSession, actor: Principal, session_id: uuid.UUID, attempt_id: uuid.UUID, action: str,
                         reason: str | None, minutes: int | None = None) -> dict[str, Any]:
    """Lock, unlock, submit for a candidate, or authorise offline work (FR-AP-IV-04, EX-09)."""
    es = await _session(session, actor, session_id, "control")
    at, sc = await _attempt(session, es, attempt_id)
    if action in ("lock", "submit") and not (reason or "").strip():
        raise errors.field_error("reason", "REQUIRED", "Give a reason.")
    if action == "lock":
        at.status = ATTEMPT.next(at.status, "lock")
        at.locked_reason = reason
    elif action == "unlock":
        at.status = ATTEMPT.next(at.status, "unlock")
        at.locked_reason = None
    elif action == "submit":
        await exam.submit(session, actor, at.id, kind="invigilator", loaded=(at, sc, es), actor=actor)
    elif action == "offline":
        cap = int(await params.get(session, "exam.offline_max_minutes"))
        mins = min(int(minutes or cap), cap * 2)
        sc.offline_authorised_until = utcnow() + timedelta(minutes=mins)
    else:
        raise errors.validation_failed("Unknown action")
    await exam.log_event(session, at.id, f"invigilator_{action}", {"reason": bool(reason)})
    _event(session, es, actor, f"attempt_{action}", reason, {"seat": sc.seat_no})
    await audit.record(session, actor, f"attempt.{action}", "attempt", at.id, reason=reason)
    return {"status": at.status}


async def incident(session: AsyncSession, actor: Principal, session_id: uuid.UUID, body: dict[str, Any]) -> uuid.UUID:
    es = await _session(session, actor, session_id, "incident")
    cid = body.get("session_candidate_id")
    if cid:
        await _candidate(session, es, cid)
    inc = m.ExamIncident(id=uuid7(), session_id=es.id, session_candidate_id=cid, category=body["category"],
                         description=body["description"], recorded_by=actor.id, evidence_file_ids=body.get("evidence_file_ids") or None,
                         created_by=actor.id)
    session.add(inc)
    if cid and body.get("lock_attempt"):
        at_id = (await session.execute(text("SELECT id FROM assess.attempt WHERE session_candidate_id = :c AND status IN "
                                            "('in_progress', 'offline')"), {"c": cid})).scalar()
        if at_id:
            at = await session.get(m.Attempt, at_id)
            assert at is not None
            at.status, at.locked_reason = "locked", "Paused by the invigilator after an incident."
    _event(session, es, actor, "incident", None, {"category": body["category"]})
    await audit.record(session, actor, "incident.recorded", "session", es.id, detail={"category": body["category"]})
    await session.flush()
    return inc.id


async def monitor(session: AsyncSession, es_id: uuid.UUID) -> dict[str, Any]:
    """Live snapshot: per-seat status, time left, last seen, alerts (FR-AP-IV-03)."""
    es = await session.get(m.ExamSession, es_id)
    assert es is not None
    now = utcnow()
    rows = (await session.execute(text(
        "SELECT sc.id AS candidate_id, sc.seat_no, sc.candidate_code, sc.status AS candidate_status, sc.extra_minutes, "
        "st.student_no, st.first_name || ' ' || st.last_name AS name, w.label AS workstation, at.id AS attempt_id, "
        "at.status, at.started_at, at.ends_at, at.submitted_at, at.last_seen_at, at.hand_raised_at, at.locked_reason, "
        "at.individual_extra_min, at.interruptions, at.receipt_ref, sc.token_issued_at, sc.token_used_at, sc.token_expires_at, "
        "(SELECT count(*) FROM assess.response r WHERE r.attempt_id = at.id AND r.answer IS NOT NULL) AS answered, "
        "(SELECT max(r.saved_at) FROM assess.response r WHERE r.attempt_id = at.id) AS last_saved_at, "
        "(SELECT json_agg(g.effect->>'label') FROM assess.accommodation_grant g WHERE g.session_candidate_id = sc.id) AS accommodations "
        "FROM assess.session_candidate sc JOIN core.student st ON st.id = sc.student_id "
        "LEFT JOIN assess.workstation w ON w.id = sc.workstation_id LEFT JOIN assess.attempt at ON at.session_candidate_id = sc.id "
        "WHERE sc.session_id = :s AND sc.status <> 'withdrawn' ORDER BY sc.seat_no NULLS LAST, st.last_name"),
        {"s": es.id})).mappings().all()
    total_items = (await session.execute(text("SELECT count(*) FROM assess.paper_item WHERE paper_version_id = :pv"),
                                         {"pv": es.paper_version_id})).scalar() if es.paper_version_id else 0
    alerts = (await session.execute(text(
        "SELECT ma.id, ma.kind, ma.raised_at, ma.detail, ma.attempt_id, sc.seat_no, st.first_name || ' ' || st.last_name AS name "
        "FROM assess.monitor_alert ma LEFT JOIN assess.attempt at ON at.id = ma.attempt_id "
        "LEFT JOIN assess.session_candidate sc ON sc.id = at.session_candidate_id LEFT JOIN core.student st ON st.id = sc.student_id "
        "WHERE ma.session_id = :s AND ma.acknowledged_at IS NULL ORDER BY ma.raised_at DESC"), {"s": es.id})).mappings().all()
    seats = []
    counts = {"entered": 0, "present": 0, "absent": 0, "writing": 0, "offline": 0, "locked": 0, "submitted": 0}
    for r in rows:
        d = dict(r)
        d["remaining_sec"] = max(0, int((r["ends_at"] - now).total_seconds())) if r["ends_at"] else None
        d["seen_ago_sec"] = int((now - r["last_seen_at"]).total_seconds()) if r["last_seen_at"] else None
        d["token_pending"] = bool(r["token_issued_at"] and not r["token_used_at"] and r["token_expires_at"] and r["token_expires_at"] > now)
        for k in ("token_issued_at", "token_used_at", "token_expires_at"):
            d.pop(k)
        st = r["status"]
        if r["candidate_status"] in ("entered", "absent"):
            counts[r["candidate_status"]] += 1
        else:
            counts["present"] += 1
        if st == "in_progress":
            counts["writing"] += 1
        elif st in ("offline", "locked"):
            counts[st] += 1
        elif st in ("submitted", "marked"):
            counts["submitted"] += 1
        seats.append(d)
    ends = exam.compute_ends(es, 0, 0, now)
    return {"session_id": str(es.id), "status": es.status, "server_time": now, "started_at": es.started_at, "standard_ends_at": ends,
            "paused_at": es.paused_at, "extension_min": es.extension_min, "total_items": total_items, "counts": counts,
            "seats": seats, "alerts": [dict(a) for a in alerts]}


async def acknowledge(session: AsyncSession, actor: Principal, alert_id: uuid.UUID) -> None:
    al = await session.get(m.MonitorAlert, alert_id)
    if al is None:
        raise errors.not_found("We could not find that alert.")
    await authorize(actor, "session", "monitor", al.session_id, await access.session_attrs(session, al.session_id))
    al.acknowledged_at, al.acknowledged_by = utcnow(), actor.id
    if al.kind == "hand_raised" and al.attempt_id:
        await session.execute(text("UPDATE assess.attempt SET hand_raised_at = NULL WHERE id = :a"), {"a": al.attempt_id})


async def scan(session: AsyncSession, actor: Principal, session_id: uuid.UUID, code: str) -> dict[str, Any]:
    """Resolve an admission-letter QR code (AP:<session>:<candidate code>) or a typed candidate code."""
    await authorize(actor, "session", "attend", session_id, await access.session_attrs(session, session_id))
    raw = code.strip()
    if raw.startswith("AP:"):
        parts = raw.split(":")
        if len(parts) != 3 or parts[1] != str(session_id):
            raise errors.field_error("code", "WRONG_SESSION", "This admission letter is for a different session.")
        raw = parts[2]
    row = (await session.execute(text(
        "SELECT sc.id, sc.seat_no, sc.status, sc.candidate_code, st.student_no, st.first_name || ' ' || st.last_name AS name "
        "FROM assess.session_candidate sc JOIN core.student st ON st.id = sc.student_id WHERE sc.session_id = :s "
        "AND (sc.candidate_code = upper(:c) OR st.student_no = :c)"), {"s": session_id, "c": raw})).mappings().first()
    if row is None:
        raise errors.not_found("No candidate with that code is entered for this session.")
    return dict(row)
