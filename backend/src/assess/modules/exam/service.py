"""Exam delivery use cases (FR-AP-EX-04..15, ADR-AP-02/03, section 8.4).

The exam API is narrow on purpose: token exchange, package, key, autosave, heartbeat, events, submit.
Every call after the exchange carries an exam session token bound to one attempt and one client
instance; a second client for the same attempt is refused until the invigilator issues a new token.
"""
from __future__ import annotations

import base64
import json
import re
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from assess.integrations import kms
from assess.modules.exam.domain import ATTEMPT, WRITABLE, Timing, accept_revision, receipt_ref, seb_request_hash
from assess.settings import get_settings
from assess.shared import audit, errors, events, params
from assess.shared import models as m
from assess.shared.auth import SYSTEM, Principal, issue_exam_token
from assess.shared.clock import utcnow
from assess.shared.crypto import constant_time_equal, token_hash

MAX_ANSWER_BYTES = 200_000
CLIENT_EVENTS = {"focus_lost", "focus_returned", "fullscreen_exit", "fullscreen_enter", "paste", "copy_blocked", "context_menu",
                 "connection_lost", "connection_restored", "font_changed", "contrast_changed", "navigated", "visibility_hidden",
                 "visibility_visible", "offline_saved", "resized"}

# Token exchange rate limit (section 7.3: "Rate limited"). Per source address and per token prefix, in
# process. Behind several replicas the gateway's limiter applies as well (integration-points.md).
_attempts: dict[str, deque[float]] = defaultdict(deque)
RATE_WINDOW_SEC = 300
RATE_MAX = 10


def _rate_limit(key: str) -> None:
    now = time.monotonic()
    q = _attempts[key]
    while q and now - q[0] > RATE_WINDOW_SEC:
        q.popleft()
    if len(q) >= RATE_MAX:
        raise errors.rate_limited("Too many attempts. Wait a few minutes or ask the invigilator for help.",
                                  retry_after=int(RATE_WINDOW_SEC - (now - q[0])))
    q.append(now)


def reset_rate_limits() -> None:
    _attempts.clear()


def compute_ends(es: m.ExamSession, extra_min: int, individual_min: int, now: datetime | None = None) -> datetime | None:
    """Section 8.4: end = start + duration + accommodation + session extensions + individual time + pauses.
    While the session is paused the end time keeps moving with the pause."""
    if es.started_at is None:
        return None
    paused = es.paused_total_sec
    if es.paused_at is not None:
        paused += int(((now or utcnow()) - es.paused_at).total_seconds())
    return Timing(es.started_at, es.duration_min, extra_min, es.extension_min, individual_min, paused).ends_at


async def refresh_ends(session: AsyncSession, es: m.ExamSession) -> None:
    """Recompute stored end times for every open attempt in the session (after start, pause, resume, extend)."""
    rows = (await session.execute(text(
        "SELECT at.id, sc.extra_minutes, at.individual_extra_min FROM assess.attempt at "
        "JOIN assess.session_candidate sc ON sc.id = at.session_candidate_id "
        "WHERE sc.session_id = :s AND at.status IN ('not_started', 'in_progress', 'offline', 'locked')"), {"s": es.id})).all()
    for aid, extra, ind in rows:
        await session.execute(text("UPDATE assess.attempt SET ends_at = :e WHERE id = :a"),
                              {"e": compute_ends(es, extra, ind), "a": aid})


async def log_event(session: AsyncSession, attempt_id: uuid.UUID, event: str, detail: dict[str, Any] | None = None,
                    at: datetime | None = None) -> None:
    session.add(m.AttemptEvent(id=uuid.uuid4(), attempt_id=attempt_id, event=event, at=at or utcnow(), detail=detail))


async def raise_alert(session: AsyncSession, session_id: uuid.UUID, attempt_id: uuid.UUID | None, kind: str,
                      detail: dict[str, Any] | None = None) -> None:
    """One open alert per attempt and kind (ux_monitor_alert_open); repeats update the detail."""
    await session.execute(text(
        "INSERT INTO assess.monitor_alert (session_id, attempt_id, kind, detail) VALUES (:s, :a, :k, CAST(:d AS jsonb)) "
        "ON CONFLICT (attempt_id, kind) WHERE acknowledged_at IS NULL DO UPDATE SET detail = EXCLUDED.detail"),
        {"s": session_id, "a": attempt_id, "k": kind, "d": json.dumps(detail or {}, default=str)})


def check_seb(headers: dict[str, str], url: str, config: m.SebConfig | None) -> None:
    """FR-AP-EX-04: the secure exam browser sends X-SafeExamBrowser-RequestHash = SHA-256(url + Browser
    Exam Key). Enforced when SEB_ENFORCE is on and the session names a configuration."""
    if config is None or not get_settings().seb_enforce:
        return
    sent = headers.get("x-safeexambrowser-requesthash", "")
    expected = seb_request_hash(url, config.browser_exam_key.hex())
    if not sent or not constant_time_equal(sent.lower(), expected):
        raise errors.client_not_permitted("Open this exam in the Safe Exam Browser on a lab computer.")


async def exchange_token(session: AsyncSession, raw_token: str, client_id: uuid.UUID, source: str, headers: dict[str, str],
                         url: str) -> dict[str, Any]:
    """POST /exam/auth/token: single-use, short-lived, rate limited (FR-AP-EX-05)."""
    norm = re.sub(r"[^A-Za-z0-9]", "", raw_token or "").upper()
    _rate_limit(f"ip:{source}")
    if len(norm) < 6 or len(norm) > 12:
        raise errors.unauthenticated("That token is not valid. Check it with the invigilator.")
    row = (await session.execute(text(
        "SELECT sc.id FROM assess.session_candidate sc WHERE sc.token_hash = :h FOR UPDATE"), {"h": token_hash(norm)})).scalar()
    if row is None:
        raise errors.unauthenticated("That token is not valid. Check it with the invigilator.")
    sc = await session.get(m.SessionCandidate, row)
    assert sc is not None
    now = utcnow()
    if sc.token_used_at is not None:
        raise errors.unauthenticated("That token was already used. Ask the invigilator for a new one.")
    if sc.token_expires_at is None or sc.token_expires_at < now:
        raise errors.unauthenticated("That token has expired. Ask the invigilator for a new one.")
    es = await session.get(m.ExamSession, sc.session_id)
    assert es is not None
    if es.status in ("closed", "cancelled"):
        raise errors.session_closed("This session has ended.")
    if es.status == "scheduled" or es.package_file_id is None:
        raise errors.paper_not_released("The paper for this session has not been released yet.")
    config = await session.get(m.SebConfig, es.seb_config_id) if es.seb_config_id else None
    attempt = (await session.execute(text("SELECT id FROM assess.attempt WHERE session_candidate_id = :c"), {"c": sc.id})).scalar()
    if attempt is None:
        raise errors.state_conflict("Attendance has not been recorded for this candidate.")
    at = await session.get(m.Attempt, attempt, with_for_update=True)
    assert at is not None
    try:
        check_seb(headers, url, config)
    except errors.AppError:
        await raise_alert(session, es.id, at.id, "client_rejected", {"reason": "seb_hash"})
        await log_event(session, at.id, "client_rejected", {"reason": "seb_hash"})
        raise
    if at.status in ("submitted", "marked", "absent"):
        raise errors.attempt_locked("This attempt has already been submitted.")
    previous = at.client_id
    at.client_id = client_id  # a new token moves the attempt to this client; the old one is refused (EX-12)
    sc.token_used_at = now
    await log_event(session, at.id, "client_bound", {"client": str(client_id)[:8], "replaced": bool(previous and previous != client_id),
                                                     "source": source})
    student = (await session.execute(text(
        "SELECT st.first_name, st.last_name, st.student_no FROM core.student st WHERE st.id = :s"), {"s": sc.student_id})).one()
    head = (await session.execute(text(
        "SELECT a.name, sj.code, sj.name, v.name FROM assess.assessment a JOIN core.subject sj ON sj.id = a.subject_id "
        "JOIN assess.venue v ON v.id = :v WHERE a.id = :a"), {"a": es.assessment_id, "v": es.venue_id})).one()
    effects = [r[0] for r in (await session.execute(text(
        "SELECT effect FROM assess.accommodation_grant WHERE session_candidate_id = :c"), {"c": sc.id})).all()]
    token = issue_exam_token(at.id, es.id, client_id, hours=max(6, (es.duration_min + sc.extra_minutes) // 60 + 3))
    return {"exam_token": token, "attempt_id": str(at.id), "session_id": str(es.id),
            "candidate": {"name": f"{student[0]} {student[1]}", "student_no": student[2], "code": sc.candidate_code, "seat_no": sc.seat_no},
            "assessment": {"name": head[0], "subject_code": head[1], "subject_name": head[2], "venue": head[3]},
            "accommodations": effects, "status": at.status, "session_status": es.status}


async def load_attempt(session: AsyncSession, p: Principal, attempt_id: uuid.UUID, *, lock: bool = False
                       ) -> tuple[m.Attempt, m.SessionCandidate, m.ExamSession]:
    if p.attempt_id != attempt_id:
        raise errors.forbidden("This exam token belongs to a different attempt.")
    at = await session.get(m.Attempt, attempt_id, with_for_update=lock)
    if at is None:
        raise errors.not_found("We could not find that attempt.")
    if at.client_id != p.client_id:
        raise errors.attempt_locked("This exam continues on another workstation. Ask the invigilator for help.",
                                    reason="moved")
    sc = await session.get(m.SessionCandidate, at.session_candidate_id)
    es = await session.get(m.ExamSession, p.session_id)
    assert sc is not None and es is not None and sc.session_id == es.id
    return at, sc, es


def status_view(at: m.Attempt, es: m.ExamSession, now: datetime) -> dict[str, Any]:
    ends = at.ends_at
    remaining = max(0, int((ends - now).total_seconds())) if ends else None
    return {"server_time": now, "status": at.status, "session_status": es.status, "ends_at": ends, "remaining_sec": remaining,
            "paused": es.status == "paused", "locked_reason": at.locked_reason if at.status == "locked" else None,
            "hand_raised": at.hand_raised_at is not None, "submitted_at": at.submitted_at, "receipt_ref": at.receipt_ref}


async def release_key(session: AsyncSession, p: Principal, attempt_id: uuid.UUID) -> dict[str, Any]:
    """POST /exam/attempts/{id}/key: only after the invigilator starts the session (ADR-AP-02). The first
    key release starts the candidate's attempt."""
    at, sc, es = await load_attempt(session, p, attempt_id, lock=True)
    if es.status in ("scheduled", "released", "open"):
        raise errors.session_not_started("Wait for the invigilator to start the session.")
    if es.status in ("closed", "cancelled"):
        raise errors.session_closed("This session has ended.")
    if at.status in ("submitted", "marked", "absent"):
        raise errors.attempt_locked("This attempt has already been submitted.")
    assert es.wrapped_key is not None
    now = utcnow()
    if at.status == "not_started":
        at.status = ATTEMPT.next(at.status, "start")
        at.started_at = now
        at.ends_at = compute_ends(es, sc.extra_minutes, at.individual_extra_min, now)
        await log_event(session, at.id, "started")
    key = kms.get_kms().unwrap(es.wrapped_key)
    await log_event(session, at.id, "key_released")
    return {"key": base64.b64encode(key).decode(), "alg": "A256GCM", "aad": str(es.id), **status_view(at, es, now),
            "item_order": at.item_order, "option_orders": at.option_orders}


async def package(session: AsyncSession, p: Principal, session_id: uuid.UUID) -> tuple[bytes, str]:
    if p.session_id != session_id:
        raise errors.forbidden("This exam token belongs to a different session.")
    at = await session.get(m.Attempt, p.attempt_id)
    if at is None or at.client_id != p.client_id:
        raise errors.attempt_locked("This exam continues on another workstation.", reason="moved")
    es = await session.get(m.ExamSession, session_id)
    if es is None or es.package_file_id is None:
        raise errors.paper_not_released("The paper has not been released.")
    from assess.integrations import documents
    _, blob = await documents.read(session, es.package_file_id)
    return blob, (es.package_sha256 or b"").hex()


def _answer_text(answer: Any) -> str | None:
    if not isinstance(answer, dict):
        return None
    parts: list[str] = []
    for k in ("text", "html"):
        v = answer.get(k)
        if isinstance(v, str):
            parts.append(re.sub(r"<[^>]+>", " ", v))
    if isinstance(answer.get("blanks"), list):
        parts.extend(str(x) for x in answer["blanks"])
    s = " ".join(" ".join(parts).split())
    return s or None


async def save_responses(session: AsyncSession, p: Principal, attempt_id: uuid.UUID, batch: list[dict[str, Any]]) -> dict[str, Any]:
    """PUT /exam/attempts/{id}/responses: idempotent autosave. Only increasing revisions are stored, so
    retries and out-of-order batches after reconnecting are harmless (FR-AP-EX-07, EX-09)."""
    at, sc, es = await load_attempt(session, p, attempt_id, lock=True)
    now = utcnow()
    if at.status == "locked":
        raise errors.attempt_locked(at.locked_reason or "The invigilator has paused your attempt.", reason="locked")
    if at.status in ("submitted", "marked", "absent"):
        raise errors.session_closed("This attempt has been submitted.")
    if at.status == "not_started":
        raise errors.session_not_started("Wait for the invigilator to start the session.")
    grace = int(await params.get(session, "exam.grace_seconds"))
    if at.ends_at and now > at.ends_at + timedelta(seconds=grace):
        await submit(session, p, attempt_id, kind="auto", loaded=(at, sc, es))
        raise errors.session_closed("Time is up. Your answers up to the end time were submitted.")
    if at.status == "offline":
        at.status = ATTEMPT.next(at.status, "reconnect")
        at.offline_since = None
        await log_event(session, at.id, "reconnected")
    valid = set((await session.execute(text("SELECT id FROM assess.paper_item WHERE paper_version_id = :pv"),
                                       {"pv": es.paper_version_id})).scalars())
    current = {r[0]: r[1] for r in (await session.execute(text(
        "SELECT paper_item_id, revision FROM assess.response WHERE attempt_id = :a"), {"a": at.id})).all()}
    saved, stale = [], []
    for r in batch:
        pid = uuid.UUID(str(r["paper_item_id"]))
        if pid not in valid:
            raise errors.field_error("paper_item_id", "UNKNOWN_ITEM", "An answer refers to a question that is not in this paper.")
        rev = int(r["revision"])
        if len(json.dumps(r.get("answer"), default=str)) > MAX_ANSWER_BYTES:
            raise errors.field_error("answer", "TOO_LARGE", "An answer is too long to save.")
        if not accept_revision(current.get(pid), rev):
            stale.append(str(pid))
            continue
        await session.execute(text(
            "INSERT INTO assess.response (attempt_id, paper_item_id, revision, answer, answer_text, flagged, saved_at, time_spent_sec) "
            "VALUES (:a, :p, :r, CAST(:ans AS jsonb), :t, :f, :now, :ts) ON CONFLICT (attempt_id, paper_item_id) DO UPDATE SET "
            "revision = EXCLUDED.revision, answer = EXCLUDED.answer, answer_text = EXCLUDED.answer_text, flagged = EXCLUDED.flagged, "
            "saved_at = EXCLUDED.saved_at, time_spent_sec = EXCLUDED.time_spent_sec, updated_at = now(), "
            "row_version = assess.response.row_version + 1 WHERE assess.response.revision < EXCLUDED.revision"),
            {"a": at.id, "p": pid, "r": rev, "ans": json.dumps(r.get("answer"), default=str), "t": _answer_text(r.get("answer")),
             "f": bool(r.get("flagged")), "now": now, "ts": r.get("time_spent_sec")})
        current[pid] = rev
        saved.append(str(pid))
    at.last_seen_at = now
    return {"saved": saved, "stale": stale, **status_view(at, es, now)}


async def heartbeat(session: AsyncSession, p: Principal, attempt_id: uuid.UUID, body: dict[str, Any]) -> dict[str, Any]:
    """Heartbeat and clock sync: returns server time and the authoritative end time (FR-AP-EX-08)."""
    at, sc, es = await load_attempt(session, p, attempt_id, lock=True)
    now = utcnow()
    at.last_seen_at = now
    if at.status == "offline":
        at.status = ATTEMPT.next(at.status, "reconnect")
        offline_for = int((now - at.offline_since).total_seconds()) if at.offline_since else None
        at.offline_since = None
        await log_event(session, at.id, "reconnected", {"offline_sec": offline_for})
        await session.execute(text(
            "UPDATE assess.monitor_alert SET acknowledged_at = now() WHERE attempt_id = :a AND kind = 'disconnected' AND acknowledged_at IS NULL"),
            {"a": at.id})
    if at.status in WRITABLE and at.ends_at:
        grace = int(await params.get(session, "exam.grace_seconds"))
        if now > at.ends_at + timedelta(seconds=grace):
            await submit(session, p, attempt_id, kind="auto", loaded=(at, sc, es))
    if es.status == "closed" and at.status in WRITABLE | {"locked"}:
        await submit(session, p, attempt_id, kind="auto", loaded=(at, sc, es))
    out = status_view(at, es, now)
    if body.get("client_time"):
        try:
            client = datetime.fromisoformat(str(body["client_time"]).replace("Z", "+00:00"))
            out["clock_skew_sec"] = round((client - now).total_seconds(), 1)
        except ValueError:
            pass
    out["autosave_seconds"] = int(await params.get(session, "exam.autosave_seconds"))
    out["offline_max_minutes"] = int(await params.get(session, "exam.offline_max_minutes"))
    out["offline_authorised_until"] = sc.offline_authorised_until
    return out


async def client_events(session: AsyncSession, p: Principal, attempt_id: uuid.UUID, items: list[dict[str, Any]]) -> dict[str, int]:
    at, sc, es = await load_attempt(session, p, attempt_id)
    now = utcnow()
    accepted = 0
    pastes = 0
    for e in items[:200]:
        kind = str(e.get("event"))
        if kind not in CLIENT_EVENTS:
            continue
        try:
            when = datetime.fromisoformat(str(e.get("at")).replace("Z", "+00:00")) if e.get("at") else now
        except ValueError:
            when = now
        # Client clocks are not trusted beyond a small window; out-of-range times are clamped.
        if abs((when - now).total_seconds()) > 3 * 3600:
            when = now
        detail = {k: v for k, v in (e.get("detail") or {}).items() if k in ("chars", "item", "duration_ms", "scale", "online")}
        await log_event(session, at.id, kind, detail or None, when)
        accepted += 1
        if kind == "fullscreen_exit":
            await raise_alert(session, es.id, at.id, "left_fullscreen", {"at": when})
        if kind == "paste":
            pastes += 1
        if kind == "connection_lost" and at.status == "in_progress":
            at.interruptions += 1
    if pastes:
        recent = (await session.execute(text(
            "SELECT count(*) FROM assess.attempt_event WHERE attempt_id = :a AND event = 'paste' AND at > now() - interval '2 minutes'"),
            {"a": at.id})).scalar() or 0
        if recent + pastes >= 3:
            await raise_alert(session, es.id, at.id, "paste_burst", {"count": recent + pastes})
    at.last_seen_at = now
    return {"accepted": accepted}


async def raise_hand(session: AsyncSession, p: Principal, attempt_id: uuid.UUID, lower: bool = False) -> dict[str, Any]:
    at, sc, es = await load_attempt(session, p, attempt_id, lock=True)
    if lower:
        at.hand_raised_at = None
        await session.execute(text(
            "UPDATE assess.monitor_alert SET acknowledged_at = now() WHERE attempt_id = :a AND kind = 'hand_raised' AND acknowledged_at IS NULL"),
            {"a": at.id})
    else:
        at.hand_raised_at = utcnow()
        await raise_alert(session, es.id, at.id, "hand_raised", {"seat": sc.seat_no})
    await log_event(session, at.id, "hand_lowered" if lower else "hand_raised")
    return {"hand_raised": not lower}


async def submit(session: AsyncSession, p: Principal, attempt_id: uuid.UUID, *, kind: str = "manual",
                 loaded: tuple[m.Attempt, m.SessionCandidate, m.ExamSession] | None = None,
                 actor: Principal | None = None) -> dict[str, Any]:
    """Submit (manual, automatic at time-up, or by the invigilator). Idempotent: a repeated submit returns
    the same receipt (FR-AP-EX-13)."""
    if loaded:
        at, sc, es = loaded
    else:
        at, sc, es = await load_attempt(session, p, attempt_id, lock=True)
    if at.status in ("submitted", "marked"):
        return await receipt(session, at)
    if at.status == "not_started":
        raise errors.session_not_started("The attempt has not started.")
    if at.status == "locked" and kind == "manual":
        raise errors.attempt_locked(at.locked_reason or "The invigilator has paused your attempt.", reason="locked")
    now = utcnow()
    at.status = ATTEMPT.next(at.status, "submit")
    at.submitted_at = now
    at.submit_kind = kind
    at.receipt_ref = receipt_ref(str(at.id), now)
    at.hand_raised_at = None
    await log_event(session, at.id, f"submitted_{kind}")
    await session.execute(text(
        "UPDATE assess.monitor_alert SET acknowledged_at = now() WHERE attempt_id = :a AND acknowledged_at IS NULL AND kind IN "
        "('hand_raised', 'disconnected')"), {"a": at.id})
    await events.publish(session, actor or SYSTEM, "assess.attempt.submitted", at.id,
                         {"attempt_id": at.id, "session_id": es.id, "submitted_at": now, "kind": kind})
    if kind == "invigilator" and actor is not None:
        await audit.record(session, actor, "attempt.submitted_by_invigilator", "attempt", at.id)
    return await receipt(session, at)


async def receipt(session: AsyncSession, at: m.Attempt) -> dict[str, Any]:
    counts = (await session.execute(text(
        "SELECT (SELECT count(*) FROM assess.paper_item pi JOIN assess.exam_session es ON es.paper_version_id = pi.paper_version_id "
        " JOIN assess.session_candidate sc ON sc.session_id = es.id WHERE sc.id = :c) AS total, "
        "(SELECT count(*) FROM assess.response r WHERE r.attempt_id = :a AND r.answer IS NOT NULL AND r.answer::text NOT IN ('null', '{}')) AS answered"),
        {"a": at.id, "c": at.session_candidate_id})).one()
    digest = (await session.execute(text(
        "SELECT encode(digest(coalesce(string_agg(paper_item_id::text || ':' || revision, ',' ORDER BY paper_item_id), ''), 'sha256'), 'hex') "
        "FROM assess.response WHERE attempt_id = :a"), {"a": at.id})).scalar()
    return {"receipt_ref": at.receipt_ref, "submitted_at": at.submitted_at, "kind": at.submit_kind, "items_total": counts[0],
            "items_answered": counts[1], "responses_digest": (digest or "")[:16], "status": at.status}


async def state(session: AsyncSession, p: Principal, attempt_id: uuid.UUID) -> dict[str, Any]:
    """Resume after a reload or on a replacement workstation: saved answers and flags come back from the
    server so nothing typed and saved is lost (FR-AP-EX-09, EX-12)."""
    at, sc, es = await load_attempt(session, p, attempt_id)
    now = utcnow()
    rows = (await session.execute(text(
        "SELECT paper_item_id, revision, answer, flagged FROM assess.response WHERE attempt_id = :a"), {"a": at.id})).mappings().all()
    effects = [r[0] for r in (await session.execute(text(
        "SELECT effect FROM assess.accommodation_grant WHERE session_candidate_id = :c"), {"c": sc.id})).all()]
    return {**status_view(at, es, now), "responses": [dict(r) for r in rows], "item_order": at.item_order,
            "option_orders": at.option_orders, "accommodations": effects}


async def mark_disconnected(session: AsyncSession) -> int:
    """Worker: attempts silent for longer than the alert threshold go offline and raise an alert (FR-AP-IV-03)."""
    secs = int(await params.get(session, "exam.disconnect_alert_seconds"))
    rows = (await session.execute(text(
        "SELECT at.id, sc.session_id, sc.seat_no, at.last_seen_at FROM assess.attempt at JOIN assess.session_candidate sc "
        "ON sc.id = at.session_candidate_id JOIN assess.exam_session es ON es.id = sc.session_id "
        "WHERE at.status = 'in_progress' AND es.status IN ('started', 'paused') "
        "AND coalesce(at.last_seen_at, at.started_at) < now() - make_interval(secs => :s) FOR UPDATE OF at SKIP LOCKED"),
        {"s": secs})).all()
    for aid, sid, seat, seen in rows:
        await session.execute(text("UPDATE assess.attempt SET status = 'offline', offline_since = :t, "
                                   "interruptions = interruptions + 1 WHERE id = :a"), {"a": aid, "t": seen or utcnow()})
        await log_event(session, aid, "connection_lost", {"detected": "server"})
        await raise_alert(session, sid, aid, "disconnected", {"seat": seat, "last_seen": seen})
    return len(rows)


async def autosubmit_due(session: AsyncSession) -> int:
    """Worker: submit attempts whose end time plus grace has passed (BR-AP-12)."""
    grace = int(await params.get(session, "exam.grace_seconds"))
    ids = (await session.execute(text(
        "SELECT at.id FROM assess.attempt at JOIN assess.session_candidate sc ON sc.id = at.session_candidate_id "
        "JOIN assess.exam_session es ON es.id = sc.session_id WHERE at.status IN ('in_progress', 'offline', 'locked') "
        "AND es.status <> 'paused' AND at.ends_at IS NOT NULL AND at.ends_at + make_interval(secs => :g) < now() "
        "FOR UPDATE OF at SKIP LOCKED"), {"g": grace})).scalars().all()
    for aid in ids:
        at = await session.get(m.Attempt, aid)
        assert at is not None
        sc = await session.get(m.SessionCandidate, at.session_candidate_id)
        assert sc is not None
        es = await session.get(m.ExamSession, sc.session_id)
        assert es is not None
        await submit(session, SYSTEM, aid, kind="auto", loaded=(at, sc, es))
    return len(ids)
