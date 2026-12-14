"""Results, release, corrections, mark sheets and students' own results (section 7.3, screens R-01..R-05, S-03)."""
from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any, Literal

from fastapi import APIRouter, Response
from pydantic import BaseModel, Field
from sqlalchemy import text

from assess.api.deps import Auth
from assess.modules.appeals.domain import in_window, window
from assess.modules.results import service
from assess.shared import access, errors, params
from assess.shared import models as m
from assess.shared.authz import authorize
from assess.shared.clock import utcnow
from assess.shared.db import unit_of_work

router = APIRouter(tags=["results"])


class ComputeIn(BaseModel):
    dry_run: bool = True


class CorrectionIn(BaseModel):
    raw_marks: Decimal = Field(ge=0)
    reason_code: Literal["marking_error", "transcription", "appeal", "moderation", "administrative"]
    note: str = Field(min_length=5, max_length=2000)


class DecisionIn(BaseModel):
    approve: bool
    note: str | None = Field(default=None, max_length=2000)


@router.post("/assessments/{assessment_id}/results/compute")
async def compute(assessment_id: uuid.UUID, body: ComputeIn, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        return await service.compute(s, principal, assessment_id, body.dry_run)


@router.get("/assessments/{assessment_id}/results/reconciliation")
async def reconciliation(assessment_id: uuid.UUID, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        attrs = await access.assessment(s, assessment_id)
        if not principal.has("hod", "exam_officer"):
            raise errors.forbidden()
        await authorize(principal, "result", "read", assessment_id, attrs)
        return await service.reconciliation(s, assessment_id)


@router.get("/assessments/{assessment_id}/results")
async def results(assessment_id: uuid.UUID, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        attrs = await access.assessment(s, assessment_id)
        await authorize(principal, "result", "read", assessment_id, attrs)
        rows = (await s.execute(text(
            "SELECT r.id, r.student_id, st.student_no, st.first_name || ' ' || st.last_name AS name, r.raw_marks, r.percentage, r.symbol, "
            "r.status, r.hold_reason, r.released_at, r.components, "
            "(SELECT rc.status FROM assess.result_correction rc WHERE rc.result_id = r.id ORDER BY rc.created_at DESC LIMIT 1) AS correction, "
            "(SELECT ap.status FROM assess.appeal ap WHERE ap.result_id = r.id ORDER BY ap.submitted_at DESC LIMIT 1) AS appeal "
            "FROM assess.result r JOIN core.student st ON st.id = r.student_id WHERE r.assessment_id = :a ORDER BY st.student_no"),
            {"a": assessment_id})).mappings().all()
        batch = (await s.execute(text(
            "SELECT b.id, b.status, b.counts, b.approved_hod_at, b.approved_exo_at, b.released_at, h.full_name AS hod, e.full_name AS exam_officer "
            "FROM assess.result_batch b LEFT JOIN core.staff h ON h.id = b.approved_by_hod LEFT JOIN core.staff e ON e.id = b.approved_by_exo "
            "WHERE b.assessment_id = :a ORDER BY b.created_at DESC LIMIT 1"), {"a": assessment_id})).mappings().first()
        exports = (await s.execute(text(
            "SELECT x.id, x.kind, x.status, x.sent_at, x.ack_at, x.acknowledged_count, x.exceptions, x.attempts, x.error, "
            "jsonb_array_length(coalesce(x.payload, '[]')) AS rows FROM assess.sis_export x "
            "WHERE x.result_batch_id IN (SELECT id FROM assess.result_batch WHERE assessment_id = :a) ORDER BY x.created_at DESC"),
            {"a": assessment_id})).mappings().all()
    return {"results": [dict(r) for r in rows], "batch": dict(batch) if batch else None, "exports": [dict(x) for x in exports]}


@router.post("/result-batches/{batch_id}/approve")
async def approve(batch_id: uuid.UUID, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        return await service.approve(s, principal, batch_id)


@router.post("/result-batches/{batch_id}/release")
async def release(batch_id: uuid.UUID, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        return await service.release(s, principal, batch_id)


@router.post("/sis-exports/{export_id}/retry")
async def retry_export(export_id: uuid.UUID, principal: Auth) -> dict[str, Any]:
    if not principal.has("exam_officer"):
        raise errors.forbidden()
    async with unit_of_work(principal) as s:
        ex = await s.get(m.SisExport, export_id, with_for_update=True)
        if ex is None:
            raise errors.not_found("We could not find that export.")
        if ex.status == "acknowledged":
            return {"status": ex.status}
        await service.send_export(s, ex)
        return {"status": ex.status, "error": ex.error}


@router.post("/results/{result_id}/corrections", status_code=201)
async def request_correction(result_id: uuid.UUID, body: CorrectionIn, principal: Auth) -> dict[str, str]:
    async with unit_of_work(principal) as s:
        cid = await service.request_correction(s, principal, result_id, body.model_dump(mode="json"))
    return {"id": str(cid)}


@router.get("/result-corrections")
async def corrections(principal: Auth, status: str | None = "pending") -> list[dict[str, Any]]:
    if not principal.has("exam_officer", "hod"):
        raise errors.forbidden()
    async with unit_of_work(principal) as s:
        rows = (await s.execute(text(
            "SELECT rc.id, rc.status, rc.reason_code, rc.previous, rc.corrected, rc.note, rc.created_at, rc.approved_at, "
            "rq.full_name AS requested_by, ap.full_name AS approved_by, st.student_no, st.first_name || ' ' || st.last_name AS name, "
            "a.name AS assessment_name, sj.code AS subject_code, rc.appeal_id FROM assess.result_correction rc "
            "JOIN assess.result r ON r.id = rc.result_id JOIN core.student st ON st.id = r.student_id "
            "JOIN assess.assessment a ON a.id = r.assessment_id JOIN core.subject sj ON sj.id = a.subject_id "
            "LEFT JOIN core.staff rq ON rq.id = rc.requested_by LEFT JOIN core.staff ap ON ap.id = rc.approved_by "
            "WHERE (CAST(:st AS text) IS NULL OR rc.status = CAST(:st AS text)) ORDER BY rc.created_at DESC"),
            {"st": status})).mappings().all()
    return [dict(r) for r in rows]


@router.post("/result-corrections/{correction_id}/decide")
async def decide_correction(correction_id: uuid.UUID, body: DecisionIn, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        return await service.decide_correction(s, principal, correction_id, body.approve, body.note)


@router.get("/assessments/{assessment_id}/mark-sheet.xlsx")
async def mark_sheet(assessment_id: uuid.UUID, principal: Auth) -> Response:
    async with unit_of_work(principal) as s:
        data, name = await service.mark_sheet(s, principal, assessment_id)
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/me/results")
async def my_results(principal: Auth) -> list[dict[str, Any]]:
    """Own released results only (FR-AP-RS-03). Held and unreleased results never appear."""
    if principal.kind != "student":
        raise errors.forbidden("This page is for students.")
    async with unit_of_work(principal) as s:
        days = int(await params.get(s, "appeal.window_days"))
        rows = (await s.execute(text(
            "SELECT r.id, r.raw_marks, r.percentage, r.symbol, r.status, r.released_at, r.components, a.id AS assessment_id, "
            "a.name AS assessment_name, a.kind, a.weight_pct, a.total_marks, a.pass_mark_pct, sj.code AS subject_code, sj.name AS subject_name, "
            "p.name AS period_name, (SELECT json_build_object('id', ap.id, 'status', ap.status, 'reference', ap.reference, 'outcome', ap.outcome, "
            " 'kind', ap.kind) FROM assess.appeal ap WHERE ap.result_id = r.id ORDER BY ap.submitted_at DESC LIMIT 1) AS appeal "
            "FROM assess.result r JOIN assess.assessment a ON a.id = r.assessment_id JOIN core.subject sj ON sj.id = a.subject_id "
            "JOIN core.academic_period p ON p.id = a.period_id WHERE r.student_id = :me AND r.status IN ('released', 'corrected') "
            "ORDER BY r.released_at DESC"), {"me": principal.student_id})).mappings().all()
    now = utcnow()
    out = []
    for r in rows:
        d = dict(r)
        if r["released_at"]:
            _, end = window(r["released_at"], days)
            d["appeal_until"] = end
            d["can_appeal"] = in_window(now, r["released_at"], days) and not (r["appeal"] and r["appeal"]["status"] not in ("rejected", "closed"))
        d["passed"] = r["percentage"] is not None and Decimal(r["percentage"]) >= Decimal(r["pass_mark_pct"])
        out.append(d)
    return out
