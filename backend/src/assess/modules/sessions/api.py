"""Exam sessions: scheduling, entries, seats, release and readiness (section 7.3, screens A-13..A-15)."""
from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from fastapi import APIRouter, Response
from pydantic import BaseModel, Field
from sqlalchemy import text

from assess.api.deps import Auth, FlexDate, IfMatch, check_version, set_etag
from assess.integrations import documents
from assess.modules.exam.domain import SESSION
from assess.modules.sessions import service
from assess.shared import access, audit, errors
from assess.shared import models as m
from assess.shared.authz import allowed, authorize
from assess.shared.db import unit_of_work

router = APIRouter(tags=["sessions"])


class SessionIn(BaseModel):
    assessment_id: uuid.UUID
    venue_id: uuid.UUID
    starts_at: datetime
    duration_min: int | None = Field(default=None, ge=5, le=600)
    name: str | None = Field(default=None, max_length=160)
    seb_config_id: uuid.UUID | None = None
    invigilator_ids: list[uuid.UUID] = Field(default_factory=list, max_length=20)
    chief_invigilator_id: uuid.UUID | None = None


class SessionUpdate(BaseModel):
    venue_id: uuid.UUID | None = None
    starts_at: datetime | None = None
    duration_min: int | None = Field(default=None, ge=5, le=600)
    name: str | None = Field(default=None, max_length=160)
    seb_config_id: uuid.UUID | None = None


class EntriesIn(BaseModel):
    add: list[uuid.UUID] = Field(default_factory=list, max_length=2000)
    withdraw: list[uuid.UUID] = Field(default_factory=list, max_length=2000)
    apply_all: bool = False
    reason: str | None = Field(default=None, max_length=2000)


class ReleaseIn(BaseModel):
    paper_id: uuid.UUID | None = None


class SeatIn(BaseModel):
    candidate_id: uuid.UUID
    seat_no: int | None = Field(default=None, ge=1, le=2000)
    workstation_id: uuid.UUID | None = None


class SeatsIn(BaseModel):
    seats: list[SeatIn] = Field(max_length=2000)


class InvigilatorsIn(BaseModel):
    staff: list[dict[str, Any]] = Field(max_length=30)


class ReasonIn(BaseModel):
    reason: str = Field(min_length=5, max_length=2000)


def _iso(v: Any) -> Any:
    return v.isoformat() if isinstance(v, datetime | date) else v


@router.get("/sessions")
async def list_sessions(principal: Auth, on: FlexDate | None = None, status: str | None = None, mine: bool = False,
                        from_: FlexDate | None = None, to: FlexDate | None = None) -> list[dict[str, Any]]:
    """Exam officers see every session; invigilators see only sessions they are assigned to (FR-AP-AD-02)."""
    if not principal.has("exam_officer", "invigilator", "administrator", "hod", "accessibility_officer"):
        raise errors.forbidden("You do not have access to exam sessions.")
    only_mine = mine or not principal.has("exam_officer", "administrator", "hod", "accessibility_officer")
    async with unit_of_work(principal) as s:
        rows = (await s.execute(text(
            "SELECT es.id, es.name, es.starts_at, es.duration_min, es.status, es.started_at, es.closed_at, es.extension_min, "
            "es.package_file_id IS NOT NULL AS package_ready, es.is_practice, a.id AS assessment_id, a.name AS assessment_name, "
            "sj.code AS subject_code, sj.name AS subject_name, v.id AS venue_id, v.name AS venue_name, v.capacity, "
            "(SELECT count(*) FROM assess.session_candidate sc WHERE sc.session_id = es.id AND sc.status <> 'withdrawn') AS candidates, "
            "(SELECT count(*) FROM assess.session_candidate sc WHERE sc.session_id = es.id AND sc.status = 'present') AS present, "
            "(SELECT count(*) FROM assess.attempt at JOIN assess.session_candidate sc ON sc.id = at.session_candidate_id "
            " WHERE sc.session_id = es.id AND at.status IN ('submitted', 'marked')) AS submitted, "
            "(SELECT json_agg(json_build_object('id', st.id, 'name', st.full_name, 'role', ia.role)) FROM assess.invigilator_assignment ia "
            " JOIN core.staff st ON st.id = ia.staff_id WHERE ia.session_id = es.id) AS invigilators "
            "FROM assess.exam_session es JOIN assess.assessment a ON a.id = es.assessment_id JOIN core.subject sj ON sj.id = a.subject_id "
            "JOIN assess.venue v ON v.id = es.venue_id "
            "WHERE (CAST(:on AS date) IS NULL OR (es.starts_at AT TIME ZONE 'Africa/Johannesburg')::date = CAST(:on AS date)) "
            "AND (CAST(:f AS date) IS NULL OR (es.starts_at AT TIME ZONE 'Africa/Johannesburg')::date >= CAST(:f AS date)) "
            "AND (CAST(:t AS date) IS NULL OR (es.starts_at AT TIME ZONE 'Africa/Johannesburg')::date <= CAST(:t AS date)) "
            "AND (CAST(:st AS text) IS NULL OR es.status = CAST(:st AS text)) "
            "AND (NOT :mine OR EXISTS (SELECT 1 FROM assess.invigilator_assignment ia WHERE ia.session_id = es.id AND ia.staff_id = :me)) "
            "ORDER BY es.starts_at, v.name"),
            {"on": on, "f": from_, "t": to, "st": status, "mine": only_mine, "me": principal.id})).mappings().all()
    return [dict(r) for r in rows]


@router.post("/sessions", status_code=201)
async def create_session(body: SessionIn, principal: Auth) -> dict[str, str]:
    errs = service.validate_starts(body.starts_at)
    if errs:
        raise errors.validation_failed(errs[0].message, errors=errs)
    async with unit_of_work(principal) as s:
        sid = await service.create_session(s, principal, body.model_dump())
    return {"id": str(sid)}


@router.get("/sessions/{session_id}")
async def get_session(session_id: uuid.UUID, principal: Auth, response: Response) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        attrs = await access.session_attrs(s, session_id)
        await authorize(principal, "session", "read", session_id, attrs, hide_existence=True)
        es = await s.get(m.ExamSession, session_id)
        assert es is not None
        head = (await s.execute(text(
            "SELECT a.id AS assessment_id, a.name AS assessment_name, a.total_marks, sj.code AS subject_code, sj.name AS subject_name, "
            "v.id AS venue_id, v.name AS venue_name, v.capacity, v.kind AS venue_kind, v.layout_cols, sc.name AS seb_config_name, "
            "p.form_code, pv.version AS paper_version FROM assess.exam_session es JOIN assess.assessment a ON a.id = es.assessment_id "
            "JOIN core.subject sj ON sj.id = a.subject_id JOIN assess.venue v ON v.id = es.venue_id "
            "LEFT JOIN assess.seb_config sc ON sc.id = es.seb_config_id LEFT JOIN assess.paper_version pv ON pv.id = es.paper_version_id "
            "LEFT JOIN assess.paper p ON p.id = pv.paper_id WHERE es.id = :s"), {"s": session_id})).mappings().one()
        cands = (await s.execute(text(
            "SELECT sc.id, sc.student_id, st.student_no, st.first_name || ' ' || st.last_name AS name, sc.candidate_code, sc.seat_no, "
            "sc.status, sc.extra_minutes, sc.entry_source, sc.token_issued_at, sc.token_used_at, w.label AS workstation, "
            "at.id AS attempt_id, at.status AS attempt_status, at.ends_at, at.submitted_at, at.last_seen_at, "
            "(SELECT json_agg(g.effect->>'label') FROM assess.accommodation_grant g WHERE g.session_candidate_id = sc.id) AS accommodations "
            "FROM assess.session_candidate sc JOIN core.student st ON st.id = sc.student_id "
            "LEFT JOIN assess.workstation w ON w.id = sc.workstation_id LEFT JOIN assess.attempt at ON at.session_candidate_id = sc.id "
            "WHERE sc.session_id = :s ORDER BY sc.seat_no NULLS LAST, st.last_name"), {"s": session_id})).mappings().all()
        inv = (await s.execute(text(
            "SELECT st.id, st.full_name AS name, ia.role FROM assess.invigilator_assignment ia JOIN core.staff st ON st.id = ia.staff_id "
            "WHERE ia.session_id = :s ORDER BY ia.role, st.full_name"), {"s": session_id})).mappings().all()
        events = (await s.execute(text(
            "SELECT se.action, se.at, se.reason, se.detail, st.full_name AS actor FROM assess.session_event se "
            "LEFT JOIN core.staff st ON st.id = se.actor_id WHERE se.session_id = :s ORDER BY se.at DESC LIMIT 100"),
            {"s": session_id})).mappings().all()
        can = {a: await allowed(principal, "session", a, session_id, attrs)
               for a in ("update", "import_entries", "release", "control", "attend", "incident", "extend_over_limit")}
    set_etag(response, es.row_version)
    return {"id": str(es.id), "name": es.name, "status": es.status, "starts_at": es.starts_at, "duration_min": es.duration_min,
            "started_at": es.started_at, "paused_at": es.paused_at, "closed_at": es.closed_at, "extension_min": es.extension_min,
            "paused_total_sec": es.paused_total_sec, "key_released_at": es.key_released_at, "row_version": es.row_version,
            "package_ready": es.package_file_id is not None,
            "package_sha256": es.package_sha256.hex() if es.package_sha256 else None, **dict(head),
            "candidates": [dict(c) for c in cands], "invigilators": [dict(i) for i in inv], "events": [dict(e) for e in events],
            "allowed_actions": SESSION.allowed_actions(es.status), "can": can}


@router.put("/sessions/{session_id}")
async def update_session(session_id: uuid.UUID, body: SessionUpdate, principal: Auth, expected: IfMatch) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        await authorize(principal, "session", "update", session_id)
        es = await s.get(m.ExamSession, session_id, with_for_update=True)
        if es is None:
            raise errors.not_found("We could not find that session.")
        check_version(expected, es.row_version)
        if es.status != "scheduled":
            raise errors.state_conflict("Only a scheduled session can be changed. Cancel and reschedule a released session.")
        data = body.model_dump(exclude_none=True)
        if "starts_at" in data:
            errs = service.validate_starts(data["starts_at"])
            if errs:
                raise errors.validation_failed(errs[0].message, errors=errs)
        venue_id = data.get("venue_id", es.venue_id)
        if {"venue_id", "starts_at", "duration_min"} & set(data):
            await service._clash_check(s, venue_id, data.get("starts_at", es.starts_at), data.get("duration_min", es.duration_min), es.id)
        for k, v in data.items():
            setattr(es, k, v)
        await audit.record(s, principal, "session.updated", "session", es.id, detail=body.model_dump(mode="json", exclude_none=True))
        await s.flush()
        return {"row_version": es.row_version}


@router.post("/sessions/{session_id}/cancel")
async def cancel_session(session_id: uuid.UUID, body: ReasonIn, principal: Auth) -> dict[str, str]:
    async with unit_of_work(principal) as s:
        await authorize(principal, "session", "update", session_id)
        es = await s.get(m.ExamSession, session_id, with_for_update=True)
        if es is None:
            raise errors.not_found("We could not find that session.")
        es.status = SESSION.next(es.status, "cancel")
        es.wrapped_key = None  # the data key is destroyed with the session
        s.add(m.SessionEvent(id=uuid.uuid4(), session_id=es.id, action="cancel", reason=body.reason, actor_id=principal.id))
        await audit.record(s, principal, "session.cancelled", "session", es.id, reason=body.reason)
    return {"status": "cancelled"}


@router.get("/sessions/{session_id}/entries/diff")
async def entries_diff(session_id: uuid.UUID, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        await authorize(principal, "session", "import_entries", session_id)
        es = await s.get(m.ExamSession, session_id)
        if es is None:
            raise errors.not_found("We could not find that session.")
        return await service.entries_diff(s, es)


@router.post("/sessions/{session_id}/entries/import")
async def import_entries(session_id: uuid.UUID, body: EntriesIn, principal: Auth) -> dict[str, Any]:
    """Import from the SIS. With apply_all the whole diff is applied; otherwise only the listed students."""
    async with unit_of_work(principal) as s:
        es = await s.get(m.ExamSession, session_id)
        if es is None:
            raise errors.not_found("We could not find that session.")
        add, withdraw = body.add, body.withdraw
        if body.apply_all:
            diff = await service.entries_diff(s, es)
            add = [uuid.UUID(r["student_id"]) for r in diff["add"]]
            withdraw = [uuid.UUID(r["student_id"]) for r in diff["withdraw"]]
        result = await service.apply_entries(s, principal, session_id, add, withdraw, body.reason)
        result["diff"] = await service.entries_diff(s, es)
        return result


@router.put("/sessions/{session_id}/seats")
async def set_seats(session_id: uuid.UUID, body: SeatsIn, principal: Auth) -> dict[str, int]:
    async with unit_of_work(principal) as s:
        await authorize(principal, "session", "update", session_id)
        es = await s.get(m.ExamSession, session_id)
        if es is None or es.status in ("closed", "cancelled"):
            raise errors.state_conflict("The session is closed.")
        seats = [x.seat_no for x in body.seats if x.seat_no is not None]
        if len(seats) != len(set(seats)):
            raise errors.field_error("seats", "DUPLICATE_SEAT", "Two candidates cannot share a seat.")
        for x in body.seats:
            if x.workstation_id:
                ws = await s.get(m.Workstation, x.workstation_id)
                if ws is None or ws.venue_id != es.venue_id:
                    raise errors.field_error("workstation_id", "WRONG_VENUE", "That workstation is not in this venue.")
            await s.execute(text("UPDATE assess.session_candidate SET seat_no = NULL WHERE session_id = :s AND seat_no = :n AND id <> :c"),
                            {"s": es.id, "n": x.seat_no, "c": x.candidate_id})
            await s.execute(text(
                "UPDATE assess.session_candidate SET seat_no = :n, workstation_id = :w WHERE id = :c AND session_id = :s"),
                {"n": x.seat_no, "w": x.workstation_id, "c": x.candidate_id, "s": es.id})
        await audit.record(s, principal, "session.seats_updated", "session", es.id, detail={"count": len(body.seats)})
    return {"updated": len(body.seats)}


@router.put("/sessions/{session_id}/invigilators")
async def set_invigilators(session_id: uuid.UUID, body: InvigilatorsIn, principal: Auth) -> dict[str, int]:
    async with unit_of_work(principal) as s:
        await authorize(principal, "session", "update", session_id)
        chiefs = [x for x in body.staff if x.get("role") == "chief"]
        if len(chiefs) > 1:
            raise errors.field_error("staff", "ONE_CHIEF", "Choose one chief invigilator.")
        await s.execute(text("DELETE FROM assess.invigilator_assignment WHERE session_id = :s"), {"s": session_id})
        for x in body.staff:
            staff_id = uuid.UUID(str(x["staff_id"]))
            role = x.get("role", "invigilator")
            if role not in ("chief", "invigilator", "reader", "scribe"):
                raise errors.field_error("role", "INVALID", "Unknown invigilator role.")
            s.add(m.InvigilatorAssignment(id=uuid.uuid4(), session_id=session_id, staff_id=staff_id, role=role, created_by=principal.id))
        await audit.record(s, principal, "session.invigilators_set", "session", session_id, detail={"count": len(body.staff)})
    return {"assigned": len(body.staff)}


@router.post("/sessions/{session_id}/release")
async def release(session_id: uuid.UUID, body: ReleaseIn, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        return await service.release_paper(s, principal, session_id, body.paper_id)


@router.get("/sessions/{session_id}/readiness")
async def readiness(session_id: uuid.UUID, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        await authorize(principal, "session", "readiness", session_id, await access.session_attrs(s, session_id))
        es = await s.get(m.ExamSession, session_id)
        assert es is not None
        return await service.readiness(s, es)


@router.get("/sessions/{session_id}/admission-letters.pdf")
async def admission_letters(session_id: uuid.UUID, principal: Auth) -> Response:
    """Admission letters with seat number and a QR code for attendance scanning (FR-AP-EX-03)."""
    async with unit_of_work(principal) as s:
        await authorize(principal, "session", "read", session_id, await access.session_attrs(s, session_id))
        es = await s.get(m.ExamSession, session_id)
        assert es is not None
        head = (await s.execute(text(
            "SELECT a.name AS assessment, sj.code, sj.name AS subject, v.name AS venue FROM assess.exam_session es "
            "JOIN assess.assessment a ON a.id = es.assessment_id JOIN core.subject sj ON sj.id = a.subject_id "
            "JOIN assess.venue v ON v.id = es.venue_id WHERE es.id = :s"), {"s": session_id})).mappings().one()
        rows = (await s.execute(text(
            "SELECT st.student_no, st.first_name || ' ' || st.last_name AS name, sc.candidate_code, sc.seat_no, "
            "(SELECT string_agg(g.effect->>'label', ', ') FROM assess.accommodation_grant g WHERE g.session_candidate_id = sc.id) AS adjustments "
            "FROM assess.session_candidate sc JOIN core.student st ON st.id = sc.student_id WHERE sc.session_id = :s "
            "AND sc.status <> 'withdrawn' ORDER BY sc.seat_no NULLS LAST, st.last_name"), {"s": session_id})).mappings().all()
        letters = [{**dict(r), "qr": documents.qr_data_uri(f"AP:{session_id}:{r['candidate_code']}")} for r in rows]
        await audit.record(s, principal, "session.admission_letters", "session", session_id, detail={"count": len(letters)})
    from assess.shared.clock import SAST

    pdf = documents.render_pdf("admission_letters.html", session=es, head=head, letters=letters, tz=SAST)
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="admission-{head["code"]}-{es.starts_at:%Y%m%d}.pdf"'})


@router.get("/venues/{venue_id}/workstations")
async def workstations(venue_id: uuid.UUID, principal: Auth) -> list[dict[str, Any]]:
    if not principal.has("exam_officer", "invigilator", "administrator"):
        raise errors.forbidden()
    async with unit_of_work(principal) as s:
        rows = (await s.execute(text(
            "SELECT id, label, seat_no, active, last_readiness_at, readiness FROM assess.workstation WHERE venue_id = :v "
            "ORDER BY seat_no NULLS LAST, label"), {"v": venue_id})).mappings().all()
    return [dict(r) for r in rows]


@router.get("/me/exams")
async def my_exams(principal: Auth) -> list[dict[str, Any]]:
    """The student's timetable: entered sessions with venue, seat, effective duration and accommodations."""
    if principal.kind != "student":
        raise errors.forbidden("This is the student timetable.")
    async with unit_of_work(principal) as s:
        rows = (await s.execute(text(
            "SELECT es.id, es.starts_at, es.duration_min, es.status, es.extension_min, a.name AS assessment_name, a.total_marks, "
            "sj.code AS subject_code, sj.name AS subject_name, v.name AS venue_name, c.name AS campus, sc.seat_no, sc.candidate_code, "
            "sc.status AS candidate_status, sc.extra_minutes, at.status AS attempt_status, at.submitted_at, at.receipt_ref, "
            "(SELECT coalesce(json_agg(ag.effect->>'label'), '[]'::json) FROM assess.accommodation_grant ag "
            " WHERE ag.session_candidate_id = sc.id) AS accommodations "
            "FROM assess.session_candidate sc JOIN assess.exam_session es ON es.id = sc.session_id "
            "JOIN assess.assessment a ON a.id = es.assessment_id JOIN core.subject sj ON sj.id = a.subject_id "
            "JOIN assess.venue v ON v.id = es.venue_id JOIN core.campus c ON c.id = v.campus_id "
            "LEFT JOIN assess.attempt at ON at.session_candidate_id = sc.id "
            "WHERE sc.student_id = :me AND sc.status <> 'withdrawn' AND es.status <> 'cancelled' ORDER BY es.starts_at"),
            {"me": principal.student_id})).mappings().all()
    return [{**dict(r), "total_minutes": int(r["duration_min"]) + int(r["extra_minutes"] or 0) + int(r["extension_min"] or 0)}
            for r in rows]
