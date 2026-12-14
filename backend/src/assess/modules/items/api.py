"""Items, rubrics and item sets (section 7.3, screens A-01..A-06)."""
from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any, Literal

from fastapi import APIRouter, Response
from pydantic import BaseModel, Field
from sqlalchemy import select, text

from assess.api.deps import Auth, IfMatch, Page, paged, set_etag
from assess.modules.items import domain as d
from assess.modules.items import service
from assess.shared import access, audit, errors
from assess.shared import models as m
from assess.shared.authz import allowed, authorize
from assess.shared.db import unit_of_work
from assess.shared.ids import uuid7

router = APIRouter(tags=["items"])


class OptionIn(BaseModel):
    label: str | None = Field(default=None, max_length=4)
    body_html: str = Field(max_length=4000)
    is_correct: bool = False
    feedback: str | None = Field(default=None, max_length=1000)
    fixed_position: bool = False


class ItemIn(BaseModel):
    subject_id: uuid.UUID
    item_type: Literal["mcq_single", "mcq_multi", "true_false", "matching", "ordering", "numeric", "fill_blank", "short",
                       "long", "calculation", "upload"]
    topic: str = Field(min_length=1, max_length=120)
    outcome_code: str | None = Field(default=None, max_length=40)
    cognitive_level: Literal["recall", "comprehension", "application", "analysis", "evaluation"]
    stem_html: str = Field(min_length=1, max_length=40000)
    marks: Decimal = Field(gt=0, le=200)
    difficulty_est: Decimal | None = Field(default=None, ge=0, le=1)
    time_est_sec: int | None = Field(default=None, ge=5, le=14400)
    language: Literal["en", "zu", "af", "xh", "st"] = "en"
    keywords: list[str] = Field(default_factory=list, max_length=20)
    key: dict[str, Any] | None = None
    options: list[OptionIn] = Field(default_factory=list, max_length=12)
    explanation: str | None = Field(default=None, max_length=8000)
    rubric_id: uuid.UUID | None = None
    set_id: uuid.UUID | None = None
    set_position: int | None = None
    tags: list[str] = Field(default_factory=list, max_length=20)


class ItemUpdate(ItemIn):
    subject_id: uuid.UUID | None = None  # type: ignore[assignment]


class ReviewIn(BaseModel):
    decision: Literal["comment", "changes_requested", "approved"]
    comment: str | None = Field(default=None, max_length=4000)
    confirm_ai: bool = False


class RetireIn(BaseModel):
    reason: str = Field(min_length=5, max_length=1000)


class AiDraftIn(BaseModel):
    subject_id: uuid.UUID
    outcome_code: str = Field(min_length=1, max_length=40)
    topic: str | None = Field(default=None, max_length=120)
    source_text: str = Field(min_length=40, max_length=20000)
    item_type: Literal["mcq_single", "true_false", "fill_blank", "short", "long"] = "mcq_single"
    count: int = Field(default=3, ge=1, le=5)
    marks: Decimal = Field(default=Decimal(2), gt=0, le=50)


class SimilarIn(BaseModel):
    subject_id: uuid.UUID
    stem_html: str = Field(max_length=40000)
    exclude_id: uuid.UUID | None = None


class CriterionIn(BaseModel):
    criterion: str = Field(min_length=1, max_length=200)
    weight: Decimal = Decimal(1)
    levels: list[dict[str, Any]] = Field(min_length=1, max_length=8)


class RubricIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    subject_id: uuid.UUID | None = None
    kind: Literal["analytic", "holistic", "checklist"] = "analytic"
    criteria: list[CriterionIn] = Field(min_length=1, max_length=12)


class ExemplarIn(BaseModel):
    level_label: str = Field(min_length=1, max_length=40)
    answer_text: str = Field(min_length=1, max_length=8000)
    rationale: str | None = Field(default=None, max_length=2000)


class SetIn(BaseModel):
    subject_id: uuid.UUID
    title: str = Field(min_length=1, max_length=200)
    stimulus_html: str = Field(min_length=1, max_length=40000)


SORTS = {"updated": "q.updated_at DESC", "topic": "q.topic, q.updated_at DESC", "status": "q.status, q.updated_at DESC",
         "discrimination": "st.discrimination NULLS LAST", "facility": "st.facility NULLS LAST"}


@router.get("/items")
async def search_items(
    principal: Auth, page: Page, q: str | None = None, subject_id: uuid.UUID | None = None, topic: str | None = None,
    type: str | None = None, status: str | None = None, cognitive_level: str | None = None, outcome: str | None = None,
    author: Literal["me", "any"] = "any", flagged: bool = False, sort: str = "updated",
) -> dict[str, Any]:
    """Search and filter the bank (FR-AP-QB-05): full text, filters, usage and statistics."""
    if not principal.has("lecturer", "moderator", "hod"):
        raise errors.forbidden("Only authors, moderators and heads of department search the item bank.")
    where = ["q.status <> 'retired' OR :status = 'retired'"]
    p: dict[str, Any] = {"status": status or "", "limit": page[0], "offset": page[1]}
    if principal.has("hod"):
        where.append("(s.department = :dept OR b.subject_id = ANY(:subs))")
        p["dept"] = principal.department or ""
    else:
        where.append("b.subject_id = ANY(:subs)")
    p["subs"] = principal.subject_ids
    if q:
        where.append("(to_tsvector('simple', v.plain_text) @@ plainto_tsquery('simple', :q) OR v.plain_text ILIKE :ql "
                     "OR q.topic ILIKE :ql OR coalesce(q.outcome_code, '') ILIKE :ql)")
        p["q"], p["ql"] = q, f"%{q}%"
    for col, val, key in (("b.subject_id", subject_id, "subject_id"), ("q.item_type", type, "type"),
                          ("q.status", status, "status_f"), ("q.cognitive_level", cognitive_level, "level"),
                          ("q.outcome_code", outcome, "outcome")):
        if val:
            where.append(f"{col} = :{key}")
            p[key] = val
    if topic:
        where.append("q.topic ILIKE :topic")
        p["topic"] = f"%{topic}%"
    if author == "me":
        where.append("q.author_id = :me")
        p["me"] = principal.id
    if flagged:
        where.append("q.review_flag IS NOT NULL")
    order = SORTS.get(sort, SORTS["updated"])
    sql = f"""
      FROM assess.question q
      JOIN assess.question_version v ON v.id = q.current_version_id
      JOIN assess.question_bank b ON b.id = q.bank_id
      JOIN core.subject s ON s.id = b.subject_id
      JOIN core.staff au ON au.id = q.author_id
      LEFT JOIN LATERAL (SELECT facility, discrimination, n FROM assess.item_stat st WHERE st.question_version_id IN
          (SELECT id FROM assess.question_version WHERE question_id = q.id) ORDER BY st.created_at DESC LIMIT 1) st ON true
      WHERE {' AND '.join(f'({w})' for w in where)}"""
    async with unit_of_work(principal) as s:
        total = (await s.execute(text("SELECT count(*) " + sql), p)).scalar() or 0
        rows = (await s.execute(text(
            "SELECT q.id, q.item_type, q.topic, q.outcome_code, q.cognitive_level, q.status, q.review_flag, q.updated_at, "
            "q.set_id, v.version, v.marks, v.difficulty_est, v.provenance, left(v.plain_text, 180) AS excerpt, "
            "s.code AS subject_code, s.id AS subject_id, au.full_name AS author_name, q.author_id, "
            "st.facility, st.discrimination, "
            "(SELECT count(DISTINCT pv.paper_id) FROM assess.paper_item pi JOIN assess.paper_version pv ON pv.id = pi.paper_version_id "
            " JOIN assess.paper pp ON pp.id = pv.paper_id WHERE pi.question_version_id IN (SELECT id FROM assess.question_version "
            " WHERE question_id = q.id) AND pp.status IN ('released', 'used', 'archived')) AS times_used "
            + sql + f" ORDER BY {order} LIMIT :limit OFFSET :offset"), p)).mappings().all()
    return paged([dict(r) for r in rows], total, page)


@router.get("/items/facets")
async def item_facets(principal: Auth, subject_id: uuid.UUID | None = None) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        subs = principal.subject_ids
        base = ("FROM assess.question q JOIN assess.question_bank b ON b.id = q.bank_id JOIN core.subject s ON s.id = b.subject_id "
                "WHERE (b.subject_id = ANY(:subs) OR s.department = :dept) AND (CAST(:sid AS uuid) IS NULL OR b.subject_id = CAST(:sid AS uuid))")
        p = {"subs": subs, "dept": principal.department or "", "sid": subject_id}
        topics = (await s.execute(text(f"SELECT q.topic, count(*) {base} GROUP BY q.topic ORDER BY q.topic"), p)).all()
        outcomes = (await s.execute(text(f"SELECT q.outcome_code, count(*) {base} AND q.outcome_code IS NOT NULL "
                                         "GROUP BY q.outcome_code ORDER BY 1"), p)).all()
        statuses = (await s.execute(text(f"SELECT q.status, count(*) {base} GROUP BY q.status"), p)).all()
    return {"topics": [{"value": t, "count": c} for t, c in topics], "outcomes": [{"value": o, "count": c} for o, c in outcomes],
            "statuses": {st: c for st, c in statuses}}


@router.get("/items/worklist")
async def worklist(principal: Auth) -> dict[str, Any]:
    """Author landing page (9.6): drafts, changes requested, items to review, flagged items (FR-AP-AN-03)."""
    async with unit_of_work(principal) as s:
        mine = (await s.execute(text(
            "SELECT q.id, q.topic, q.status, q.item_type, q.review_flag, q.updated_at, "
            "(SELECT r.comment FROM assess.item_review r WHERE r.question_id = q.id ORDER BY r.at DESC LIMIT 1) AS last_comment, "
            "(SELECT r.decision FROM assess.item_review r WHERE r.question_id = q.id ORDER BY r.at DESC LIMIT 1) AS last_decision "
            "FROM assess.question q WHERE q.author_id = :me AND (q.status = 'draft' OR q.review_flag IS NOT NULL) "
            "ORDER BY q.updated_at DESC LIMIT 50"), {"me": principal.id})).mappings().all()
        to_review: list[Any] = []
        if principal.has("moderator", "hod"):
            to_review = list((await s.execute(text(
                "SELECT q.id, q.topic, q.item_type, q.updated_at, au.full_name AS author_name, sj.code AS subject_code "
                "FROM assess.question q JOIN assess.question_bank b ON b.id = q.bank_id JOIN core.subject sj ON sj.id = b.subject_id "
                "JOIN core.staff au ON au.id = q.author_id WHERE q.status = 'in_review' AND q.author_id <> :me "
                "AND (b.subject_id = ANY(:subs) OR sj.department = :dept) ORDER BY q.updated_at LIMIT 50"),
                {"me": principal.id, "subs": principal.subject_ids, "dept": principal.department or ""})).mappings().all())
    return {"mine": [dict(r) for r in mine], "to_review": [dict(r) for r in to_review]}


async def _item_detail(s: Any, principal: Any, item_id: uuid.UUID) -> dict[str, Any]:
    attrs = await access.item(s, item_id)
    await authorize(principal, "item", "read", item_id, attrs, hide_existence=True)
    q = await s.get(m.Question, item_id)
    versions = (await s.execute(select(m.QuestionVersion).where(m.QuestionVersion.question_id == item_id)
                                .order_by(m.QuestionVersion.version.desc()))).scalars().all()
    cur = next(v for v in versions if v.id == q.current_version_id)
    opts = (await s.execute(select(m.QuestionOption).where(m.QuestionOption.version_id == cur.id)
                            .order_by(m.QuestionOption.position))).scalars().all()
    reviews = (await s.execute(text(
        "SELECT r.id, r.stage, r.decision, r.comment, r.at, st.full_name AS reviewer_name, v.version "
        "FROM assess.item_review r JOIN core.staff st ON st.id = r.reviewer_id JOIN assess.question_version v ON v.id = r.version_id "
        "WHERE r.question_id = :q ORDER BY r.at DESC"), {"q": item_id})).mappings().all()
    tags = (await s.execute(select(m.QuestionTag.tag).where(m.QuestionTag.question_id == item_id))).scalars().all()
    exemplars = (await s.execute(select(m.Exemplar).where(m.Exemplar.question_version_id == cur.id))).scalars().all()
    stats = (await s.execute(text(
        "SELECT st.*, a.name AS assessment_name FROM assess.item_stat st JOIN assess.assessment a ON a.id = st.assessment_id "
        "WHERE st.question_version_id IN (SELECT id FROM assess.question_version WHERE question_id = :q) ORDER BY st.created_at DESC"),
        {"q": item_id})).mappings().all()
    usage = (await s.execute(text(
        "SELECT DISTINCT p.id AS paper_id, coalesce(p.title, a.name) AS paper, p.status, v.version, a.exam_on "
        "FROM assess.paper_item pi JOIN assess.paper_version pv ON pv.id = pi.paper_version_id JOIN assess.paper p ON p.id = pv.paper_id "
        "JOIN assess.assessment a ON a.id = p.assessment_id JOIN assess.question_version v ON v.id = pi.question_version_id "
        "WHERE v.question_id = :q"), {"q": item_id})).mappings().all()
    author = (await s.execute(text("SELECT full_name FROM core.staff WHERE id = :id"), {"id": q.author_id})).scalar()
    st = None
    if q.set_id:
        qs = await s.get(m.QuestionSet, q.set_id)
        st = {"id": str(qs.id), "title": qs.title, "stimulus_html": qs.stimulus_html} if qs else None
    rubric = None
    if cur.rubric_id:
        rubric = await _rubric(s, cur.rubric_id)
    can = {a: await allowed(principal, "item", a, item_id, attrs) for a in ("update", "submit", "review", "approve", "retire")}
    return {
        "id": str(q.id), "item_type": q.item_type, "topic": q.topic, "outcome_code": q.outcome_code,
        "cognitive_level": q.cognitive_level, "status": q.status, "review_flag": q.review_flag, "author_id": str(q.author_id),
        "author_name": author, "subject_id": attrs["subject_id"], "row_version": q.row_version, "set": st,
        "set_position": q.set_position, "tags": sorted(tags),
        "current": {"id": str(cur.id), "version": cur.version, "stem_html": cur.stem_html, "marks": cur.marks,
                    "difficulty_est": cur.difficulty_est, "time_est_sec": cur.time_est_sec, "language": cur.language,
                    "key": cur.key, "explanation": cur.explanation, "provenance": cur.provenance, "keywords": cur.keywords,
                    "rubric_id": str(cur.rubric_id) if cur.rubric_id else None, "approved_at": cur.approved_at,
                    "ai_meta": cur.ai_meta, "ai_confirmed": cur.ai_confirmed_by is not None,
                    "options": [{"label": o.label, "body_html": o.body_html, "is_correct": o.is_correct,
                                 "feedback": o.feedback, "fixed_position": o.fixed_position} for o in opts]},
        "versions": [{"id": str(v.id), "version": v.version, "created_at": v.created_at, "approved_at": v.approved_at,
                      "provenance": v.provenance} for v in versions],
        "reviews": [dict(r) for r in reviews], "exemplars": [{"id": str(e.id), "level_label": e.level_label,
                                                               "answer_text": e.answer_text, "rationale": e.rationale} for e in exemplars],
        "stats": [dict(x) for x in stats], "usage": [dict(u) for u in usage], "rubric": rubric,
        "missing": [{"field": f, "message": msg} for f, msg in d.missing_metadata(d.ItemDraft(
            q.item_type, q.topic, q.outcome_code, q.cognitive_level, cur.stem_html, cur.marks, cur.difficulty_est, cur.time_est_sec,
            cur.language, list(cur.keywords or []), cur.key,
            [{"label": o.label, "body_html": o.body_html, "is_correct": o.is_correct} for o in opts], cur.explanation,
            str(cur.rubric_id) if cur.rubric_id else None))],
        "can": can,
    }


@router.get("/items/{item_id}")
async def get_item(item_id: uuid.UUID, principal: Auth, response: Response) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        out = await _item_detail(s, principal, item_id)
    set_etag(response, out["row_version"])
    return out


@router.post("/items", status_code=201)
async def create_item(body: ItemIn, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        item_id = await service.create_item(s, principal, body.model_dump(mode="json"))
        similar = await service.similar_items(s, body.subject_id, body.stem_html, exclude=item_id)
    return {"id": str(item_id), "similar": similar}


@router.put("/items/{item_id}")
async def update_item(item_id: uuid.UUID, body: ItemUpdate, principal: Auth, expected: IfMatch, response: Response) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        out = await service.update_item(s, principal, item_id, body.model_dump(mode="json", exclude={"subject_id"}), expected)
    set_etag(response, out["row_version"])
    return out


@router.post("/items/{item_id}/submit")
async def submit_item(item_id: uuid.UUID, principal: Auth) -> dict[str, str]:
    async with unit_of_work(principal) as s:
        await service.submit_item(s, principal, item_id)
    return {"status": "in_review"}


@router.post("/items/{item_id}/review")
async def review_item(item_id: uuid.UUID, body: ReviewIn, principal: Auth) -> dict[str, str]:
    async with unit_of_work(principal) as s:
        status = await service.review_item(s, principal, item_id, body.decision, body.comment, body.confirm_ai)
    return {"status": status}


@router.post("/items/{item_id}/approve")
async def approve_item(item_id: uuid.UUID, principal: Auth, body: ReviewIn | None = None) -> dict[str, str]:
    async with unit_of_work(principal) as s:
        status = await service.review_item(s, principal, item_id, "approved", body.comment if body else None,
                                           body.confirm_ai if body else False)
    return {"status": status}


@router.post("/items/{item_id}/retire")
async def retire_item(item_id: uuid.UUID, body: RetireIn, principal: Auth) -> dict[str, str]:
    async with unit_of_work(principal) as s:
        await service.retire_item(s, principal, item_id, body.reason)
    return {"status": "retired"}


@router.post("/items/ai-draft", status_code=201)
async def ai_draft(body: AiDraftIn, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        ids = await service.ai_draft(s, principal, body.model_dump(mode="json"))
    return {"ids": ids, "count": len(ids)}


@router.post("/items/similar")
async def similar(body: SimilarIn, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        await authorize(principal, "item", "read", "similar", await access.subject(s, body.subject_id))
        return {"items": await service.similar_items(s, body.subject_id, body.stem_html, body.exclude_id)}


@router.put("/items/{item_id}/exemplars")
async def set_exemplars(item_id: uuid.UUID, body: list[ExemplarIn], principal: Auth) -> dict[str, int]:
    async with unit_of_work(principal) as s:
        await authorize(principal, "item", "update", item_id, await access.item(s, item_id))
        q = await s.get(m.Question, item_id)
        assert q is not None
        await s.execute(text("DELETE FROM assess.exemplar WHERE question_version_id = :v"), {"v": q.current_version_id})
        for e in body:
            s.add(m.Exemplar(id=uuid7(), question_version_id=q.current_version_id, level_label=e.level_label,
                             answer_text=e.answer_text, rationale=e.rationale, created_by=principal.id))
        await audit.record(s, principal, "item.exemplars_set", "item", item_id, detail={"count": len(body)})
    return {"count": len(body)}


# --- Rubrics (A-05) ------------------------------------------------------------------------------

async def _rubric(s: Any, rubric_id: uuid.UUID) -> dict[str, Any]:
    r = await s.get(m.Rubric, rubric_id)
    if r is None:
        raise errors.not_found("We could not find that rubric.")
    crit = (await s.execute(select(m.RubricCriterion).where(m.RubricCriterion.rubric_id == rubric_id)
                            .order_by(m.RubricCriterion.position))).scalars().all()
    return {"id": str(r.id), "name": r.name, "kind": r.kind, "max_marks": r.max_marks,
            "subject_id": str(r.subject_id) if r.subject_id else None,
            "criteria": [{"id": str(c.id), "criterion": c.criterion, "weight": c.weight, "levels": c.levels} for c in crit]}


def _rubric_max(body: RubricIn) -> Decimal:
    total = Decimal(0)
    for c in body.criteria:
        for lv in c.levels:
            if not str(lv.get("label", "")).strip() or "marks" not in lv:
                raise errors.field_error("criteria", "INVALID", "Every level needs a label and marks.")
        total += max(Decimal(str(lv["marks"])) for lv in c.levels)
    return total


@router.get("/rubrics")
async def list_rubrics(principal: Auth, subject_id: uuid.UUID | None = None) -> list[dict[str, Any]]:
    await authorize(principal, "rubric", "read")
    async with unit_of_work(principal) as s:
        rows = (await s.execute(text(
            "SELECT r.id, r.name, r.kind, r.max_marks, r.subject_id, sj.code AS subject_code, "
            "(SELECT count(*) FROM assess.rubric_criterion c WHERE c.rubric_id = r.id) AS criteria "
            "FROM assess.rubric r LEFT JOIN core.subject sj ON sj.id = r.subject_id "
            "WHERE CAST(:s AS uuid) IS NULL OR r.subject_id = CAST(:s AS uuid) ORDER BY r.name"), {"s": subject_id})).mappings().all()
    return [dict(r) for r in rows]


@router.get("/rubrics/{rubric_id}")
async def get_rubric(rubric_id: uuid.UUID, principal: Auth) -> dict[str, Any]:
    await authorize(principal, "rubric", "read")
    async with unit_of_work(principal) as s:
        return await _rubric(s, rubric_id)


@router.post("/rubrics", status_code=201)
async def create_rubric(body: RubricIn, principal: Auth) -> dict[str, str]:
    await authorize(principal, "rubric", "create")
    async with unit_of_work(principal) as s:
        r = m.Rubric(id=uuid7(), name=body.name, subject_id=body.subject_id, kind=body.kind, max_marks=_rubric_max(body),
                     created_by=principal.id)
        s.add(r)
        await s.flush()
        for i, c in enumerate(body.criteria):
            s.add(m.RubricCriterion(id=uuid7(), rubric_id=r.id, position=i + 1, criterion=c.criterion, levels=c.levels,
                                    weight=c.weight))
        await audit.record(s, principal, "rubric.created", "rubric", r.id)
    return {"id": str(r.id)}


@router.put("/rubrics/{rubric_id}")
async def update_rubric(rubric_id: uuid.UUID, body: RubricIn, principal: Auth) -> dict[str, str]:
    await authorize(principal, "rubric", "update")
    async with unit_of_work(principal) as s:
        r = await s.get(m.Rubric, rubric_id)
        if r is None:
            raise errors.not_found("We could not find that rubric.")
        used = (await s.execute(text(
            "SELECT count(*) FROM assess.rubric_score rs JOIN assess.rubric_criterion c ON c.id = rs.criterion_id "
            "WHERE c.rubric_id = :r"), {"r": rubric_id})).scalar()
        if used:
            raise errors.state_conflict("This rubric has been used for marking. Create a new rubric instead.")
        r.name, r.kind, r.subject_id, r.max_marks = body.name, body.kind, body.subject_id, _rubric_max(body)
        await s.execute(text("DELETE FROM assess.rubric_criterion WHERE rubric_id = :r"), {"r": rubric_id})
        for i, c in enumerate(body.criteria):
            s.add(m.RubricCriterion(id=uuid7(), rubric_id=r.id, position=i + 1, criterion=c.criterion, levels=c.levels,
                                    weight=c.weight))
        await audit.record(s, principal, "rubric.updated", "rubric", r.id)
    return {"id": str(rubric_id)}


# --- Item sets (FR-AP-QB-10) -------------------------------------------------------------------

@router.get("/item-sets")
async def list_sets(principal: Auth, subject_id: uuid.UUID) -> list[dict[str, Any]]:
    async with unit_of_work(principal) as s:
        await authorize(principal, "item", "read", "sets", await access.subject(s, subject_id))
        rows = (await s.execute(text(
            "SELECT qs.id, qs.title, left(regexp_replace(qs.stimulus_html, '<[^>]+>', ' ', 'g'), 160) AS excerpt, "
            "(SELECT count(*) FROM assess.question q WHERE q.set_id = qs.id) AS items FROM assess.question_set qs "
            "JOIN assess.question_bank b ON b.id = qs.bank_id WHERE b.subject_id = :s ORDER BY qs.title"), {"s": subject_id})).mappings().all()
    return [dict(r) for r in rows]


@router.post("/item-sets", status_code=201)
async def create_set(body: SetIn, principal: Auth) -> dict[str, str]:
    async with unit_of_work(principal) as s:
        await authorize(principal, "item", "create", "set", await access.subject(s, body.subject_id))
        bank = await service.bank_for_subject(s, body.subject_id, principal)
        qs = m.QuestionSet(id=uuid7(), bank_id=bank, title=body.title, stimulus_html=d.sanitise_html(body.stimulus_html),
                           created_by=principal.id)
        s.add(qs)
        await audit.record(s, principal, "item_set.created", "item_set", qs.id)
    return {"id": str(qs.id)}
