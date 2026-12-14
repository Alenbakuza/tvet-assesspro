"""Scheduling, entries, accommodations applied to candidates, and paper release (FR-AP-EX-01..03, EX-06,
FR-AP-AC-02, ADR-AP-02)."""
from __future__ import annotations

import base64
import json
import uuid
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from assess.integrations import documents, kms
from assess.integrations.sis import get_sis
from assess.modules.exam.domain import SESSION, accommodation_minutes
from assess.modules.papers import domain as pd
from assess.modules.papers.service import paper_content
from assess.shared import access, audit, errors, events
from assess.shared import models as m
from assess.shared.auth import Principal
from assess.shared.authz import authorize
from assess.shared.clock import utcnow
from assess.shared.crypto import sha256_bytes
from assess.shared.errors import FieldError
from assess.shared.ids import random_code, uuid7


async def _clash_check(session: AsyncSession, venue_id: uuid.UUID, starts_at: datetime, duration_min: int,
                       exclude: uuid.UUID | None = None) -> None:
    end = starts_at + timedelta(minutes=duration_min)
    clash = (await session.execute(text(
        "SELECT name FROM assess.exam_session WHERE venue_id = :v AND status NOT IN ('cancelled', 'closed') "
        "AND (CAST(:ex AS uuid) IS NULL OR id <> CAST(:ex AS uuid)) "
        "AND tstzrange(starts_at, starts_at + make_interval(mins => duration_min + 60)) && tstzrange(:s, :e)"),
        {"v": venue_id, "s": starts_at, "e": end, "ex": exclude})).scalar()
    if clash:
        raise errors.field_error("starts_at", "VENUE_CLASH", f"The venue is already booked for {clash} at that time.")


async def create_session(session: AsyncSession, actor: Principal, body: dict[str, Any]) -> uuid.UUID:
    await authorize(actor, "session", "create")
    a = await session.get(m.Assessment, body["assessment_id"])
    venue = await session.get(m.Venue, body["venue_id"])
    if a is None or venue is None or not venue.active:
        raise errors.validation_failed("Choose an assessment and an active venue.")
    duration = int(body.get("duration_min") or a.duration_min or 0)
    if duration <= 0:
        raise errors.field_error("duration_min", "REQUIRED", "Enter the duration.")
    await _clash_check(session, venue.id, body["starts_at"], duration)
    es = m.ExamSession(id=uuid7(), assessment_id=a.id, venue_id=venue.id, starts_at=body["starts_at"], duration_min=duration,
                       status="scheduled", name=body.get("name") or f"{a.name} · {venue.name}",
                       seb_config_id=body.get("seb_config_id"), created_by=actor.id)
    session.add(es)
    await session.flush()
    for sid in body.get("invigilator_ids") or []:
        session.add(m.InvigilatorAssignment(id=uuid7(), session_id=es.id, staff_id=sid, role="invigilator", created_by=actor.id))
    if body.get("chief_invigilator_id"):
        session.add(m.InvigilatorAssignment(id=uuid7(), session_id=es.id, staff_id=body["chief_invigilator_id"], role="chief",
                                            created_by=actor.id))
    a.status = pd.ASSESSMENT.next(a.status, "schedule") if a.status in ("planned", "paper_in_progress", "scheduled") else a.status
    await audit.record(session, actor, "session.created", "session", es.id, detail={"venue": venue.name})
    return es.id


async def entries_diff(session: AsyncSession, es: m.ExamSession) -> dict[str, Any]:
    a = await session.get(m.Assessment, es.assessment_id)
    assert a is not None
    entries = await get_sis().entries(session, a.subject_id, a.period_id)
    current = {r[0]: r[1] for r in (await session.execute(text(
        "SELECT student_id, status FROM assess.session_candidate WHERE session_id = :s"), {"s": es.id})).all()}
    # Students entered for another session of the same assessment are not new entries here.
    elsewhere = set((await session.execute(text(
        "SELECT sc.student_id FROM assess.session_candidate sc JOIN assess.exam_session es ON es.id = sc.session_id "
        "WHERE es.assessment_id = :a AND es.id <> :s AND es.status <> 'cancelled' AND sc.status <> 'withdrawn'"),
        {"a": a.id, "s": es.id})).scalars())
    names = {r[0]: (r[1], r[2]) for r in (await session.execute(text(
        "SELECT id, student_no, first_name || ' ' || last_name FROM core.student WHERE id = ANY(:ids)"),
        {"ids": [e.student_id for e in entries] + list(current)})).all()}
    add = [e for e in entries if e.status == "enrolled" and e.student_id not in current and e.student_id not in elsewhere]
    withdraw = [e for e in entries if e.status == "withdrawn" and current.get(e.student_id) in ("entered",)]
    unknown = [sid for sid in current if sid not in {e.student_id for e in entries} and current[sid] != "withdrawn"]
    def row(sid: uuid.UUID) -> dict[str, Any]:
        n = names.get(sid, ("?", "?"))
        return {"student_id": str(sid), "student_no": n[0], "name": n[1]}
    return {"add": [row(e.student_id) for e in add], "withdraw": [row(e.student_id) for e in withdraw],
            "not_in_sis": [row(sid) for sid in unknown], "unchanged": len(current) - len(withdraw)}


async def apply_entries(session: AsyncSession, actor: Principal, session_id: uuid.UUID, add: list[uuid.UUID],
                        withdraw: list[uuid.UUID], approved_reason: str | None) -> dict[str, Any]:
    """FR-AP-EX-02: late entries and withdrawals are applied with approval (the exam officer's action
    with a reason once the session is released)."""
    await authorize(actor, "session", "import_entries", session_id)
    es = await session.get(m.ExamSession, session_id, with_for_update=True)
    if es is None:
        raise errors.not_found("We could not find that session.")
    if es.status in ("closed", "cancelled"):
        raise errors.state_conflict("The session is closed.")
    late = es.status != "scheduled"
    if late and not (approved_reason or "").strip():
        raise errors.field_error("reason", "REQUIRED", "Give a reason for a late entry or withdrawal.")
    venue = await session.get(m.Venue, es.venue_id)
    assert venue is not None
    count = (await session.execute(text("SELECT count(*) FROM assess.session_candidate WHERE session_id = :s AND status <> 'withdrawn'"),
                                   {"s": es.id})).scalar() or 0
    if count + len(add) > venue.capacity:
        raise errors.field_error("add", "CAPACITY", f"{venue.name} seats {venue.capacity}; this would make {count + len(add)}.")
    # A candidate cannot be in two overlapping sessions (FR-AP-EX-01).
    if add:
        overlap = (await session.execute(text(
            "SELECT s.student_no FROM assess.session_candidate sc JOIN assess.exam_session o ON o.id = sc.session_id "
            "JOIN core.student s ON s.id = sc.student_id WHERE sc.student_id = ANY(:ids) AND sc.status <> 'withdrawn' "
            "AND o.id <> :me AND o.status NOT IN ('cancelled') AND tstzrange(o.starts_at, o.starts_at + make_interval(mins => o.duration_min)) "
            "&& tstzrange(:st, :en) LIMIT 1"),
            {"ids": add, "me": es.id, "st": es.starts_at, "en": es.starts_at + timedelta(minutes=es.duration_min)})).scalar()
        if overlap:
            raise errors.field_error("add", "CANDIDATE_CLASH", f"Student {overlap} is already in an overlapping session.")
    used_codes = set((await session.execute(text("SELECT candidate_code FROM assess.session_candidate WHERE session_id = :s"),
                                            {"s": es.id})).scalars())
    seats_taken = set((await session.execute(text("SELECT seat_no FROM assess.session_candidate WHERE session_id = :s AND seat_no IS NOT NULL"),
                                             {"s": es.id})).scalars())
    seat = 1
    for sid in add:
        code = random_code(8)
        while code in used_codes:
            code = random_code(8)
        used_codes.add(code)
        while seat in seats_taken:
            seat += 1
        seats_taken.add(seat)
        session.add(m.SessionCandidate(id=uuid7(), session_id=es.id, student_id=sid, candidate_code=code, seat_no=seat,
                                       status="entered", entry_source="late_entry" if late else "sis", created_by=actor.id))
    await session.flush()
    if withdraw:
        await session.execute(text(
            "UPDATE assess.session_candidate SET status = 'withdrawn' WHERE session_id = :s AND student_id = ANY(:ids) AND status = 'entered'"),
            {"s": es.id, "ids": withdraw})
    applied = await apply_accommodations(session, es)
    await audit.record(session, actor, "session.entries_applied", "session", es.id,
                       detail={"added": len(add), "withdrawn": len(withdraw), "late": late}, reason=approved_reason)
    return {"added": len(add), "withdrawn": len(withdraw), "accommodations_applied": applied}


async def apply_accommodations(session: AsyncSession, es: m.ExamSession) -> int:
    """FR-AP-AC-02 / EX-10: active accommodations valid on the session date apply automatically. The grant
    stores only the effect (for example +25% time); never the reason."""
    rows = (await session.execute(text(
        "SELECT sc.id AS cid, ac.id AS aid, ac.kind, ac.value FROM assess.session_candidate sc "
        "JOIN assess.accommodation ac ON ac.student_id = sc.student_id WHERE sc.session_id = :s AND sc.status <> 'withdrawn' "
        "AND ac.status = 'active' AND ac.valid_from <= CAST(:d AS date) AND (ac.valid_to IS NULL OR ac.valid_to >= CAST(:d AS date))"),
        {"s": es.id, "d": es.starts_at.date()})).mappings().all()
    await session.execute(text(
        "DELETE FROM assess.accommodation_grant WHERE session_candidate_id IN (SELECT id FROM assess.session_candidate WHERE session_id = :s)"),
        {"s": es.id})
    extra: dict[uuid.UUID, int] = {}
    for r in rows:
        effect = effect_of(r["kind"], r["value"] or {})
        session.add(m.AccommodationGrant(id=uuid7(), session_candidate_id=r["cid"], accommodation_id=r["aid"], effect=effect))
        if effect.get("extra_time_pct"):
            extra[r["cid"]] = max(extra.get(r["cid"], 0), accommodation_minutes(es.duration_min, effect["extra_time_pct"]))
        if effect.get("rest_break_min"):
            extra[r["cid"]] = extra.get(r["cid"], 0) + int(effect["rest_break_min"])
    await session.execute(text("UPDATE assess.session_candidate SET extra_minutes = 0 WHERE session_id = :s"), {"s": es.id})
    for cid, mins in extra.items():
        await session.execute(text("UPDATE assess.session_candidate SET extra_minutes = :m WHERE id = :c"), {"m": mins, "c": cid})
    return len(rows)


def effect_of(kind: str, value: dict[str, Any]) -> dict[str, Any]:
    if kind == "extra_time":
        pct = int(value.get("pct", 25))
        return {"extra_time_pct": pct, "label": f"+{pct}% time"}
    if kind == "rest_breaks":
        mins = int(value.get("minutes", 10))
        return {"rest_break_min": mins, "label": f"Rest breaks ({mins} min)"}
    labels = {"reader": "Reader", "scribe": "Scribe", "large_font": "Large font", "high_contrast": "High contrast",
              "screen_reader": "Screen reader", "separate_venue": "Separate venue", "other": "Other adjustment"}
    eff: dict[str, Any] = {"label": labels.get(kind, kind)}
    if kind == "large_font":
        eff["font_scale"] = float(value.get("scale", 1.5))
    if kind == "high_contrast":
        eff["high_contrast"] = True
    if kind == "screen_reader":
        eff["screen_reader"] = True
    if kind in ("reader", "scribe"):
        eff["support_person"] = kind
    return eff


async def release_paper(session: AsyncSession, actor: Principal, session_id: uuid.UUID, paper_id: uuid.UUID | None) -> dict[str, Any]:
    """ADR-AP-02: build the candidate package, encrypt it with a new per-session data key, store it and
    keep only the wrapped key. The key itself is released later, after the invigilator starts the session."""
    await authorize(actor, "session", "release", session_id)
    es = await session.get(m.ExamSession, session_id, with_for_update=True)
    if es is None:
        raise errors.not_found("We could not find that session.")
    a = await session.get(m.Assessment, es.assessment_id)
    assert a is not None
    paper = None
    if paper_id:
        paper = await session.get(m.Paper, paper_id)
    else:
        paper = (await session.execute(select(m.Paper).where(m.Paper.assessment_id == a.id, m.Paper.status.in_(["approved", "released"]))
                                       .order_by(m.Paper.form_code).limit(1))).scalar()
    if paper is None or paper.assessment_id != a.id:
        raise errors.paper_not_released("No approved paper exists for this assessment.")
    await authorize(actor, "paper", "release", paper.id, await access.paper(session, paper.id))
    if paper.status not in ("approved", "released"):
        raise errors.paper_not_released("The paper has not completed approval (author, moderators and head of department).")
    pv = await session.get(m.PaperVersion, paper.current_version_id)
    assert pv is not None
    if not pv.memo_complete:
        raise errors.paper_not_released("A paper cannot be released without a memorandum.")
    if es.status not in ("scheduled", "released"):
        raise errors.state_conflict("The session has already started or closed.")
    items = await paper_content(session, pv.id, include_keys=False)
    for it in items:
        for k in ("item_status", "question_id", "topic", "outcome_code", "cognitive_level", "time_est_sec"):
            it.pop(k, None)
    package = {"format": "assesspro.package/1", "session_id": str(es.id), "paper_version_id": str(pv.id),
               "subject": (await access.subject(session, a.subject_id))["name"], "assessment": a.name,
               "total_marks": str(a.total_marks), "duration_min": es.duration_min,
               "instructions_html": pv.instructions_html, "permitted_tools": list(pv.permitted_tools or []),
               "allow_paste": bool((a.config or {}).get("allow_paste", False)), "items": items}
    plaintext = json.dumps(package, default=str, separators=(",", ":")).encode()
    client = kms.get_kms()
    key, wrapped = client.generate_data_key()
    nonce, ct = kms.encrypt_package(key, plaintext, str(es.id))
    blob = json.dumps({"alg": "A256GCM", "nonce": base64.b64encode(nonce).decode(), "aad": str(es.id),
                       "ciphertext": base64.b64encode(ct).decode()}).encode()
    file_id = await documents.store(session, content=blob, filename=f"package-{es.id}.json", content_type="application/json",
                                    owner_id=None, classification="restricted", retention_class="exam_package", check=False)
    es.paper_version_id, es.wrapped_key, es.package_file_id = pv.id, wrapped, file_id
    es.package_object, es.package_sha256 = f"files/{file_id}", sha256_bytes(blob)
    es.status = SESSION.next(es.status, "release")
    first_release = paper.status == "approved"
    paper.status = pd.PAPER.next(paper.status, "release")
    # Items used in a released paper are frozen (BR-AP-01).
    await session.execute(text(
        "UPDATE assess.question SET status = 'in_use' WHERE status = 'approved' AND id IN (SELECT v.question_id FROM assess.paper_item pi "
        "JOIN assess.question_version v ON v.id = pi.question_version_id WHERE pi.paper_version_id = :pv)"), {"pv": pv.id})
    # Candidate attempts get their reproducible forms now (FR-AP-BP-04).
    await audit.record(session, actor, "paper.released", "session", es.id,
                       detail={"paper_version": str(pv.id), "package_sha256": es.package_sha256.hex()[:16], "kms_key": client.__class__.__name__})
    if first_release:
        await events.publish(session, actor, "assess.paper.released", pv.id, {"paper_version_id": pv.id, "session_ids": [es.id]})
    return {"status": es.status, "package_sha256": es.package_sha256.hex(), "items": len(items)}


async def readiness(session: AsyncSession, es: m.ExamSession) -> dict[str, Any]:
    rows = (await session.execute(text(
        "SELECT id, label, seat_no, last_readiness_at, readiness FROM assess.workstation WHERE venue_id = :v AND active ORDER BY seat_no, label"),
        {"v": es.venue_id})).mappings().all()
    out = []
    fresh = utcnow() - timedelta(hours=2)
    for r in rows:
        checks = r["readiness"] or {}
        ok = bool(checks) and all(v.get("ok") for v in checks.values() if isinstance(v, dict))
        stale = r["last_readiness_at"] is None or r["last_readiness_at"] < fresh
        out.append({"id": str(r["id"]), "label": r["label"], "seat_no": r["seat_no"], "checked_at": r["last_readiness_at"],
                    "checks": checks, "status": "not_checked" if not checks else ("stale" if stale else ("pass" if ok else "fail"))})
    summary = {k: sum(1 for x in out if x["status"] == k) for k in ("pass", "fail", "stale", "not_checked")}
    return {"workstations": out, "summary": summary, "package_ready": es.package_file_id is not None}


def validate_starts(starts_at: datetime) -> list[FieldError]:
    if starts_at.tzinfo is None:
        return [FieldError("starts_at", "TIMEZONE", "Give the start time with a time zone.")]
    return []
