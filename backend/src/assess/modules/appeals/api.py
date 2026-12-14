"""Appeals API (section 7.3, screens S-04, R-06)."""
from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import text

from assess.api.deps import Auth
from assess.modules.appeals import service
from assess.modules.appeals.domain import APPEAL
from assess.modules.marking.service import script_code
from assess.shared import errors
from assess.shared.authz import authorize
from assess.shared.db import unit_of_work

router = APIRouter(tags=["appeals"])


class AppealIn(BaseModel):
    result_id: uuid.UUID
    kind: Literal["query", "appeal"] = "appeal"
    reason: str = Field(min_length=20, max_length=4000)
    evidence_file_ids: list[uuid.UUID] = Field(default_factory=list, max_length=5)


class TriageIn(BaseModel):
    accept: bool
    reason: str | None = Field(default=None, max_length=2000)


class RemarkIn(BaseModel):
    marker_id: uuid.UUID


class DecisionIn(BaseModel):
    final_marks: Decimal = Field(ge=0)
    note: str = Field(min_length=5, max_length=4000)


SELECT = (
    "SELECT ap.id, ap.reference, ap.kind, ap.status, ap.outcome, ap.reason, ap.submitted_at, ap.decided_at, ap.decision_note, "
    "ap.previous_marks, ap.remark_marks, ap.final_marks, ap.fee_ref, ap.evidence_file_ids, r.id AS result_id, r.raw_marks, r.percentage, "
    "r.symbol, r.attempt_id, a.name AS assessment_name, a.total_marks, sj.code AS subject_code, sj.name AS subject_name, "
    "st.student_no, st.first_name || ' ' || st.last_name AS student_name, d.full_name AS decided_by "
    "FROM assess.appeal ap JOIN assess.result r ON r.id = ap.result_id JOIN assess.assessment a ON a.id = r.assessment_id "
    "JOIN core.subject sj ON sj.id = a.subject_id JOIN core.student st ON st.id = ap.student_id "
    "LEFT JOIN core.staff d ON d.id = ap.decided_by ")


@router.post("/me/appeals", status_code=201)
async def submit(body: AppealIn, principal: Auth) -> dict[str, Any]:
    if principal.kind != "student":
        raise errors.forbidden("Appeals are submitted by students.")
    async with unit_of_work(principal) as s:
        return await service.submit(s, principal, body.model_dump())


@router.get("/me/appeals")
async def my_appeals(principal: Auth) -> list[dict[str, Any]]:
    if principal.kind != "student":
        raise errors.forbidden()
    async with unit_of_work(principal) as s:
        rows = (await s.execute(text(SELECT + "WHERE ap.student_id = :me ORDER BY ap.submitted_at DESC"),
                                {"me": principal.student_id})).mappings().all()
        events = (await s.execute(text(
            "SELECT e.appeal_id, e.event, e.at FROM assess.appeal_event e JOIN assess.appeal ap ON ap.id = e.appeal_id "
            "WHERE ap.student_id = :me ORDER BY e.at"), {"me": principal.student_id})).all()
    hist: dict[Any, list[dict[str, Any]]] = {}
    for aid, ev, at in events:
        hist.setdefault(aid, []).append({"event": ev, "at": at})
    out = []
    for r in rows:
        d = {k: v for k, v in dict(r).items() if k not in ("attempt_id", "student_no", "student_name", "decided_by")}
        d["history"] = hist.get(r["id"], [])
        out.append(d)
    return out


@router.get("/appeals")
async def list_appeals(principal: Auth, status: str | None = None) -> list[dict[str, Any]]:
    async with unit_of_work(principal) as s:
        await authorize(principal, "appeal", "read", "*", {"student_id": ""})
        rows = (await s.execute(text(
            SELECT + "WHERE (CAST(:st AS text) IS NULL OR ap.status = CAST(:st AS text)) "
            "AND (:all OR a.subject_id = ANY(:subs) OR sj.department = :dept) ORDER BY (ap.status IN ('decided', 'closed', 'rejected')), "
            "ap.submitted_at"), {"st": status, "all": principal.has("exam_officer"), "subs": principal.subject_ids,
                                 "dept": principal.department or ""})).mappings().all()
    return [{**{k: v for k, v in dict(r).items() if k != "attempt_id"},
             "script_code": script_code(r["attempt_id"]) if r["attempt_id"] else None} for r in rows]


@router.get("/appeals/{appeal_id}")
async def get_appeal(appeal_id: uuid.UUID, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        await authorize(principal, "appeal", "read", appeal_id, {"student_id": ""}, hide_existence=True)
        r = (await s.execute(text(SELECT + "WHERE ap.id = :id"), {"id": appeal_id})).mappings().first()
        if r is None:
            raise errors.not_found("We could not find that appeal.")
        events = (await s.execute(text(
            "SELECT e.event, e.at, e.detail, st.full_name AS actor FROM assess.appeal_event e LEFT JOIN core.staff st ON st.id = e.actor_id "
            "WHERE e.appeal_id = :id ORDER BY e.at"), {"id": appeal_id})).mappings().all()
        markers = (await s.execute(text(
            "SELECT DISTINCT st.id, st.full_name, ma.role FROM assess.marking_assignment ma JOIN core.staff st ON st.id = ma.marker_id "
            "WHERE ma.attempt_id = :a"), {"a": r["attempt_id"]})).mappings().all() if r["attempt_id"] else []
        remark = (await s.execute(text(
            "SELECT ma.id, ma.status, st.full_name FROM assess.marking_assignment ma JOIN core.staff st ON st.id = ma.marker_id "
            "WHERE ma.appeal_id = :id"), {"id": appeal_id})).mappings().first()
    return {**{k: v for k, v in dict(r).items() if k != "attempt_id"},
            "script_code": script_code(r["attempt_id"]) if r["attempt_id"] else None,
            "events": [dict(e) for e in events], "previous_markers": [dict(x) for x in markers],
            "remark": dict(remark) if remark else None, "allowed_actions": APPEAL.allowed_actions(r["status"])}


@router.post("/appeals/{appeal_id}/triage")
async def triage(appeal_id: uuid.UUID, body: TriageIn, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        return await service.triage(s, principal, appeal_id, body.accept, body.reason)


@router.post("/appeals/{appeal_id}/assign-remark")
async def assign_remark(appeal_id: uuid.UUID, body: RemarkIn, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        return await service.assign_remark(s, principal, appeal_id, body.marker_id)


@router.post("/appeals/{appeal_id}/review")
async def review(appeal_id: uuid.UUID, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        return await service.review(s, principal, appeal_id)


@router.post("/appeals/{appeal_id}/decision")
async def decision(appeal_id: uuid.UUID, body: DecisionIn, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        return await service.decide(s, principal, appeal_id, body.final_marks, body.note)


@router.post("/appeals/{appeal_id}/close")
async def close(appeal_id: uuid.UUID, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        return await service.close(s, principal, appeal_id)
