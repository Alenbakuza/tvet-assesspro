"""Marking workbench and marks moderation API (section 7.3, screens M-01..M-06)."""
from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import text

from assess.api.deps import Auth
from assess.modules.marking import service
from assess.shared import access, errors
from assess.shared import models as m
from assess.shared.authz import authorize
from assess.shared.db import unit_of_work

router = APIRouter(tags=["marking"])


class BatchIn(BaseModel):
    name: str | None = Field(default=None, max_length=160)
    marker_ids: list[uuid.UUID] = Field(min_length=1, max_length=60)
    second_marking_pct: int | None = Field(default=None, ge=0, le=100)
    seed: int | None = None


class RubricLevel(BaseModel):
    criterion_id: uuid.UUID
    level: str
    marks: Decimal | None = None


class MarkIn(BaseModel):
    paper_item_id: uuid.UUID
    marks: Decimal | str | None
    rubric_levels: list[RubricLevel] | None = None
    comment: str | None = Field(default=None, max_length=4000)
    flags: list[Literal["illegible", "suspected_misconduct", "needs_review", "blank"]] = Field(default_factory=list)
    ai_suggestion: dict[str, Any] | None = None


class MarksIn(BaseModel):
    marks: list[MarkIn] = Field(max_length=200)


class ResolveIn(BaseModel):
    final_mark: Decimal | None = None
    use: Literal["first", "second"] | None = None
    note: str = Field(min_length=5, max_length=2000)


class ThirdIn(BaseModel):
    marker_id: uuid.UUID


class SampleIn(BaseModel):
    moderator_id: uuid.UUID | None = None
    external: bool = False


class SampleMarkIn(BaseModel):
    moderator_mark: Decimal = Field(ge=0)


class AdjustItem(BaseModel):
    paper_item_id: uuid.UUID
    marks: Decimal


class AdjustIn(BaseModel):
    batch_id: uuid.UUID
    scope: Literal["script", "batch"]
    attempt_id: uuid.UUID | None = None
    items: list[AdjustItem] = Field(default_factory=list, max_length=200)
    delta: Decimal | None = None
    reason_code: Literal["moderation", "memo_error", "consistency", "administrative", "appeal"]
    reason: str = Field(min_length=5, max_length=2000)


@router.post("/assessments/{assessment_id}/marking-batches", status_code=201)
async def create_batch(assessment_id: uuid.UUID, body: BatchIn, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        return await service.create_batch(s, principal, assessment_id, body.model_dump())


@router.get("/marking-batches")
async def list_batches(principal: Auth, assessment_id: uuid.UUID | None = None) -> list[dict[str, Any]]:
    if not principal.has("exam_officer", "hod", "moderator", "external_moderator", "administrator"):
        raise errors.forbidden()
    async with unit_of_work(principal) as s:
        rows = (await s.execute(text(
            "SELECT b.id, b.name, b.status, b.second_marking_pct, b.created_at, a.id AS assessment_id, a.name AS assessment_name, "
            "sj.code AS subject_code, sj.name AS subject_name, "
            "count(ma.*) FILTER (WHERE ma.role = 'first') AS scripts, "
            "count(ma.*) FILTER (WHERE ma.role = 'first' AND ma.status = 'done') AS first_done, "
            "count(ma.*) FILTER (WHERE ma.role = 'second') AS seconds, "
            "count(ma.*) FILTER (WHERE ma.role = 'second' AND ma.status = 'done') AS second_done, "
            "(SELECT count(*) FROM assess.discrepancy dd WHERE dd.batch_id = b.id AND dd.status = 'open') AS open_discrepancies "
            "FROM assess.marking_batch b JOIN assess.assessment a ON a.id = b.assessment_id JOIN core.subject sj ON sj.id = a.subject_id "
            "LEFT JOIN assess.marking_assignment ma ON ma.batch_id = b.id "
            "WHERE (CAST(:a AS uuid) IS NULL OR b.assessment_id = CAST(:a AS uuid)) "
            "AND (:all OR a.subject_id = ANY(:subs) OR sj.department = :dept) "
            "GROUP BY b.id, a.id, sj.id ORDER BY b.created_at DESC"),
            {"a": assessment_id, "all": principal.has("exam_officer", "administrator"), "subs": principal.subject_ids,
             "dept": principal.department or ""})).mappings().all()
    return [dict(r) for r in rows]


@router.get("/marking-batches/{batch_id}")
async def get_batch(batch_id: uuid.UUID, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        await authorize(principal, "marking_batch", "read", batch_id, await access.batch(s, batch_id), hide_existence=True)
        b = await s.get(m.MarkingBatch, batch_id)
        assert b is not None
        a = await s.get(m.Assessment, b.assessment_id)
        assert a is not None
        prog = await service.progress(s, batch_id)
    return {"id": str(b.id), "name": b.name, "status": b.status, "seed": b.seed, "second_marking_pct": b.second_marking_pct,
            "discrepancy_threshold": b.discrepancy_threshold, "assessment": {"id": str(a.id), "name": a.name, "status": a.status,
                                                                           "total_marks": a.total_marks}, **prog}


@router.get("/marking/assignments")
async def my_assignments(principal: Auth, status: str | None = None) -> list[dict[str, Any]]:
    """My scripts, anonymised (FR-AP-MK-02)."""
    async with unit_of_work(principal) as s:
        rows = (await s.execute(text(
            "SELECT ma.id, ma.role, ma.status, ma.attempt_id, ma.started_at, ma.completed_at, b.id AS batch_id, b.name AS batch_name, "
            "b.status AS batch_status, a.name AS assessment_name, a.total_marks, sj.code AS subject_code, "
            "(SELECT count(*) FROM assess.current_mark cm WHERE cm.attempt_id = ma.attempt_id AND cm.role = ma.role "
            " AND cm.marker_id = ma.marker_id) AS marked_items "
            "FROM assess.marking_assignment ma JOIN assess.marking_batch b ON b.id = ma.batch_id "
            "JOIN assess.assessment a ON a.id = b.assessment_id JOIN core.subject sj ON sj.id = a.subject_id "
            "WHERE ma.marker_id = :me AND (CAST(:st AS text) IS NULL OR ma.status = CAST(:st AS text)) "
            "ORDER BY (ma.status = 'done'), b.created_at, ma.role, ma.id"), {"me": principal.id, "st": status})).mappings().all()
    out = []
    for r in rows:
        d = dict(r)
        d["script_code"] = service.script_code(d.pop("attempt_id"))
        out.append(d)
    return out


@router.get("/marking/assignments/{assignment_id}/script")
async def script(assignment_id: uuid.UUID, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        return await service.script(s, principal, assignment_id)


@router.put("/marking/assignments/{assignment_id}/marks")
async def save_marks(assignment_id: uuid.UUID, body: MarksIn, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        return await service.save_marks(s, principal, assignment_id, [x.model_dump(mode="json") for x in body.marks])


@router.get("/marking/assignments/{assignment_id}/suggestion")
async def suggestion(assignment_id: uuid.UUID, paper_item_id: uuid.UUID, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        return await service.suggestion(s, principal, assignment_id, paper_item_id)


@router.post("/marking/assignments/{assignment_id}/complete")
async def complete(assignment_id: uuid.UUID, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        return await service.complete(s, principal, assignment_id)


@router.get("/marking-batches/{batch_id}/discrepancies")
async def discrepancies(batch_id: uuid.UUID, principal: Auth) -> list[dict[str, Any]]:
    """Visible only after both marks are final (BR-AP-08): rows exist only once the batch is compared."""
    async with unit_of_work(principal) as s:
        attrs = await access.batch(s, batch_id)
        try:
            await authorize(principal, "marking_batch", "resolve_discrepancy", batch_id, attrs)
            third_only = False
        except errors.AppError:
            third_only = True
        rows = (await s.execute(text(
            "SELECT dd.id, dd.attempt_id, dd.paper_item_id, dd.first_mark, dd.second_mark, dd.status, dd.final_mark, dd.resolution_note, "
            "pi.position, pi.marks AS max_marks, st.full_name AS resolved_by, "
            "(SELECT ma.id FROM assess.marking_assignment ma WHERE ma.batch_id = dd.batch_id AND ma.attempt_id = dd.attempt_id "
            " AND ma.role = 'third') AS third_assignment_id, "
            "(SELECT st2.full_name FROM assess.marking_assignment ma JOIN core.staff st2 ON st2.id = ma.marker_id "
            " WHERE ma.batch_id = dd.batch_id AND ma.attempt_id = dd.attempt_id AND ma.role = 'third') AS third_marker "
            "FROM assess.discrepancy dd LEFT JOIN assess.paper_item pi ON pi.id = dd.paper_item_id "
            "LEFT JOIN core.staff st ON st.id = dd.resolved_by WHERE dd.batch_id = :b "
            "AND (NOT :third OR EXISTS (SELECT 1 FROM assess.marking_assignment ma WHERE ma.batch_id = dd.batch_id "
            " AND ma.attempt_id = dd.attempt_id AND ma.role = 'third' AND ma.marker_id = :me)) "
            "ORDER BY dd.status, pi.position NULLS FIRST"), {"b": batch_id, "third": third_only, "me": principal.id})).mappings().all()
    out = []
    for r in rows:
        d = dict(r)
        d["script_code"] = service.script_code(d.pop("attempt_id"))
        out.append(d)
    return out


@router.post("/discrepancies/{discrepancy_id}/resolve")
async def resolve(discrepancy_id: uuid.UUID, body: ResolveIn, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        return await service.resolve_discrepancy(s, principal, discrepancy_id, body.model_dump(mode="json"))


@router.post("/discrepancies/{discrepancy_id}/assign-third")
async def assign_third(discrepancy_id: uuid.UUID, body: ThirdIn, principal: Auth) -> dict[str, str]:
    async with unit_of_work(principal) as s:
        return await service.assign_third(s, principal, discrepancy_id, body.marker_id)


@router.post("/marking-batches/{batch_id}/moderation-sample")
async def moderation_sample(batch_id: uuid.UUID, body: SampleIn, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        return await service.draw_sample(s, principal, batch_id, body.moderator_id, body.external)


@router.get("/moderation-reviews/{review_id}/sample")
async def sample(review_id: uuid.UUID, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        return await service.sample_view(s, principal, review_id)


@router.get("/moderation-reviews/{review_id}/scripts/{attempt_id}")
async def moderator_script(review_id: uuid.UUID, attempt_id: uuid.UUID, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        return await service.moderator_script(s, principal, review_id, attempt_id)


@router.put("/moderation-reviews/{review_id}/samples/{sample_id}")
async def sample_mark(review_id: uuid.UUID, sample_id: uuid.UUID, body: SampleMarkIn, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        return await service.record_sample_mark(s, principal, review_id, sample_id, body.moderator_mark)


@router.post("/marks/adjustments")
async def adjust(body: AdjustIn, principal: Auth) -> dict[str, Any]:
    if body.scope == "script" and (body.attempt_id is None or not body.items):
        raise errors.field_error("items", "REQUIRED", "Choose the script and the items to adjust.")
    if body.scope == "batch" and body.delta is None:
        raise errors.field_error("delta", "REQUIRED", "Enter the adjustment in marks.")
    async with unit_of_work(principal) as s:
        return await service.adjust(s, principal, body.model_dump(mode="json"))
