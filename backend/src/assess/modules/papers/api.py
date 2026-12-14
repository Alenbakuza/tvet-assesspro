"""Assessments, blueprints, papers and paper moderation (section 7.3, screens A-07..A-12)."""
from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Any, Literal

from fastapi import APIRouter, Response
from pydantic import BaseModel, Field
from sqlalchemy import select, text

from assess.api.deps import Auth, IfMatch, set_etag
from assess.modules.papers import domain as d
from assess.modules.papers import service
from assess.shared import access, audit, errors, params
from assess.shared import models as m
from assess.shared.authz import allowed, authorize
from assess.shared.db import unit_of_work

router = APIRouter(tags=["papers"])


class AssessmentIn(BaseModel):
    subject_id: uuid.UUID
    period_id: uuid.UUID
    name: str = Field(min_length=2, max_length=160)
    kind: Literal["exam", "test", "assignment", "practical", "portfolio"]
    delivery: Literal["computer_lab", "paper", "take_home", "practical"]
    weight_pct: Decimal = Field(gt=0, le=100)
    total_marks: Decimal = Field(gt=0, le=1000)
    duration_min: int | None = Field(default=None, ge=5, le=600)
    pass_mark_pct: Decimal = Field(default=Decimal(50), ge=0, le=100)
    ai_suggestions_enabled: bool | None = None
    exam_on: date | None = None
    grade_scale_id: uuid.UUID | None = None
    is_supplementary: bool = False
    config: dict[str, Any] = Field(default_factory=dict)


class AssessmentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    duration_min: int | None = Field(default=None, ge=5, le=600)
    pass_mark_pct: Decimal | None = Field(default=None, ge=0, le=100)
    ai_suggestions_enabled: bool | None = None
    exam_on: date | None = None
    grade_scale_id: uuid.UUID | None = None
    config: dict[str, Any] | None = None


class RuleIn(BaseModel):
    dimension: Literal["topic", "outcome", "cognitive_level", "item_type"]
    value: str = Field(min_length=1, max_length=120)
    target_marks: Decimal = Field(ge=0, le=1000)


class BlueprintIn(BaseModel):
    rules: list[RuleIn] = Field(max_length=60)
    tolerance_pct: Decimal | None = Field(default=None, ge=0, le=20)
    exclusion_years: int | None = Field(default=None, ge=0, le=10)


class AssembleIn(BaseModel):
    form_code: str = Field(default="A", pattern="^[A-F]$")
    seed: int | None = None
    keep_locked: bool = True


class PaperItemIn(BaseModel):
    question_version_id: uuid.UUID
    marks: Decimal | None = Field(default=None, gt=0)
    section: str | None = Field(default=None, max_length=80)
    locked: bool = False
    shuffle_group: str | None = Field(default=None, max_length=20)


class PaperItemsIn(BaseModel):
    items: list[PaperItemIn] = Field(max_length=200)
    instructions_html: str | None = Field(default=None, max_length=20000)
    permitted_tools: list[Literal["calculator_basic", "calculator_scientific", "formula_sheet", "notes"]] | None = None


class SubmitIn(BaseModel):
    tolerance_reason: str | None = Field(default=None, max_length=2000)
    moderator_ids: list[uuid.UUID] = Field(default_factory=list)
    external_moderator_ids: list[uuid.UUID] = Field(default_factory=list)


class ReviewAnswer(BaseModel):
    check_code: str
    answer: Literal["yes", "no", "na"] | None = None
    comment: str | None = Field(default=None, max_length=2000)


class ReviewComment(BaseModel):
    item_ref: str | None = None
    comment: str = Field(min_length=1, max_length=4000)


class ReviewIn(BaseModel):
    answers: list[ReviewAnswer] = Field(default_factory=list)
    comments: list[ReviewComment] = Field(default_factory=list)
    summary: str | None = Field(default=None, max_length=4000)
    decision: Literal["approved", "changes_required"] | None = None


class HodIn(BaseModel):
    decision: Literal["approved", "changes_required"]
    comment: str | None = Field(default=None, max_length=4000)
    content_hash: str | None = None


class ReasonIn(BaseModel):
    reason: str = Field(min_length=5, max_length=2000)


@router.get("/assessments")
async def list_assessments(principal: Auth, period_id: uuid.UUID | None = None, subject_id: uuid.UUID | None = None,
                           status: str | None = None) -> list[dict[str, Any]]:
    async with unit_of_work(principal) as s:
        rows = (await s.execute(text(
            "SELECT a.id, a.name, a.kind, a.delivery, a.weight_pct, a.total_marks, a.duration_min, a.pass_mark_pct, a.status, "
            "a.exam_on, a.ai_suggestions_enabled, a.is_supplementary, sj.id AS subject_id, sj.code AS subject_code, "
            "sj.name AS subject_name, sj.department, p.name AS period_name, "
            "(SELECT json_agg(json_build_object('id', pp.id, 'form_code', pp.form_code, 'status', pp.status) ORDER BY pp.form_code) "
            " FROM assess.paper pp WHERE pp.assessment_id = a.id) AS papers, "
            "(SELECT count(*) FROM assess.exam_session es WHERE es.assessment_id = a.id AND es.status <> 'cancelled') AS sessions "
            "FROM assess.assessment a JOIN core.subject sj ON sj.id = a.subject_id JOIN core.academic_period p ON p.id = a.period_id "
            "WHERE (CAST(:p AS uuid) IS NULL OR a.period_id = CAST(:p AS uuid)) AND (CAST(:s AS uuid) IS NULL OR a.subject_id = CAST(:s AS uuid)) "
            "AND (CAST(:st AS text) IS NULL OR a.status = CAST(:st AS text)) "
            "AND (:all OR a.subject_id = ANY(:subs) OR sj.department = :dept) ORDER BY a.exam_on NULLS LAST, sj.code, a.name"),
            {"p": period_id, "s": subject_id, "st": status, "subs": principal.subject_ids, "dept": principal.department or "",
             "all": principal.has("exam_officer", "analyst", "administrator")})).mappings().all()
    return [dict(r) for r in rows]


@router.post("/assessments", status_code=201)
async def create_assessment(body: AssessmentIn, principal: Auth) -> dict[str, str]:
    async with unit_of_work(principal) as s:
        aid = await service.create_assessment(s, principal, body.model_dump(mode="python"))
    return {"id": str(aid)}


@router.get("/assessments/{assessment_id}")
async def get_assessment(assessment_id: uuid.UUID, principal: Auth, response: Response) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        attrs = await access.assessment(s, assessment_id)
        await authorize(principal, "assessment", "read", assessment_id, attrs, hide_existence=True)
        a = await s.get(m.Assessment, assessment_id)
        assert a is not None
        subject = await access.subject(s, a.subject_id)
        bp, rules = await service._rules(s, assessment_id)
        weights = (await s.execute(text(
            "SELECT coalesce(sum(weight_pct), 0) FROM assess.assessment WHERE subject_id = :s AND period_id = :p AND NOT is_supplementary"),
            {"s": a.subject_id, "p": a.period_id})).scalar()
        papers = (await s.execute(text(
            "SELECT p.id, p.form_code, p.status, p.title, v.version, v.memo_complete, v.coverage FROM assess.paper p "
            "LEFT JOIN assess.paper_version v ON v.id = p.current_version_id WHERE p.assessment_id = :a ORDER BY p.form_code"),
            {"a": assessment_id})).mappings().all()
        can = {act: await allowed(principal, "assessment", act, assessment_id, attrs) for act in ("update", "blueprint", "assemble")}
    set_etag(response, a.row_version)
    return {
        "id": str(a.id), "name": a.name, "kind": a.kind, "delivery": a.delivery, "weight_pct": a.weight_pct,
        "total_marks": a.total_marks, "duration_min": a.duration_min, "pass_mark_pct": a.pass_mark_pct, "status": a.status,
        "exam_on": a.exam_on, "ai_suggestions_enabled": a.ai_suggestions_enabled, "config": a.config, "row_version": a.row_version,
        "grade_scale_id": str(a.grade_scale_id) if a.grade_scale_id else None, "is_supplementary": a.is_supplementary,
        "subject": subject, "subject_weights_total": weights,
        "blueprint": {"tolerance_pct": bp.tolerance_pct, "exclusion_years": bp.exclusion_years,
                      "rules": [{"dimension": r.dimension, "value": r.value, "target_marks": r.target} for r in rules]},
        "papers": [dict(p) for p in papers], "can": can,
    }


@router.put("/assessments/{assessment_id}")
async def update_assessment(assessment_id: uuid.UUID, body: AssessmentUpdate, principal: Auth, expected: IfMatch) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        await authorize(principal, "assessment", "update", assessment_id, await access.assessment(s, assessment_id))
        a = await s.get(m.Assessment, assessment_id)
        assert a is not None
        if expected is not None and expected != a.row_version:
            raise errors.precondition_failed("This assessment changed since you opened it.")
        if a.status in ("approved", "released"):
            raise errors.state_conflict("Results are approved; the assessment can no longer change.")
        for k, v in body.model_dump(exclude_none=True).items():
            setattr(a, k, v)
        if body.ai_suggestions_enabled:
            # Q3 default: AI suggestions are enabled per assessment with HoD approval.
            if not principal.has("hod"):
                raise errors.forbidden("Only the head of department can enable AI marking suggestions.")
        await audit.record(s, principal, "assessment.updated", "assessment", a.id, detail=body.model_dump(mode="json", exclude_none=True))
        await s.flush()
        return {"row_version": a.row_version}


@router.get("/assessments/{assessment_id}/blueprint")
async def get_blueprint(assessment_id: uuid.UUID, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        await authorize(principal, "assessment", "read", assessment_id, await access.assessment(s, assessment_id))
        a = await s.get(m.Assessment, assessment_id)
        assert a is not None
        bp, rules = await service._rules(s, assessment_id)
        paper = (await s.execute(select(m.Paper).where(m.Paper.assessment_id == assessment_id, m.Paper.form_code == "A"))).scalar()
        items = await service._version_candidates(s, paper.current_version_id) if paper and paper.current_version_id else []
        cov = d.coverage(items, rules, Decimal(a.total_marks), Decimal(bp.tolerance_pct))
        pool = await service._pool(s, a.subject_id)
    available: dict[str, dict[str, float]] = {}
    for c in pool:
        for dim in d.DIMENSIONS:
            val = d._attr(c, dim)
            if val:
                available.setdefault(dim, {}).setdefault(val, 0.0)
                available[dim][val] += float(c.marks)
    return {"tolerance_pct": bp.tolerance_pct, "exclusion_years": bp.exclusion_years, "total_marks": a.total_marks,
            "rules": [{"dimension": r.dimension, "value": r.value, "target_marks": r.target} for r in rules],
            "coverage": cov.rows, "gaps": cov.gaps, "over": cov.over, "within_tolerance": cov.within_tolerance,
            "bank_available": available}


@router.put("/assessments/{assessment_id}/blueprint")
async def put_blueprint(assessment_id: uuid.UUID, body: BlueprintIn, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        return await service.set_blueprint(s, principal, assessment_id, [r.model_dump() for r in body.rules],
                                           body.tolerance_pct, body.exclusion_years)


@router.post("/assessments/{assessment_id}/papers/assemble")
async def assemble(assessment_id: uuid.UUID, body: AssembleIn, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        return await service.assemble(s, principal, assessment_id, body.form_code, body.seed, body.keep_locked)


@router.get("/papers/{paper_id}")
async def get_paper(paper_id: uuid.UUID, principal: Auth, response: Response) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        attrs = await access.paper(s, paper_id)
        await authorize(principal, "paper", "read", paper_id, attrs, hide_existence=True)
        p = await s.get(m.Paper, paper_id)
        assert p is not None
        a = await s.get(m.Assessment, p.assessment_id)
        assert a is not None
        can = {act: await allowed(principal, "paper", act, paper_id, attrs)
               for act in ("view_content", "edit", "submit", "moderate", "hod_approve", "release", "export", "break_glass")}
        pv = await s.get(m.PaperVersion, p.current_version_id) if p.current_version_id else None
        items: list[dict[str, Any]] = []
        if pv is not None and can["view_content"]:
            items = await service.paper_content(s, pv.id, include_keys=True)
            await audit.record(s, principal, "paper.viewed", "paper", paper_id, detail={"version": pv.version})
        elif pv is not None:
            items = [{"position": r[0], "section": r[1], "marks": r[2], "item_type": r[3]} for r in (await s.execute(text(
                "SELECT pi.position, pi.section, pi.marks, q.item_type FROM assess.paper_item pi JOIN assess.question_version v "
                "ON v.id = pi.question_version_id JOIN assess.question q ON q.id = v.question_id WHERE pi.paper_version_id = :pv "
                "ORDER BY pi.position"), {"pv": pv.id})).all()]
        versions = (await s.execute(text(
            "SELECT v.id, v.version, v.created_at, v.approved_at, v.superseded_at, encode(v.content_hash, 'hex') AS content_hash, "
            "st.full_name AS created_by_name FROM assess.paper_version v LEFT JOIN core.staff st ON st.id = v.created_by "
            "WHERE v.paper_id = :p ORDER BY v.version DESC"), {"p": paper_id})).mappings().all()
        trail = (await s.execute(text(
            "SELECT pa.id, pa.stage, pa.decision, pa.decided_at, split_part(pa.comment, ' | requested_by=', 1) AS comment, "
            "st.full_name AS decided_by_name, v.version, encode(pa.content_hash, 'hex') AS content_hash "
            "FROM assess.paper_approval pa JOIN assess.paper_version v ON v.id = pa.paper_version_id JOIN core.staff st ON st.id = pa.decided_by "
            "WHERE v.paper_id = :p ORDER BY pa.decided_at DESC"), {"p": paper_id})).mappings().all()
        reviews = (await s.execute(text(
            "SELECT r.id, r.status, r.decision, r.is_external, r.summary, r.completed_at, r.due_on, st.full_name AS moderator_name, "
            "v.version FROM assess.moderation_review r JOIN core.staff st ON st.id = r.moderator_id "
            "JOIN assess.paper_version v ON v.id = r.target_id WHERE r.target_type = 'paper_version' AND v.paper_id = :p "
            "ORDER BY r.created_at DESC"), {"p": paper_id})).mappings().all()
        sessions = (await s.execute(text(
            "SELECT es.id, es.name, es.starts_at, es.status FROM assess.exam_session es WHERE es.assessment_id = :a "
            "AND es.status <> 'cancelled' ORDER BY es.starts_at"), {"a": a.id})).mappings().all()
        bp, rules = await service._rules(s, a.id)
    set_etag(response, p.row_version)
    return {
        "id": str(p.id), "title": p.title, "form_code": p.form_code, "status": p.status, "row_version": p.row_version,
        "tolerance_reason": p.tolerance_reason, "assessment": {"id": str(a.id), "name": a.name, "total_marks": a.total_marks,
                                                               "duration_min": a.duration_min, "subject_id": attrs["subject_id"],
                                                               "exam_on": a.exam_on},
        "version": None if pv is None else {
            "id": str(pv.id), "version": pv.version, "content_hash": bytes(pv.content_hash).hex(), "memo_complete": pv.memo_complete,
            "instructions_html": pv.instructions_html, "permitted_tools": pv.permitted_tools, "coverage": pv.coverage,
            "exceptions": pv.exceptions, "approved_at": pv.approved_at},
        "items": items, "versions": [dict(v) for v in versions], "approvals": [dict(t) for t in trail],
        "reviews": [dict(r) for r in reviews], "sessions": [dict(x) for x in sessions], "can": can,
        "blueprint_rules": [{"dimension": r.dimension, "value": r.value, "target_marks": r.target} for r in rules],
    }


@router.put("/papers/{paper_id}/items")
async def put_items(paper_id: uuid.UUID, body: PaperItemsIn, principal: Auth, expected: IfMatch, response: Response) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        out = await service.save_items(s, principal, paper_id, [i.model_dump(mode="json") for i in body.items],
                                       body.instructions_html, list(body.permitted_tools) if body.permitted_tools is not None else None, expected)
    set_etag(response, out["row_version"])
    return out


@router.post("/papers/{paper_id}/submit-moderation")
async def submit(paper_id: uuid.UUID, body: SubmitIn, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        return await service.submit_for_moderation(s, principal, paper_id, body.tolerance_reason, body.moderator_ids,
                                                   body.external_moderator_ids)


@router.post("/papers/{paper_id}/approve")
async def approve(paper_id: uuid.UUID, body: HodIn, principal: Auth) -> dict[str, Any]:
    """HoD approval of a specific version hash (BR-AP-02). Moderators approve through their review."""
    async with unit_of_work(principal) as s:
        return await service.hod_decide(s, principal, paper_id, body.decision, body.comment, body.content_hash)


@router.post("/papers/{paper_id}/new-version")
async def new_version(paper_id: uuid.UUID, body: ReasonIn, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        return await service.new_version(s, principal, paper_id, body.reason)


@router.get("/papers/{paper_id}/export.pdf")
async def export_pdf(paper_id: uuid.UUID, principal: Auth,
                     variant: Literal["print", "large_print", "memo", "accessible"] = "print") -> Response:
    async with unit_of_work(principal) as s:
        pdf, name = await service.export_pdf(s, principal, paper_id, variant)
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.post("/papers/{paper_id}/break-glass")
async def break_glass(paper_id: uuid.UUID, body: ReasonIn, principal: Auth) -> dict[str, str]:
    async with unit_of_work(principal) as s:
        rid = await service.break_glass_request(s, principal, paper_id, body.reason)
    return {"request_id": str(rid)}


@router.post("/papers/{paper_id}/break-glass/{request_id}/approve")
async def break_glass_approve(paper_id: uuid.UUID, request_id: uuid.UUID, principal: Auth) -> dict[str, str]:
    async with unit_of_work(principal) as s:
        await service.break_glass_approve(s, principal, paper_id, request_id)
    return {"status": "approved"}


# --- Moderation tasks (A-10, A-11) -----------------------------------------------------------

@router.get("/moderation-tasks")
async def moderation_tasks(principal: Auth) -> list[dict[str, Any]]:
    async with unit_of_work(principal) as s:
        rows = (await s.execute(text(
            "SELECT r.id, r.target_type, r.status, r.decision, r.due_on, r.is_external, r.created_at, "
            "CASE WHEN r.target_type = 'paper_version' THEN p.id ELSE r.target_id END AS target_ref, "
            "coalesce(p.title, a2.name) AS title, coalesce(sj.code, sj2.code) AS subject_code, v.version "
            "FROM assess.moderation_review r "
            "LEFT JOIN assess.paper_version v ON r.target_type = 'paper_version' AND v.id = r.target_id "
            "LEFT JOIN assess.paper p ON p.id = v.paper_id LEFT JOIN assess.assessment a ON a.id = p.assessment_id "
            "LEFT JOIN core.subject sj ON sj.id = a.subject_id "
            "LEFT JOIN assess.marking_batch b ON r.target_type = 'marking_batch' AND b.id = r.target_id "
            "LEFT JOIN assess.assessment a2 ON a2.id = b.assessment_id LEFT JOIN core.subject sj2 ON sj2.id = a2.subject_id "
            "WHERE r.moderator_id = :me ORDER BY (r.status = 'completed'), r.due_on NULLS LAST, r.created_at"),
            {"me": principal.id})).mappings().all()
    return [dict(r) for r in rows]


@router.get("/moderation-reviews/{review_id}")
async def get_review(review_id: uuid.UUID, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        rv = await s.get(m.ModerationReview, review_id)
        if rv is None or (rv.moderator_id != principal.id and not principal.has("hod", "exam_officer")):
            raise errors.not_found("We could not find that moderation task.")
        comments = (await s.execute(select(m.ModerationComment).where(m.ModerationComment.review_id == review_id))).scalars().all()
        checklist = await params.get(s, "moderation.paper_checklist" if rv.target_type == "paper_version" else "moderation.marks_checklist")
        paper_id = None
        if rv.target_type == "paper_version":
            pv = await s.get(m.PaperVersion, rv.target_id)
            paper_id = str(pv.paper_id) if pv else None
    return {"id": str(rv.id), "target_type": rv.target_type, "target_id": str(rv.target_id), "paper_id": paper_id,
            "status": rv.status, "decision": rv.decision, "summary": rv.summary, "is_external": rv.is_external,
            "checklist": checklist,
            "answers": [{"check_code": c.check_code, "answer": c.answer, "comment": c.comment} for c in comments if c.check_code],
            "comments": [{"item_ref": c.item_ref, "comment": c.comment} for c in comments if not c.check_code]}


@router.put("/moderation-reviews/{review_id}")
async def put_review(review_id: uuid.UUID, body: ReviewIn, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        rv = await s.get(m.ModerationReview, review_id)
        if rv is not None and rv.target_type == "marking_batch":
            from assess.modules.marking import service as marking

            return await marking.record_marks_review(s, principal, review_id, body.model_dump(mode="json"))
        return await service.record_review(s, principal, review_id, body.model_dump(mode="json"))
