"""Invigilator console API (section 7.3, screens I-01..I-06)."""
from __future__ import annotations

import asyncio
import json
import uuid
from typing import Any, Literal

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import text

from assess.api.deps import Auth
from assess.modules.invigilation import service
from assess.shared import access
from assess.shared.authz import authorize
from assess.shared.db import unit_of_work
from assess.shared.events import _json_default

router = APIRouter(tags=["invigilation"])


class ReasonOpt(BaseModel):
    reason: str | None = Field(default=None, max_length=2000)


class ReasonReq(BaseModel):
    reason: str = Field(min_length=3, max_length=2000)


class PresentIn(BaseModel):
    method: Literal["qr", "search", "manual"] = "search"
    identity_checked: bool
    note: str | None = Field(default=None, max_length=1000)


class ExtendIn(BaseModel):
    minutes: int = Field(ge=1, le=240)
    reason: str = Field(min_length=3, max_length=2000)
    attempt_ids: list[uuid.UUID] = Field(default_factory=list, max_length=500)


class AttemptActionIn(BaseModel):
    reason: str | None = Field(default=None, max_length=2000)
    minutes: int | None = Field(default=None, ge=1, le=240)


class IncidentIn(BaseModel):
    category: Literal["misconduct", "disturbance", "technical", "medical", "other"]
    description: str = Field(min_length=5, max_length=8000)
    session_candidate_id: uuid.UUID | None = None
    evidence_file_ids: list[uuid.UUID] = Field(default_factory=list, max_length=10)
    lock_attempt: bool = False


class ScanIn(BaseModel):
    code: str = Field(min_length=3, max_length=200)


def _control_route(action: str) -> Any:
    async def handler(session_id: uuid.UUID, principal: Auth, body: ReasonOpt | None = None) -> dict[str, Any]:
        async with unit_of_work(principal) as s:
            return await service.control(s, principal, session_id, action, body.reason if body else None)

    handler.__name__ = f"session_{action}"
    return handler


for _action in ("open", "start", "pause", "resume", "close"):
    router.add_api_route(f"/sessions/{{session_id}}/{_action}", _control_route(_action), methods=["POST"],
                         summary=f"Session control: {_action}")


@router.post("/sessions/{session_id}/extend")
async def extend(session_id: uuid.UUID, body: ExtendIn, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        return await service.extend(s, principal, session_id, body.minutes, body.reason, body.attempt_ids)


@router.post("/sessions/{session_id}/scan")
async def scan(session_id: uuid.UUID, body: ScanIn, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        return await service.scan(s, principal, session_id, body.code)


@router.post("/sessions/{session_id}/candidates/{candidate_id}/present")
async def present(session_id: uuid.UUID, candidate_id: uuid.UUID, body: PresentIn, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        return await service.present(s, principal, session_id, candidate_id, body.method, body.identity_checked, body.note)


@router.post("/sessions/{session_id}/candidates/{candidate_id}/absent")
async def absent(session_id: uuid.UUID, candidate_id: uuid.UUID, principal: Auth) -> dict[str, str]:
    async with unit_of_work(principal) as s:
        await service.absent(s, principal, session_id, candidate_id)
    return {"status": "absent"}


@router.post("/sessions/{session_id}/candidates/{candidate_id}/token")
async def new_token(session_id: uuid.UUID, candidate_id: uuid.UUID, body: ReasonReq, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        return await service.new_token(s, principal, session_id, candidate_id, body.reason)


def _attempt_route(action: str) -> Any:
    async def handler(session_id: uuid.UUID, attempt_id: uuid.UUID, principal: Auth, body: AttemptActionIn | None = None) -> dict[str, Any]:
        b = body or AttemptActionIn()
        async with unit_of_work(principal) as s:
            return await service.attempt_action(s, principal, session_id, attempt_id, action, b.reason, b.minutes)

    handler.__name__ = f"attempt_{action}"
    return handler


for _action in ("lock", "unlock", "submit", "offline"):
    router.add_api_route(f"/sessions/{{session_id}}/attempts/{{attempt_id}}/{_action}", _attempt_route(_action), methods=["POST"],
                         summary=f"Attempt: {_action}")


@router.get("/sessions/{session_id}/incidents")
async def incidents(session_id: uuid.UUID, principal: Auth) -> list[dict[str, Any]]:
    async with unit_of_work(principal) as s:
        await authorize(principal, "session", "read", session_id, await access.session_attrs(s, session_id))
        rows = (await s.execute(text(
            "SELECT i.id, i.category, i.description, i.created_at, i.escalated_case_id, st.full_name AS recorded_by, "
            "sc.seat_no, stu.first_name || ' ' || stu.last_name AS candidate FROM assess.exam_incident i "
            "JOIN core.staff st ON st.id = i.recorded_by LEFT JOIN assess.session_candidate sc ON sc.id = i.session_candidate_id "
            "LEFT JOIN core.student stu ON stu.id = sc.student_id WHERE i.session_id = :s ORDER BY i.created_at DESC"),
            {"s": session_id})).mappings().all()
    return [dict(r) for r in rows]


@router.post("/sessions/{session_id}/incidents", status_code=201)
async def record_incident(session_id: uuid.UUID, body: IncidentIn, principal: Auth) -> dict[str, str]:
    async with unit_of_work(principal) as s:
        iid = await service.incident(s, principal, session_id, body.model_dump())
    return {"id": str(iid)}


@router.get("/sessions/{session_id}/monitor")
async def monitor(session_id: uuid.UUID, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        await authorize(principal, "session", "monitor", session_id, await access.session_attrs(s, session_id))
        return await service.monitor(s, session_id)


@router.get("/sessions/{session_id}/monitor/stream")
async def monitor_stream(session_id: uuid.UUID, principal: Auth, request: Request) -> StreamingResponse:
    """Server-sent events: a snapshot every three seconds while the console is open (section 7.3)."""
    async with unit_of_work(principal) as s:
        await authorize(principal, "session", "monitor", session_id, await access.session_attrs(s, session_id))

    async def gen() -> Any:
        last = ""
        idle = 0
        while not await request.is_disconnected():
            async with unit_of_work(principal) as s:
                snap = await service.monitor(s, session_id)
            body = json.dumps(snap, default=_json_default)
            if body != last or idle >= 5:
                yield f"event: snapshot\ndata: {body}\n\n"
                last, idle = body, 0
            else:
                idle += 1
                yield ": keep-alive\n\n"
            if snap["status"] in ("closed", "cancelled"):
                break
            await asyncio.sleep(3)

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@router.post("/alerts/{alert_id}/acknowledge")
async def acknowledge(alert_id: uuid.UUID, principal: Auth) -> dict[str, str]:
    async with unit_of_work(principal) as s:
        await service.acknowledge(s, principal, alert_id)
    return {"status": "acknowledged"}
