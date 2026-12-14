"""Administration (FR-AP-AD-01..05): business parameters with effective dates, venues and workstations,
secure exam browser configurations, grade scales, the exam calendar, staff roles and the audit trail."""
from __future__ import annotations

import hashlib
import json
import secrets
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import text

from assess.api.deps import Auth, FlexDate, Page, paged
from assess.shared import audit, errors, params
from assess.shared import models as m
from assess.shared.authz import authorize
from assess.shared.clock import utcnow
from assess.shared.db import unit_of_work
from assess.shared.ids import uuid7

router = APIRouter(prefix="/admin", tags=["admin"])


class SettingIn(BaseModel):
    key: str = Field(max_length=80)
    value: Any
    effective_from: datetime | None = None
    reason: str = Field(min_length=5, max_length=1000)


class VenueIn(BaseModel):
    campus_id: uuid.UUID
    name: str = Field(min_length=2, max_length=120)
    kind: Literal["computer_lab", "hall", "classroom"]
    capacity: int = Field(ge=1, le=2000)
    accessible: bool = False
    active: bool = True
    layout_cols: int = Field(default=6, ge=1, le=30)


class WorkstationsIn(BaseModel):
    count: int = Field(ge=1, le=300)
    prefix: str = Field(default="WS", max_length=10)


class SebIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    settings: dict[str, Any] = Field(default_factory=dict)
    active: bool = True


class Boundary(BaseModel):
    min: Decimal = Field(ge=0, le=100)
    symbol: str = Field(min_length=1, max_length=10)
    label: str | None = Field(default=None, max_length=60)


class GradeScaleIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    effective_from: FlexDate
    boundaries: list[Boundary] = Field(min_length=2, max_length=20)
    pass_symbols: list[str] = Field(default_factory=list)
    pass_pct: Decimal = Field(default=Decimal(50), ge=0, le=100)


class CalendarIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    period_id: uuid.UUID | None = None
    kind: Literal["exam_window", "marking", "results_release", "appeal_window", "supplementary"]
    starts_on: FlexDate
    ends_on: FlexDate


class StaffUpdate(BaseModel):
    roles: list[str] | None = None
    subject_ids: list[uuid.UUID] | None = None
    access_expires_at: datetime | None = None
    active: bool | None = None


def _check_value(key: str, value: Any) -> None:
    default = params.DEFAULTS[key]
    if isinstance(default, bool):
        if not isinstance(value, bool):
            raise errors.field_error("value", "TYPE", "Choose yes or no.")
    elif isinstance(default, int | float):
        if not isinstance(value, int | float) or isinstance(value, bool) or value < 0:
            raise errors.field_error("value", "TYPE", "Enter a positive number.")
        if key.endswith("_pct") and value > 100:
            raise errors.field_error("value", "OUT_OF_RANGE", "A percentage cannot be more than 100.")
    elif isinstance(default, list):
        if not isinstance(value, list) or not all(isinstance(x, dict) and x.get("code") and x.get("label") for x in value):
            raise errors.field_error("value", "TYPE", "Each check needs a code and a label.")


@router.get("/settings")
async def settings(principal: Auth) -> list[dict[str, Any]]:
    async with unit_of_work(principal) as s:
        await authorize(principal, "admin", "manage_settings", "*")
        current = await params.all_current(s)
        history = (await s.execute(text(
            "SELECT st.key, st.value, st.effective_from, st.reason, st.changed_at, sf.full_name AS changed_by FROM core.setting st "
            "LEFT JOIN core.staff sf ON sf.id = st.changed_by ORDER BY st.key, st.effective_from DESC"))).mappings().all()
    hist: dict[str, list[dict[str, Any]]] = {}
    for h in history:
        hist.setdefault(h["key"], []).append(dict(h))
    return [{"key": k, "value": v, "default": params.DEFAULTS[k], "history": hist.get(k, [])[:10]} for k, v in current.items()]


@router.post("/settings", status_code=201)
async def set_setting(body: SettingIn, principal: Auth) -> dict[str, str]:
    if body.key not in params.DEFAULTS:
        raise errors.field_error("key", "UNKNOWN", "That setting does not exist.")
    _check_value(body.key, body.value)
    eff = body.effective_from or utcnow()
    async with unit_of_work(principal) as s:
        await authorize(principal, "admin", "manage_settings", "*")
        await s.execute(text(
            "INSERT INTO core.setting (key, value, effective_from, changed_by, reason) VALUES (:k, CAST(:v AS jsonb), :e, :by, :r)"),
            {"k": body.key, "v": json.dumps(body.value), "e": eff, "by": principal.id, "r": body.reason})
        await audit.record(s, principal, "setting.changed", "setting", body.key, detail={"value": body.value, "effective_from": eff},
                           reason=body.reason)
    return {"key": body.key}


@router.get("/venues")
async def venues(principal: Auth) -> list[dict[str, Any]]:
    if not principal.has("administrator", "exam_officer", "invigilator"):
        raise errors.forbidden()
    async with unit_of_work(principal) as s:
        rows = (await s.execute(text(
            "SELECT v.*, c.name AS campus_name, (SELECT count(*) FROM assess.workstation w WHERE w.venue_id = v.id AND w.active) AS workstations, "
            "(SELECT count(*) FROM assess.workstation w WHERE w.venue_id = v.id AND w.active AND w.last_readiness_at > now() - interval '2 hours' "
            " AND NOT EXISTS (SELECT 1 FROM jsonb_each(w.readiness) j WHERE (j.value->>'ok')::boolean IS NOT TRUE)) AS ready "
            "FROM assess.venue v JOIN core.campus c ON c.id = v.campus_id ORDER BY c.name, v.name"))).mappings().all()
    return [dict(r) for r in rows]


@router.post("/venues", status_code=201)
async def create_venue(body: VenueIn, principal: Auth) -> dict[str, str]:
    async with unit_of_work(principal) as s:
        await authorize(principal, "admin", "manage_venues", "*")
        v = m.Venue(id=uuid7(), created_by=principal.id, **body.model_dump())
        s.add(v)
        await audit.record(s, principal, "venue.created", "venue", v.id, detail={"name": body.name})
    return {"id": str(v.id)}


@router.put("/venues/{venue_id}")
async def update_venue(venue_id: uuid.UUID, body: VenueIn, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        await authorize(principal, "admin", "manage_venues", "*")
        v = await s.get(m.Venue, venue_id, with_for_update=True)
        if v is None:
            raise errors.not_found("We could not find that venue.")
        for k, val in body.model_dump().items():
            setattr(v, k, val)
        await audit.record(s, principal, "venue.updated", "venue", v.id)
        await s.flush()
        return {"row_version": v.row_version}


@router.post("/venues/{venue_id}/workstations", status_code=201)
async def add_workstations(venue_id: uuid.UUID, body: WorkstationsIn, principal: Auth) -> dict[str, int]:
    async with unit_of_work(principal) as s:
        await authorize(principal, "admin", "manage_venues", "*")
        v = await s.get(m.Venue, venue_id)
        if v is None:
            raise errors.not_found("We could not find that venue.")
        have = (await s.execute(text("SELECT coalesce(max(seat_no), 0) FROM assess.workstation WHERE venue_id = :v"), {"v": v.id})).scalar() or 0
        for i in range(1, body.count + 1):
            n = have + i
            s.add(m.Workstation(id=uuid7(), venue_id=v.id, label=f"{body.prefix}-{n:02d}", seat_no=n, active=True, created_by=principal.id))
        await audit.record(s, principal, "venue.workstations_added", "venue", v.id, detail={"count": body.count})
    return {"added": body.count}


@router.get("/seb-configs")
async def seb_configs(principal: Auth) -> list[dict[str, Any]]:
    if not principal.has("administrator", "exam_officer"):
        raise errors.forbidden()
    async with unit_of_work(principal) as s:
        rows = (await s.execute(text("SELECT id, name, settings, active, encode(config_hash, 'hex') AS config_hash, created_at "
                                     "FROM assess.seb_config ORDER BY name"))).mappings().all()
    return [dict(r) for r in rows]


@router.post("/seb-configs", status_code=201)
async def create_seb(body: SebIn, principal: Auth) -> dict[str, str]:
    """A configuration's Browser Exam Key is generated here and loaded into the lab's SEB profile; only
    its hash checks are done at request time (FR-AP-EX-04)."""
    settings = {"allowQuit": False, "allowClipboard": False, "browserViewMode": "fullscreen", "allowSpellCheck": False,
                "URLFilterEnable": True, **body.settings}
    canonical = json.dumps(settings, sort_keys=True).encode()
    async with unit_of_work(principal) as s:
        await authorize(principal, "admin", "manage_seb", "*")
        cfg = m.SebConfig(id=uuid7(), name=body.name, settings=settings, active=body.active, config_hash=hashlib.sha256(canonical).digest(),
                          browser_exam_key=secrets.token_bytes(32), created_by=principal.id)
        s.add(cfg)
        await audit.record(s, principal, "seb.created", "seb_config", cfg.id)
    return {"id": str(cfg.id)}


@router.get("/seb-configs/{config_id}/key")
async def seb_key(config_id: uuid.UUID, principal: Auth) -> dict[str, str]:
    """Administrators fetch the key to install in the lab image. Every read is audited."""
    async with unit_of_work(principal) as s:
        await authorize(principal, "admin", "manage_seb", "*")
        cfg = await s.get(m.SebConfig, config_id)
        if cfg is None:
            raise errors.not_found("We could not find that configuration.")
        await audit.record(s, principal, "seb.key_read", "seb_config", cfg.id)
        return {"browser_exam_key": cfg.browser_exam_key.hex()}


@router.get("/grade-scales")
async def grade_scales(principal: Auth) -> list[dict[str, Any]]:
    async with unit_of_work(principal) as s:
        rows = (await s.execute(text("SELECT id, name, effective_from, boundaries, pass_symbols, pass_pct, created_at FROM assess.grade_scale "
                                     "ORDER BY effective_from DESC, name"))).mappings().all()
    return [dict(r) for r in rows]


@router.post("/grade-scales", status_code=201)
async def create_scale(body: GradeScaleIn, principal: Auth) -> dict[str, str]:
    """Grade scales are versioned by effective date: a new scale never rewrites an older one (FR-AP-AD-03)."""
    mins = sorted(b.min for b in body.boundaries)
    if mins[0] != 0:
        raise errors.field_error("boundaries", "NO_ZERO", "The lowest band must start at 0.")
    if len(set(mins)) != len(mins):
        raise errors.field_error("boundaries", "DUPLICATE", "Two bands start at the same percentage.")
    async with unit_of_work(principal) as s:
        await authorize(principal, "admin", "manage_grade_scales", "*")
        g = m.GradeScale(id=uuid7(), name=body.name, effective_from=body.effective_from,
                         boundaries=[b.model_dump(mode="json") for b in body.boundaries], pass_symbols=body.pass_symbols,
                         pass_pct=body.pass_pct, created_by=principal.id)
        s.add(g)
        await audit.record(s, principal, "grade_scale.created", "grade_scale", g.id)
    return {"id": str(g.id)}


@router.get("/calendar")
async def calendar(principal: Auth, period_id: uuid.UUID | None = None) -> list[dict[str, Any]]:
    async with unit_of_work(principal) as s:
        rows = (await s.execute(text(
            "SELECT c.id, c.name, c.kind, c.starts_on, c.ends_on, p.name AS period_name FROM assess.exam_calendar c "
            "LEFT JOIN core.academic_period p ON p.id = c.period_id WHERE (CAST(:p AS uuid) IS NULL OR c.period_id = CAST(:p AS uuid)) "
            "ORDER BY c.starts_on"), {"p": period_id})).mappings().all()
    return [dict(r) for r in rows]


@router.post("/calendar", status_code=201)
async def add_calendar(body: CalendarIn, principal: Auth) -> dict[str, str]:
    if body.ends_on < body.starts_on:
        raise errors.field_error("ends_on", "BEFORE_START", "The end date is before the start date.")
    async with unit_of_work(principal) as s:
        await authorize(principal, "admin", "manage_calendar", "*")
        c = m.ExamCalendar(id=uuid7(), created_by=principal.id, **body.model_dump())
        s.add(c)
        await audit.record(s, principal, "calendar.added", "exam_calendar", c.id)
    return {"id": str(c.id)}


@router.delete("/calendar/{entry_id}", status_code=204)
async def delete_calendar(entry_id: uuid.UUID, principal: Auth) -> None:
    async with unit_of_work(principal) as s:
        await authorize(principal, "admin", "manage_calendar", "*")
        await s.execute(text("DELETE FROM assess.exam_calendar WHERE id = :i"), {"i": entry_id})
        await audit.record(s, principal, "calendar.removed", "exam_calendar", entry_id)


@router.get("/staff")
async def staff(principal: Auth, role: str | None = None, q: str | None = None) -> list[dict[str, Any]]:
    async with unit_of_work(principal) as s:
        await authorize(principal, "admin", "manage_staff", "*")
        rows = (await s.execute(text(
            "SELECT id, staff_no, full_name, email, roles, department, subject_ids, access_expires_at, active FROM core.staff "
            "WHERE (CAST(:r AS text) IS NULL OR CAST(:r AS text) = ANY(roles)) AND (CAST(:q AS text) IS NULL OR full_name ILIKE '%' || "
            "CAST(:q AS text) || '%' OR staff_no ILIKE '%' || CAST(:q AS text) || '%') ORDER BY full_name"), {"r": role, "q": q})).mappings().all()
    return [dict(r) for r in rows]


@router.put("/staff/{staff_id}")
async def update_staff(staff_id: uuid.UUID, body: StaffUpdate, principal: Auth) -> dict[str, str]:
    from assess.shared.auth import STAFF_ROLES

    if body.roles is not None and not set(body.roles) <= STAFF_ROLES:
        raise errors.field_error("roles", "UNKNOWN", "Unknown role.")
    if body.roles is not None and "external_moderator" in body.roles and body.access_expires_at is None:
        raise errors.field_error("access_expires_at", "REQUIRED", "External moderator access must have an end date.")
    async with unit_of_work(principal) as s:
        await authorize(principal, "admin", "manage_staff", "*")
        if staff_id == principal.id and body.roles is not None and "administrator" not in body.roles:
            raise errors.forbidden("You cannot remove your own administrator role.")
        sets, vals = [], {"id": staff_id}
        for k, v in body.model_dump(exclude_none=True).items():
            sets.append(f"{k} = :{k}")
            vals[k] = v
        if sets:
            await s.execute(text(f"UPDATE core.staff SET {', '.join(sets)} WHERE id = :id"), vals)
        await audit.record(s, principal, "staff.updated", "staff", staff_id, detail=body.model_dump(mode="json", exclude_none=True))
    return {"status": "updated"}


@router.get("/audit")
async def audit_log(principal: Auth, page: Page, action: str | None = None, resource_kind: str | None = None,
                    resource_id: str | None = None, on: date | None = None) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        await authorize(principal, "admin", "read_audit", "*")
        where = ("(CAST(:a AS text) IS NULL OR e.action LIKE CAST(:a AS text) || '%') AND (CAST(:k AS text) IS NULL OR e.resource_kind = CAST(:k AS text)) "
                 "AND (CAST(:r AS text) IS NULL OR e.resource_id = CAST(:r AS text)) AND (CAST(:d AS date) IS NULL OR e.at::date = CAST(:d AS date))")
        args = {"a": action, "k": resource_kind, "r": resource_id, "d": on}
        total = (await s.execute(text(f"SELECT count(*) FROM core.audit_entry e WHERE {where}"), args)).scalar() or 0
        rows = (await s.execute(text(
            f"SELECT e.seq, e.at, e.action, e.resource_kind, e.resource_id, e.outcome, e.detail, e.reason, e.actor_role, "
            f"coalesce(st.full_name, CASE WHEN e.actor_id IS NULL THEN 'System' ELSE 'Student' END) AS actor "
            f"FROM core.audit_entry e LEFT JOIN core.staff st ON st.id = e.actor_id WHERE {where} ORDER BY e.seq DESC LIMIT :l OFFSET :o"),
            {**args, "l": page[0], "o": page[1]})).mappings().all()
        await audit.record(s, principal, "audit.viewed", "audit", "*", detail={"filter": {k: v for k, v in args.items() if v}})
    return paged([dict(r) for r in rows], total, page)


@router.get("/audit/verify")
async def verify(principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        await authorize(principal, "admin", "read_audit", "*")
        ok, n = await audit.verify_chain(s)
    return {"ok": ok, "entries": n}
