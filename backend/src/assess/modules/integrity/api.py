"""Integrity API (section 7.3, screens G-01..G-04)."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import text

from assess.api.deps import Auth
from assess.modules.integrity import service
from assess.modules.marking.service import script_code
from assess.shared import audit, errors
from assess.shared.authz import authorize
from assess.shared.db import unit_of_work

router = APIRouter(tags=["integrity"])


class CaseIn(BaseModel):
    source: Literal["invigilator", "similarity", "anomaly", "marker", "report"]
    title: str = Field(min_length=5, max_length=200)
    summary: str | None = Field(default=None, max_length=8000)
    student_id: uuid.UUID | None = None
    attempt_id: uuid.UUID | None = None
    assessment_id: uuid.UUID | None = None
    incident_id: uuid.UUID | None = None
    similarity_report_id: uuid.UUID | None = None
    anomaly_id: uuid.UUID | None = None
    marks_hold: bool = True
    evidence_file_ids: list[uuid.UUID] = Field(default_factory=list, max_length=10)


class CaseUpdate(BaseModel):
    status: Literal["open", "investigating", "hearing"] | None = None
    hearing_at: datetime | None = None
    summary: str | None = Field(default=None, max_length=8000)
    statement: str | None = Field(default=None, max_length=8000)
    party: Literal["student", "witness", "officer", "invigilator"] = "officer"
    evidence_file_ids: list[uuid.UUID] = Field(default_factory=list, max_length=10)


class OutcomeIn(BaseModel):
    outcome: Literal["no_case", "warning", "mark_penalty", "zero", "referred"]
    sanction: str | None = Field(default=None, max_length=2000)
    penalty_marks: float | None = Field(default=None, gt=0)


class SimilarityIn(BaseModel):
    assessment_id: uuid.UUID
    paper_item_id: uuid.UUID | None = None


class ReviewIn(BaseModel):
    outcome: Literal["dismissed", "incident"]
    note: str | None = Field(default=None, max_length=2000)


@router.get("/integrity/cases")
async def cases(principal: Auth, status: str | None = None) -> list[dict[str, Any]]:
    async with unit_of_work(principal) as s:
        await authorize(principal, "integrity_case", "read", "*")
        rows = (await s.execute(text(
            "SELECT c.id, c.reference, c.title, c.source, c.status, c.outcome, c.marks_hold, c.created_at, c.hearing_at, c.decided_at, "
            "st.student_no, st.first_name || ' ' || st.last_name AS student_name, a.name AS assessment_name, sj.code AS subject_code, "
            "o.full_name AS owner FROM assess.integrity_case c JOIN core.student st ON st.id = c.student_id "
            "LEFT JOIN assess.assessment a ON a.id = c.assessment_id LEFT JOIN core.subject sj ON sj.id = a.subject_id "
            "JOIN core.staff o ON o.id = c.owner_id WHERE (CAST(:st AS text) IS NULL OR c.status = CAST(:st AS text)) "
            "ORDER BY (c.status IN ('decided', 'closed')), c.created_at DESC"), {"st": status})).mappings().all()
    return [dict(r) for r in rows]


@router.post("/integrity/cases", status_code=201)
async def open_case(body: CaseIn, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        return await service.open_case(s, principal, body.model_dump())


@router.get("/integrity/cases/{case_id}")
async def get_case(case_id: uuid.UUID, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        await authorize(principal, "integrity_case", "read", case_id, hide_existence=True)
        c = (await s.execute(text(
            "SELECT c.*, st.student_no, st.first_name || ' ' || st.last_name AS student_name, a.name AS assessment_name, "
            "o.full_name AS owner FROM assess.integrity_case c JOIN core.student st ON st.id = c.student_id "
            "LEFT JOIN assess.assessment a ON a.id = c.assessment_id JOIN core.staff o ON o.id = c.owner_id WHERE c.id = :id"),
            {"id": case_id})).mappings().first()
        if c is None:
            raise errors.not_found("We could not find that case.")
        timeline, incidents, sims, anomalies = [], [], [], []
        if c["attempt_id"]:
            timeline = [dict(r) for r in (await s.execute(text(
                "SELECT event, at, detail FROM assess.attempt_event WHERE attempt_id = :a ORDER BY at LIMIT 500"),
                {"a": c["attempt_id"]})).mappings().all()]
            sims = [dict(r) for r in (await s.execute(text(
                "SELECT sr.id, sr.score_pct, sr.spans, sr.provider, sr.status, pi.position, r1.answer_text AS text_a, r2.answer_text AS text_b "
                "FROM assess.similarity_report sr LEFT JOIN assess.paper_item pi ON pi.id = sr.paper_item_id "
                "LEFT JOIN assess.response r1 ON r1.attempt_id = sr.attempt_id AND r1.paper_item_id = sr.paper_item_id "
                "LEFT JOIN assess.response r2 ON r2.attempt_id = sr.other_attempt_id AND r2.paper_item_id = sr.paper_item_id "
                "WHERE sr.attempt_id = :a OR sr.other_attempt_id = :a"), {"a": c["attempt_id"]})).mappings().all()]
            anomalies = [dict(r) for r in (await s.execute(text(
                "SELECT id, rule, score, reasons, outcome FROM assess.anomaly WHERE attempt_id = :a"), {"a": c["attempt_id"]})).mappings().all()]
        incidents = [dict(r) for r in (await s.execute(text(
            "SELECT i.id, i.category, i.description, i.created_at, st.full_name AS recorded_by FROM assess.exam_incident i "
            "JOIN core.staff st ON st.id = i.recorded_by WHERE i.id = :i OR i.escalated_case_id = :c"),
            {"i": c["incident_id"], "c": case_id})).mappings().all()]
        files = [dict(r) for r in (await s.execute(text(
            "SELECT id, filename, content_type, size_bytes FROM core.file WHERE id = ANY(:ids)"),
            {"ids": list(c["evidence_file_ids"] or [])})).mappings().all()]
        await audit.record(s, principal, "integrity.case_viewed", "integrity_case", case_id)
    out = dict(c)
    out["script_code"] = script_code(c["attempt_id"]) if c["attempt_id"] else None
    return {**out, "timeline": timeline, "incidents": incidents, "similarity": sims, "anomalies": anomalies, "files": files}


@router.put("/integrity/cases/{case_id}")
async def update_case(case_id: uuid.UUID, body: CaseUpdate, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        return await service.update_case(s, principal, case_id, body.model_dump(exclude_none=True))


@router.post("/integrity/cases/{case_id}/outcome")
async def outcome(case_id: uuid.UUID, body: OutcomeIn, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        return await service.outcome(s, principal, case_id, body.model_dump())


@router.post("/similarity/checks")
async def similarity(body: SimilarityIn, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        return await service.similarity_check(s, principal, body.assessment_id, body.paper_item_id)


@router.get("/similarity/reports")
async def similarity_reports(principal: Auth, assessment_id: uuid.UUID | None = None, status: str | None = "open") -> list[dict[str, Any]]:
    async with unit_of_work(principal) as s:
        await authorize(principal, "integrity_case", "similarity", "*")
        rows = (await s.execute(text(
            "SELECT sr.id, sr.attempt_id, sr.other_attempt_id, sr.score_pct, sr.status, sr.created_at, sr.provider, pi.position, "
            "a.name AS assessment_name, sj.code AS subject_code FROM assess.similarity_report sr "
            "LEFT JOIN assess.paper_item pi ON pi.id = sr.paper_item_id LEFT JOIN assess.assessment a ON a.id = sr.assessment_id "
            "LEFT JOIN core.subject sj ON sj.id = a.subject_id WHERE (CAST(:a AS uuid) IS NULL OR sr.assessment_id = CAST(:a AS uuid)) "
            "AND (CAST(:st AS text) IS NULL OR sr.status = CAST(:st AS text)) ORDER BY sr.score_pct DESC LIMIT 300"),
            {"a": assessment_id, "st": status})).mappings().all()
    return [{**dict(r), "script_a": script_code(r["attempt_id"]), "script_b": script_code(r["other_attempt_id"]) if r["other_attempt_id"] else None}
            for r in rows]


@router.post("/similarity/reports/{report_id}/dismiss")
async def dismiss_similarity(report_id: uuid.UUID, principal: Auth) -> dict[str, str]:
    async with unit_of_work(principal) as s:
        await authorize(principal, "integrity_case", "update", report_id)
        await s.execute(text("UPDATE assess.similarity_report SET status = 'dismissed' WHERE id = :r"), {"r": report_id})
        await audit.record(s, principal, "integrity.similarity_dismissed", "similarity_report", report_id)
    return {"status": "dismissed"}


@router.get("/integrity/anomalies")
async def anomalies(principal: Auth, open_only: bool = True) -> list[dict[str, Any]]:
    async with unit_of_work(principal) as s:
        await authorize(principal, "integrity_case", "review_anomaly", "*")
        rows = (await s.execute(text(
            "SELECT an.id, an.attempt_id, an.rule, an.score, an.reasons, an.outcome, an.created_at, st.student_no, "
            "st.first_name || ' ' || st.last_name AS student_name, a.name AS assessment_name, sj.code AS subject_code "
            "FROM assess.anomaly an JOIN assess.attempt at ON at.id = an.attempt_id JOIN assess.session_candidate sc ON sc.id = at.session_candidate_id "
            "JOIN core.student st ON st.id = sc.student_id JOIN assess.exam_session es ON es.id = sc.session_id "
            "JOIN assess.assessment a ON a.id = es.assessment_id JOIN core.subject sj ON sj.id = a.subject_id "
            "WHERE (NOT :o OR an.outcome IS NULL) ORDER BY an.score DESC, an.created_at DESC LIMIT 300"), {"o": open_only})).mappings().all()
    return [dict(r) for r in rows]


@router.post("/integrity/anomalies/{anomaly_id}/review")
async def review_anomaly(anomaly_id: uuid.UUID, body: ReviewIn, principal: Auth) -> dict[str, str]:
    async with unit_of_work(principal) as s:
        await authorize(principal, "integrity_case", "review_anomaly", anomaly_id)
        await s.execute(text("UPDATE assess.anomaly SET outcome = :o, reviewed_by = :by, reviewed_at = now() WHERE id = :a"),
                        {"o": body.outcome, "by": principal.id, "a": anomaly_id})
        await audit.record(s, principal, "integrity.anomaly_reviewed", "anomaly", anomaly_id, detail={"outcome": body.outcome},
                           reason=body.note)
    return {"status": body.outcome}


@router.post("/integrity/anomalies/score")
async def run_scoring(principal: Auth, assessment_id: uuid.UUID | None = None) -> dict[str, int]:
    async with unit_of_work(principal) as s:
        await authorize(principal, "integrity_case", "review_anomaly", "*")
        return {"new": await service.score_anomalies(s, assessment_id)}
