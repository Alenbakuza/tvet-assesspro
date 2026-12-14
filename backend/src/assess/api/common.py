"""Cross-cutting endpoints: current user, reference data, notifications, files and development helpers."""
from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, File, Form, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import text

from assess.api.deps import Auth
from assess.integrations import documents, notify
from assess.settings import get_settings
from assess.shared import audit, errors, params
from assess.shared.auth import STAFF_ROLES, issue_dev_token
from assess.shared.db import unit_of_work

router = APIRouter(tags=["platform"])
dev = APIRouter(prefix="/dev", tags=["development only"])


@router.get("/me")
async def me(p: Auth) -> dict[str, Any]:
    async with unit_of_work(p) as s:
        subjects = [dict(r) for r in (await s.execute(text(
            "SELECT id, code, name FROM core.subject WHERE id = ANY(:ids) ORDER BY code"), {"ids": p.subject_ids})).mappings().all()]
        student = None
        if p.student_id:
            student = dict((await s.execute(text(
                "SELECT st.student_no, st.first_name, st.last_name, c.name AS campus, pr.name AS programme FROM core.student st "
                "JOIN core.campus c ON c.id = st.campus_id JOIN core.programme pr ON pr.id = st.programme_id WHERE st.id = :id"),
                {"id": p.student_id})).mappings().one())
        unread = (await s.execute(text("SELECT count(*) FROM core.notification WHERE person_id = :p AND read_at IS NULL"),
                                  {"p": p.student_id or p.id})).scalar()
    return {"id": p.id, "kind": p.kind, "roles": sorted(p.roles), "display_name": p.display_name, "department": p.department,
            "subjects": subjects, "student": student, "locale": p.locale, "unread_notifications": unread}


@router.get("/config")
async def config() -> dict[str, Any]:
    async with unit_of_work(None) as s:
        vals = await params.get_many(s, ["exam.autosave_seconds", "exam.offline_max_minutes", "exam.grace_seconds", "appeal.window_days",
                                         "token.ttl_minutes"])
    st = get_settings()
    return {"college_name": st.college_name, "timezone": st.timezone, "seb_enforced": st.seb_enforce, "params": vals,
            "dev_sign_in": st.expose_dev_endpoints and not st.is_production}


@router.get("/reference/subjects")
async def subjects(p: Auth) -> list[dict[str, Any]]:
    async with unit_of_work(p) as s:
        rows = (await s.execute(text(
            "SELECT sj.id, sj.code, sj.name, sj.level, sj.department, sj.requires_external_moderation, pr.name AS programme "
            "FROM core.subject sj LEFT JOIN core.programme pr ON pr.id = sj.programme_id ORDER BY sj.code"))).mappings().all()
    return [dict(r) for r in rows]


@router.get("/reference/periods")
async def periods(p: Auth) -> list[dict[str, Any]]:
    async with unit_of_work(p) as s:
        rows = (await s.execute(text("SELECT id, name, starts_on, ends_on, (current_date BETWEEN starts_on AND ends_on) AS current "
                                     "FROM core.academic_period ORDER BY starts_on DESC"))).mappings().all()
    return [dict(r) for r in rows]


@router.get("/reference/campuses")
async def campuses(p: Auth) -> list[dict[str, Any]]:
    async with unit_of_work(p) as s:
        rows = (await s.execute(text("SELECT id, code, name FROM core.campus ORDER BY name"))).mappings().all()
    return [dict(r) for r in rows]


@router.get("/reference/staff")
async def staff(p: Auth, role: str | None = None, subject_id: uuid.UUID | None = None) -> list[dict[str, Any]]:
    """Staff picker for assigning moderators, markers and invigilators. Staff only."""
    if not p.is_staff:
        raise errors.forbidden()
    async with unit_of_work(p) as s:
        rows = (await s.execute(text(
            "SELECT id, full_name, staff_no, roles, department, access_expires_at FROM core.staff WHERE active "
            "AND (CAST(:r AS text) IS NULL OR CAST(:r AS text) = ANY(roles)) "
            "AND (CAST(:s AS uuid) IS NULL OR CAST(:s AS uuid) = ANY(subject_ids) OR 'external_moderator' = ANY(roles)) "
            "ORDER BY full_name"), {"r": role, "s": subject_id})).mappings().all()
    return [dict(r) for r in rows]


@router.get("/reference/students")
async def students(p: Auth, q: str = Query(min_length=2, max_length=60)) -> list[dict[str, Any]]:
    if not p.has("accessibility_officer", "exam_officer", "integrity_officer", "hod"):
        raise errors.forbidden()
    async with unit_of_work(p) as s:
        rows = (await s.execute(text(
            "SELECT st.id, st.student_no, st.first_name || ' ' || st.last_name AS name, c.name AS campus FROM core.student st "
            "JOIN core.campus c ON c.id = st.campus_id WHERE st.student_no ILIKE :q || '%' OR (st.first_name || ' ' || st.last_name) "
            "ILIKE '%' || :q || '%' ORDER BY st.last_name LIMIT 20"), {"q": q})).mappings().all()
    return [dict(r) for r in rows]


@router.get("/reference/venues")
async def venues(p: Auth) -> list[dict[str, Any]]:
    async with unit_of_work(p) as s:
        rows = (await s.execute(text(
            "SELECT v.id, v.name, v.kind, v.capacity, v.accessible, c.name AS campus FROM assess.venue v JOIN core.campus c ON c.id = v.campus_id "
            "WHERE v.active ORDER BY c.name, v.name"))).mappings().all()
    return [dict(r) for r in rows]


@router.get("/me/notifications")
async def notifications(p: Auth, limit: int = 30) -> dict[str, Any]:
    async with unit_of_work(p) as s:
        rows = (await s.execute(text(
            "SELECT id, template_id, params, priority, link, created_at, read_at FROM core.notification WHERE person_id = :p "
            "ORDER BY created_at DESC LIMIT :l"), {"p": p.student_id or p.id, "l": min(limit, 100)})).mappings().all()
    return {"items": [dict(r) | {"text": notify.render(r["template_id"], r["params"])} for r in rows],
            "unread": sum(1 for r in rows if r["read_at"] is None)}


@router.post("/me/notifications/read-all")
async def read_all(p: Auth) -> dict[str, bool]:
    async with unit_of_work(p) as s:
        await s.execute(text("UPDATE core.notification SET read_at = now() WHERE person_id = :p AND read_at IS NULL"),
                        {"p": p.student_id or p.id})
    return {"ok": True}


@router.post("/uploads", status_code=201)
async def upload(p: Auth, file: UploadFile = File(...), purpose: str = Form("evidence")) -> dict[str, Any]:
    """Locally one multipart call stands in for the pre-signed upload and /complete (section 7.1); the
    response comes back only after the scan."""
    data = await file.read(get_settings().max_upload_bytes + 1)
    async with unit_of_work(p) as s:
        fid = await documents.store(s, content=data, filename=file.filename or "upload", content_type=file.content_type or "",
                                    owner_id=p.student_id or p.id, classification="restricted" if purpose == "evidence" else "confidential",
                                    retention_class=purpose[:30])
        await audit.record(s, p, "file.uploaded", "file", fid, detail={"purpose": purpose, "type": file.content_type})
    return {"file_id": str(fid), "filename": file.filename, "size_bytes": len(data)}


@router.post("/files/{file_id}/link")
async def file_link(file_id: uuid.UUID, p: Auth) -> dict[str, Any]:
    """Short-lived download link. Owners, and staff whose screens already authorised the record, may read."""
    async with unit_of_work(p) as s:
        owner = (await s.execute(text("SELECT owner_id FROM core.file WHERE id = :f"), {"f": file_id})).first()
        if owner is None:
            raise errors.not_found("We could not find that file.")
        if owner[0] not in (p.id, p.student_id) and not p.has("accessibility_officer", "integrity_officer", "hod", "exam_officer"):
            raise errors.not_found("We could not find that file.")
        await audit.record(s, p, "file.link_issued", "file", file_id)
    return {"url": documents.signed_link(file_id), "expires_in_seconds": 300}


@router.get("/files/{file_id}")
async def download(file_id: uuid.UUID, exp: int = Query(...), sig: str = Query(...)) -> Response:
    if not documents.verify_link(file_id, exp, sig):
        raise errors.forbidden("This link has expired.")
    async with unit_of_work(None) as s:
        meta, data = await documents.read(s, file_id)
    return Response(data, media_type=meta["content_type"], headers={
        "Content-Disposition": f'attachment; filename="{meta["filename"]}"', "Cache-Control": "private, no-store"})


class DevTokenIn(BaseModel):
    person_id: uuid.UUID
    kind: str


@dev.get("/users")
async def dev_users() -> dict[str, Any]:
    async with unit_of_work(None) as s:
        staff_rows = (await s.execute(text(
            "SELECT id, full_name AS name, roles, department FROM core.staff WHERE active ORDER BY full_name"))).mappings().all()
        student_rows = (await s.execute(text(
            "SELECT st.id, st.first_name || ' ' || st.last_name AS name, st.student_no, p.name AS programme FROM core.student st "
            "JOIN core.programme p ON p.id = st.programme_id ORDER BY st.student_no LIMIT 30"))).mappings().all()
    return {"staff": [dict(r) | {"kind": "staff"} for r in staff_rows], "students": [dict(r) | {"kind": "student"} for r in student_rows]}


@dev.post("/token")
async def dev_token(body: DevTokenIn) -> dict[str, Any]:
    async with unit_of_work(None) as s:
        if body.kind == "staff":
            roles = (await s.execute(text("SELECT roles FROM core.staff WHERE id = :id AND active"), {"id": body.person_id})).scalar()
        elif body.kind == "student":
            roles = ["student"] if (await s.execute(text("SELECT 1 FROM core.student WHERE id = :id"), {"id": body.person_id})).first() else None
        else:
            roles = None
    if roles is None:
        raise errors.not_found("Unknown user.")
    return {"access_token": issue_dev_token(body.person_id, body.kind, [r for r in roles if r in STAFF_ROLES | {"student"}]),
            "token_type": "Bearer"}


@dev.get("/inbox")
async def dev_inbox(limit: int = 50) -> dict[str, Any]:
    async with unit_of_work(None) as s:
        rows = (await s.execute(text(
            "SELECT n.id, n.person_id, n.person_kind, n.template_id, n.params, n.priority, n.created_at, "
            "coalesce(st.full_name, stu.first_name || ' ' || stu.last_name) AS recipient FROM core.notification n "
            "LEFT JOIN core.staff st ON st.id = n.person_id LEFT JOIN core.student stu ON stu.id = n.person_id "
            "ORDER BY n.created_at DESC LIMIT :l"), {"l": min(limit, 200)})).mappings().all()
    return {"items": [dict(r) | {"text": notify.render(r["template_id"], r["params"])} for r in rows]}


@dev.get("/seb-hash")
async def seb_hash(url: str, config_id: uuid.UUID) -> dict[str, str]:
    """Development stand-in for the Safe Exam Browser: computes the request hash the browser would send."""
    from assess.modules.exam.domain import seb_request_hash
    from assess.shared import models as m

    async with unit_of_work(None) as s:
        cfg = await s.get(m.SebConfig, config_id)
        if cfg is None:
            raise errors.not_found("Unknown configuration.")
    return {"hash": seb_request_hash(url, cfg.browser_exam_key.hex())}


@router.get("/me/worklist-counts")
async def worklist_counts(p: Auth) -> dict[str, int]:
    """Badge counts for the console navigation: only work that waits on this person."""
    if not p.is_staff:
        raise errors.forbidden()
    has = p.has
    q = {
        "items_to_review": (has("moderator", "hod"),
                            "SELECT count(*) FROM assess.question q JOIN assess.question_bank b ON b.id = q.bank_id "
                            "WHERE q.status = 'in_review' AND b.subject_id = ANY(:subs) AND q.author_id <> :me"),
        "moderation": (True, "SELECT count(*) FROM assess.moderation_review WHERE moderator_id = :me AND status <> 'completed'"),
        "marking": (True, "SELECT count(*) FROM assess.marking_assignment WHERE marker_id = :me AND status <> 'done'"),
        "discrepancies": (has("hod", "exam_officer"),
                          "SELECT count(*) FROM assess.discrepancy d JOIN assess.marking_batch b ON b.id = d.batch_id "
                          "JOIN assess.assessment a ON a.id = b.assessment_id JOIN core.subject sj ON sj.id = a.subject_id "
                          "WHERE d.status = 'open' AND (:exo OR sj.department = :dept)"),
        "appeals": (has("hod", "exam_officer"),
                    "SELECT count(*) FROM assess.appeal ap JOIN assess.result r ON r.id = ap.result_id "
                    "JOIN assess.assessment a ON a.id = r.assessment_id JOIN core.subject sj ON sj.id = a.subject_id "
                    "WHERE (:exo AND ap.status = 'submitted') OR (sj.department = :dept AND ap.status IN ('accepted', 'decision_pending'))"),
        "accommodations": (has("accessibility_officer"), "SELECT count(*) FROM assess.accommodation WHERE status = 'pending'"),
        "cases": (has("integrity_officer"), "SELECT count(*) FROM assess.integrity_case WHERE status IN ('open', 'investigating', 'hearing')"),
        "alerts": (has("invigilator", "exam_officer"),
                   "SELECT count(*) FROM assess.monitor_alert ma JOIN assess.exam_session es ON es.id = ma.session_id "
                   "WHERE ma.acknowledged_at IS NULL AND es.status IN ('open', 'started', 'paused') AND (:exo OR EXISTS ("
                   "SELECT 1 FROM assess.invigilator_assignment ia WHERE ia.session_id = es.id AND ia.staff_id = :me))"),
    }
    params = {"me": p.id, "subs": p.subject_ids, "dept": p.department or "", "exo": has("exam_officer")}
    out: dict[str, int] = {}
    async with unit_of_work(p) as s:
        for key, (applies, sql) in q.items():
            out[key] = int((await s.execute(text(sql), params)).scalar() or 0) if applies else 0
    return out
