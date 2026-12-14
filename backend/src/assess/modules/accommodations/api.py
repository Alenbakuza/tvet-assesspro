"""Accommodations (FR-AP-AC-01..04, BR-AP-11). Records and evidence are restricted to the accessibility
officer; everyone else sees only the effect on a session (for example "+25% time")."""
from __future__ import annotations

import uuid
from datetime import date
from typing import Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from assess.api.deps import Auth, FlexDate
from assess.integrations import notify
from assess.modules.sessions.service import apply_accommodations, effect_of
from assess.shared import audit, errors
from assess.shared import models as m
from assess.shared.authz import authorize
from assess.shared.clock import today, utcnow
from assess.shared.db import unit_of_work
from assess.shared.ids import uuid7

router = APIRouter(tags=["accommodations"])

Kind = Literal["extra_time", "rest_breaks", "reader", "scribe", "large_font", "high_contrast", "screen_reader", "separate_venue", "other"]


class AccommodationIn(BaseModel):
    student_id: uuid.UUID
    kind: Kind
    value: dict[str, Any] = Field(default_factory=dict)
    valid_from: FlexDate
    valid_to: FlexDate | None = None
    notes: str | None = Field(default=None, max_length=4000)
    evidence_file_id: uuid.UUID | None = None


class AccommodationUpdate(BaseModel):
    value: dict[str, Any] | None = None
    valid_to: FlexDate | None = None
    notes: str | None = Field(default=None, max_length=4000)
    status: Literal["active", "expired"] | None = None


class RequestIn(BaseModel):
    kind: Kind
    value: dict[str, Any] = Field(default_factory=dict)
    notes: str = Field(min_length=10, max_length=4000)
    evidence_file_id: uuid.UUID | None = None
    valid_from: FlexDate | None = None


class DecideIn(BaseModel):
    approve: bool
    reason: str | None = Field(default=None, max_length=2000)
    value: dict[str, Any] | None = None
    valid_to: FlexDate | None = None


def _validate(kind: str, value: dict[str, Any]) -> None:
    if kind == "extra_time":
        pct = value.get("pct", 25)
        if not isinstance(pct, int | float) or not 5 <= pct <= 100:
            raise errors.field_error("value.pct", "OUT_OF_RANGE", "Extra time must be between 5 and 100 percent.")
    if kind == "rest_breaks":
        mins = value.get("minutes", 10)
        if not isinstance(mins, int | float) or not 5 <= mins <= 60:
            raise errors.field_error("value.minutes", "OUT_OF_RANGE", "Rest breaks must be between 5 and 60 minutes.")
    if kind == "large_font":
        sc = value.get("scale", 1.5)
        if not isinstance(sc, int | float) or not 1.1 <= sc <= 3:
            raise errors.field_error("value.scale", "OUT_OF_RANGE", "Font scale must be between 1.1 and 3.")


async def _reapply(session: AsyncSession, student_id: uuid.UUID) -> int:
    """Re-apply effects to the student's sessions that have not started yet."""
    rows = (await session.execute(text(
        "SELECT es.id FROM assess.exam_session es JOIN assess.session_candidate sc ON sc.session_id = es.id "
        "WHERE sc.student_id = :s AND es.status IN ('scheduled', 'released', 'open')"), {"s": student_id})).scalars().all()
    for sid in rows:
        es = await session.get(m.ExamSession, sid)
        assert es is not None
        await apply_accommodations(session, es)
    return len(rows)


def _row(r: Any, restricted: bool) -> dict[str, Any]:
    d = dict(r)
    d["effect"] = effect_of(d["kind"], d.get("value") or {})
    if not restricted:
        for k in ("notes", "evidence_file_id", "decision_reason"):
            d.pop(k, None)
    return d


SELECT = ("SELECT ac.id, ac.student_id, st.student_no, st.first_name || ' ' || st.last_name AS student_name, ac.kind, ac.value, "
          "ac.valid_from, ac.valid_to, ac.status, ac.source, ac.notes, ac.evidence_file_id, ac.decision_reason, ac.decided_at, "
          "ac.created_at, d.full_name AS decided_by, f.filename AS evidence_name FROM assess.accommodation ac "
          "JOIN core.student st ON st.id = ac.student_id LEFT JOIN core.staff d ON d.id = ac.decided_by "
          "LEFT JOIN core.file f ON f.id = ac.evidence_file_id ")


@router.get("/accommodations")
async def list_accommodations(principal: Auth, status: str | None = None, q: str | None = None) -> list[dict[str, Any]]:
    async with unit_of_work(principal) as s:
        await authorize(principal, "accommodation", "read", "*", {"student_id": ""})
        rows = (await s.execute(text(
            SELECT + "WHERE (CAST(:st AS text) IS NULL OR ac.status = CAST(:st AS text)) AND (CAST(:q AS text) IS NULL OR "
            "st.student_no ILIKE '%' || CAST(:q AS text) || '%' OR (st.first_name || ' ' || st.last_name) ILIKE '%' || CAST(:q AS text) || '%') "
            "ORDER BY (ac.status = 'pending') DESC, ac.created_at DESC LIMIT 500"), {"st": status, "q": q})).mappings().all()
        await audit.record(s, principal, "accommodation.list_viewed", "accommodation", "*", detail={"count": len(rows)})
    return [_row(r, True) for r in rows]


@router.post("/accommodations", status_code=201)
async def create(body: AccommodationIn, principal: Auth) -> dict[str, str]:
    _validate(body.kind, body.value)
    if body.valid_to and body.valid_to < body.valid_from:
        raise errors.field_error("valid_to", "BEFORE_START", "The end date is before the start date.")
    async with unit_of_work(principal) as s:
        await authorize(principal, "accommodation", "create", "new", {"student_id": str(body.student_id)})
        ac = m.Accommodation(id=uuid7(), student_id=body.student_id, kind=body.kind, value=body.value, valid_from=body.valid_from,
                             valid_to=body.valid_to, notes=body.notes, evidence_file_id=body.evidence_file_id, status="active",
                             source="officer", decided_by=principal.id, decided_at=utcnow(), created_by=principal.id)
        s.add(ac)
        await s.flush()
        n = await _reapply(s, body.student_id)
        await audit.record(s, principal, "accommodation.created", "accommodation", ac.id, detail={"kind": body.kind, "sessions": n})
    return {"id": str(ac.id)}


@router.put("/accommodations/{accommodation_id}")
async def update(accommodation_id: uuid.UUID, body: AccommodationUpdate, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        ac = await s.get(m.Accommodation, accommodation_id, with_for_update=True)
        if ac is None:
            raise errors.not_found("We could not find that accommodation.")
        await authorize(principal, "accommodation", "update", ac.id, {"student_id": str(ac.student_id)})
        if body.value is not None:
            _validate(ac.kind, body.value)
            ac.value = body.value
        if body.valid_to is not None:
            ac.valid_to = body.valid_to
        if body.notes is not None:
            ac.notes = body.notes
        if body.status:
            ac.status = body.status
        n = await _reapply(s, ac.student_id)
        await audit.record(s, principal, "accommodation.updated", "accommodation", ac.id, detail={"sessions": n})
        await s.flush()
        return {"status": ac.status, "row_version": ac.row_version}


@router.post("/accommodations/{accommodation_id}/decide")
async def decide(accommodation_id: uuid.UUID, body: DecideIn, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        ac = await s.get(m.Accommodation, accommodation_id, with_for_update=True)
        if ac is None:
            raise errors.not_found("We could not find that request.")
        await authorize(principal, "accommodation", "decide", ac.id, {"student_id": str(ac.student_id)})
        if ac.status != "pending":
            raise errors.state_conflict("This request is already decided.")
        if not body.approve and not (body.reason or "").strip():
            raise errors.field_error("reason", "REQUIRED", "Give the student a reason.")
        if body.value is not None:
            _validate(ac.kind, body.value)
            ac.value = body.value
        ac.status = "active" if body.approve else "rejected"
        ac.decision_reason, ac.decided_by, ac.decided_at = body.reason, principal.id, utcnow()
        if body.valid_to:
            ac.valid_to = body.valid_to
        n = await _reapply(s, ac.student_id) if body.approve else 0
        await notify.send(s, person_id=ac.student_id, person_kind="student", template_id="assess.accommodation_decided",
                          params={"decision": "approved" if body.approve else "not approved"}, dedupe_key=f"acd:{ac.id}",
                          link="/accommodations")
        await audit.record(s, principal, f"accommodation.{ac.status}", "accommodation", ac.id, detail={"sessions": n})
    return {"status": ac.status}


@router.post("/me/accommodation-requests", status_code=201)
async def request(body: RequestIn, principal: Auth) -> dict[str, str]:
    if principal.kind != "student" or principal.student_id is None:
        raise errors.forbidden("Requests are made by students.")
    _validate(body.kind, body.value)
    async with unit_of_work(principal) as s:
        await authorize(principal, "accommodation", "request", "new", {"student_id": str(principal.student_id)})
        if body.evidence_file_id:
            owner = (await s.execute(text("SELECT owner_id FROM core.file WHERE id = :f"), {"f": body.evidence_file_id})).scalar()
            if owner != principal.student_id:
                raise errors.field_error("evidence_file_id", "NOT_YOURS", "Upload the evidence again.")
        ac = m.Accommodation(id=uuid7(), student_id=principal.student_id, kind=body.kind, value=body.value,
                             valid_from=body.valid_from or today(), notes=body.notes, evidence_file_id=body.evidence_file_id,
                             status="pending", source="student_request", created_by=principal.id)
        s.add(ac)
        await audit.record(s, principal, "accommodation.requested", "accommodation", ac.id, detail={"kind": body.kind})
    return {"id": str(ac.id)}


@router.get("/me/accommodations")
async def mine(principal: Auth) -> list[dict[str, Any]]:
    if principal.kind != "student":
        raise errors.forbidden()
    async with unit_of_work(principal) as s:
        rows = (await s.execute(text(SELECT + "WHERE ac.student_id = :me ORDER BY ac.created_at DESC"),
                                {"me": principal.student_id})).mappings().all()
    out = []
    for r in rows:
        d = _row(r, False)
        d["decision_reason"] = r["decision_reason"]  # the student sees why a request was not approved
        out.append(d)
    return out


@router.get("/students/{student_id}/accommodations/effects")
async def effects(student_id: uuid.UUID, principal: Auth, on: date | None = None) -> list[dict[str, Any]]:
    """Effects only, for the exams office and invigilators (FR-AP-AC-04)."""
    async with unit_of_work(principal) as s:
        await authorize(principal, "accommodation", "read_effects", "*", {"student_id": str(student_id)})
        rows = (await s.execute(text(
            "SELECT kind, value, valid_from, valid_to FROM assess.accommodation WHERE student_id = :s AND status = 'active' "
            "AND valid_from <= :d AND (valid_to IS NULL OR valid_to >= :d)"), {"s": student_id, "d": on or today()})).mappings().all()
    return [{"effect": effect_of(r["kind"], r["value"] or {}), "valid_to": r["valid_to"]} for r in rows]
