"""Exam client API (section 7.3, /exam/*). Served by the exam API deployment (exam_main.py) and, locally,
by the main API as well."""
from __future__ import annotations

import random
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import text

from assess.api.deps import Auth, ExamAuth
from assess.modules.exam import service
from assess.modules.marking.domain import auto_mark
from assess.shared import errors
from assess.shared import models as m
from assess.shared.clock import utcnow
from assess.shared.db import unit_of_work

router = APIRouter(prefix="/exam", tags=["exam"])


class TokenIn(BaseModel):
    token: str = Field(min_length=4, max_length=24)
    client_id: uuid.UUID


class ResponseIn(BaseModel):
    paper_item_id: uuid.UUID
    revision: int = Field(ge=1)
    answer: Any = None
    flagged: bool = False
    time_spent_sec: int | None = Field(default=None, ge=0, le=86400)


class ResponsesIn(BaseModel):
    responses: list[ResponseIn] = Field(max_length=300)


class HeartbeatIn(BaseModel):
    client_time: datetime | None = None
    online: bool = True
    fullscreen: bool | None = None


class EventIn(BaseModel):
    event: str = Field(max_length=40)
    at: datetime | None = None
    detail: dict[str, Any] | None = None


class EventsIn(BaseModel):
    events: list[EventIn] = Field(max_length=200)


class HandIn(BaseModel):
    lower: bool = False


class SubmitIn(BaseModel):
    confirm: Literal[True]
    responses: list[ResponseIn] = Field(default_factory=list, max_length=300)


class ReadinessIn(BaseModel):
    workstation_id: uuid.UUID
    checks: dict[str, dict[str, Any]] = Field(max_length=20)


class PracticeAnswersIn(BaseModel):
    client_ref: uuid.UUID
    answers: dict[str, Any] = Field(max_length=100)


def _headers(request: Request) -> dict[str, str]:
    return {k.lower(): v for k, v in request.headers.items()}


def _url(request: Request) -> str:
    # The hash covers the absolute URL the browser requested (section 8.4). Behind the gateway the
    # public base URL is used; see spec-deviations.md.
    return str(request.url)


@router.post("/auth/token")
async def exchange(body: TokenIn, request: Request) -> dict[str, Any]:
    source = request.client.host if request.client else "unknown"
    async with unit_of_work(None) as s:
        return await service.exchange_token(s, body.token, body.client_id, source, _headers(request), _url(request))


@router.get("/sessions/{session_id}/package")
async def get_package(session_id: uuid.UUID, p: ExamAuth, request: Request) -> Response:
    """Encrypted package. Supports a simple Range header so an interrupted download can resume; the
    checksum header lets the client verify the whole file before decrypting."""
    async with unit_of_work(None) as s:
        blob, sha = await service.package(s, p, session_id)
    headers = {"X-Package-SHA256": sha, "Accept-Ranges": "bytes", "ETag": f'"{sha[:32]}"', "Cache-Control": "no-store"}
    rng = request.headers.get("range")
    if rng and rng.startswith("bytes="):
        try:
            start_s, end_s = rng.removeprefix("bytes=").split("-", 1)
            start = int(start_s)
            end = int(end_s) if end_s else len(blob) - 1
        except ValueError:
            start, end = 0, len(blob) - 1
        if 0 <= start <= end < len(blob):
            headers["Content-Range"] = f"bytes {start}-{end}/{len(blob)}"
            return Response(blob[start:end + 1], status_code=206, media_type="application/octet-stream", headers=headers)
    return Response(blob, media_type="application/octet-stream", headers=headers)


@router.post("/attempts/{attempt_id}/key")
async def key(attempt_id: uuid.UUID, p: ExamAuth) -> dict[str, Any]:
    async with unit_of_work(None) as s:
        return await service.release_key(s, p, attempt_id)


@router.get("/attempts/{attempt_id}/state")
async def state(attempt_id: uuid.UUID, p: ExamAuth) -> dict[str, Any]:
    async with unit_of_work(None) as s:
        return await service.state(s, p, attempt_id)


@router.put("/attempts/{attempt_id}/responses")
async def responses(attempt_id: uuid.UUID, body: ResponsesIn, p: ExamAuth) -> dict[str, Any]:
    async with unit_of_work(None) as s:
        return await service.save_responses(s, p, attempt_id, [r.model_dump(mode="json") for r in body.responses])


@router.post("/attempts/{attempt_id}/heartbeat")
async def heartbeat(attempt_id: uuid.UUID, body: HeartbeatIn, p: ExamAuth) -> dict[str, Any]:
    async with unit_of_work(None) as s:
        return await service.heartbeat(s, p, attempt_id, body.model_dump(mode="json"))


@router.post("/attempts/{attempt_id}/events")
async def client_events(attempt_id: uuid.UUID, body: EventsIn, p: ExamAuth) -> dict[str, int]:
    async with unit_of_work(None) as s:
        return await service.client_events(s, p, attempt_id, [e.model_dump(mode="json") for e in body.events])


@router.post("/attempts/{attempt_id}/hand")
async def hand(attempt_id: uuid.UUID, body: HandIn, p: ExamAuth) -> dict[str, Any]:
    async with unit_of_work(None) as s:
        return await service.raise_hand(s, p, attempt_id, body.lower)


@router.post("/attempts/{attempt_id}/submit")
async def submit(attempt_id: uuid.UUID, body: SubmitIn, p: ExamAuth) -> dict[str, Any]:
    async with unit_of_work(None) as s:
        if body.responses:
            at = await s.get(m.Attempt, attempt_id)
            if at is not None and at.status in ("in_progress", "offline"):
                await service.save_responses(s, p, attempt_id, [r.model_dump(mode="json") for r in body.responses])
        return await service.submit(s, p, attempt_id, kind="manual")


@router.post("/readiness")
async def readiness(body: ReadinessIn, request: Request) -> dict[str, Any]:
    """Workstation readiness check (FR-AP-EX-06). Run from the exam client's check screen on each lab
    computer before the session. It only records check results for a known workstation."""
    source = request.client.host if request.client else "unknown"
    service._rate_limit(f"ready:{source}")
    allowed = {"browser", "seb", "clock", "network", "storage", "display", "crypto", "fullscreen"}
    checks = {k: {"ok": bool(v.get("ok")), "detail": str(v.get("detail", ""))[:200]} for k, v in body.checks.items() if k in allowed}
    async with unit_of_work(None) as s:
        ws = await s.get(m.Workstation, body.workstation_id)
        if ws is None or not ws.active:
            raise errors.not_found("This workstation is not registered. Ask the exam officer to add it.")
        ws.readiness, ws.last_readiness_at = checks, utcnow()
        ok = all(c["ok"] for c in checks.values())
        return {"workstation": ws.label, "ok": ok, "checked_at": ws.last_readiness_at}


@router.get("/workstations/{workstation_id}")
async def workstation(workstation_id: uuid.UUID) -> dict[str, Any]:
    async with unit_of_work(None) as s:
        row = (await s.execute(text(
            "SELECT w.id, w.label, w.seat_no, v.name AS venue FROM assess.workstation w JOIN assess.venue v ON v.id = w.venue_id "
            "WHERE w.id = :w AND w.active"), {"w": workstation_id})).mappings().first()
    if row is None:
        raise errors.not_found("This workstation is not registered.")
    return dict(row)


# Practice tests (FR-AP-EX-15): the same client, student sign-in, only practice items, results are
# kept for the student and never mix with formal assessment.

@router.get("/practice-tests")
async def practice_tests(principal: Auth) -> list[dict[str, Any]]:
    if principal.kind != "student":
        raise errors.forbidden("Practice tests are for students.")
    async with unit_of_work(principal) as s:
        rows = (await s.execute(text(
            "SELECT pt.id, pt.name, pt.duration_min, cardinality(pt.question_version_ids) AS items, sj.code AS subject_code, "
            "sj.name AS subject_name, (SELECT max(pr.score / nullif(pr.max_score, 0) * 100) FROM assess.practice_result pr "
            " WHERE pr.practice_test_id = pt.id AND pr.student_id = :st) AS best_pct, "
            "(SELECT count(*) FROM assess.practice_result pr WHERE pr.practice_test_id = pt.id AND pr.student_id = :st) AS tries "
            "FROM assess.practice_test pt LEFT JOIN core.subject sj ON sj.id = pt.subject_id WHERE pt.active "
            "AND (pt.subject_id IS NULL OR pt.subject_id IN (SELECT e.subject_id FROM core.enrolment e WHERE e.student_id = :st "
            " AND e.status = 'enrolled')) ORDER BY pt.name"), {"st": principal.student_id})).mappings().all()
    return [dict(r) for r in rows]


async def _practice_items(s: Any, pt: m.PracticeTest) -> list[dict[str, Any]]:
    rows = (await s.execute(text(
        "SELECT v.id, v.stem_html, v.key, v.explanation, v.media, q.item_type, "
        "(SELECT json_agg(json_build_object('label', o.label, 'body_html', o.body_html, 'is_correct', o.is_correct, 'position', o.position) ORDER BY o.position) "
        " FROM assess.question_option o WHERE o.version_id = v.id) AS options "
        "FROM assess.question_version v JOIN assess.question q ON q.id = v.question_id WHERE v.id = ANY(:ids)"),
        {"ids": pt.question_version_ids})).mappings().all()
    order = {vid: i for i, vid in enumerate(pt.question_version_ids)}
    return sorted([dict(r) for r in rows], key=lambda r: order.get(r["id"], 0))


@router.get("/practice-tests/{test_id}")
async def practice_test(test_id: uuid.UUID, principal: Auth) -> dict[str, Any]:
    if principal.kind != "student":
        raise errors.forbidden("Practice tests are for students.")
    async with unit_of_work(principal) as s:
        pt = await s.get(m.PracticeTest, test_id)
        if pt is None or not pt.active:
            raise errors.not_found("We could not find that practice test.")
        items = await _practice_items(s, pt)
    out = []
    for i, it in enumerate(items, 1):
        pairs = (it["key"] or {}).get("pairs") or []
        opts = [{"label": o["label"], "body_html": o["body_html"]} for o in (it["options"] or [])]
        if it["item_type"] == "ordering":
            random.Random(f"{pt.id}:{it['id']}").shuffle(opts)
        out.append({"id": str(it["id"]), "number": i, "item_type": it["item_type"], "stem_html": it["stem_html"], "media": it["media"],
                    "options": opts,
                    "matching": {"left": [p[0] for p in pairs], "right": sorted(p[1] for p in pairs)} if pairs else None,
                    "blanks": len((it["key"] or {}).get("blanks") or []) or None})
    return {"id": str(pt.id), "name": pt.name, "duration_min": pt.duration_min, "permitted_tools": pt.permitted_tools, "items": out}


@router.post("/practice-tests/{test_id}/results")
async def practice_result(test_id: uuid.UUID, body: PracticeAnswersIn, principal: Auth) -> dict[str, Any]:
    """Marks a practice attempt on the server and returns feedback with explanations. Idempotent by client_ref."""
    if principal.kind != "student" or principal.student_id is None:
        raise errors.forbidden("Practice tests are for students.")
    async with unit_of_work(principal) as s:
        pt = await s.get(m.PracticeTest, test_id)
        if pt is None or not pt.active:
            raise errors.not_found("We could not find that practice test.")
        items = await _practice_items(s, pt)
        feedback, score, total = [], Decimal(0), Decimal(0)
        for it in items:
            marks = Decimal(1)
            ans = body.answers.get(str(it["id"]))
            ans_text = ans.get("text") if isinstance(ans, dict) else None
            got = auto_mark(it["item_type"], it["key"], it["options"] or [], ans if isinstance(ans, dict) else None, ans_text, marks)
            total += marks
            score += got or 0
            feedback.append({"id": str(it["id"]), "awarded": got, "max": marks, "auto_marked": got is not None,
                             "explanation": it["explanation"],
                             "correct": [o["label"] for o in (it["options"] or []) if o.get("is_correct")]})
        await s.execute(text(
            "INSERT INTO assess.practice_result (practice_test_id, student_id, client_ref, score, max_score, completed_at) "
            "VALUES (:t, :s, :c, :sc, :mx, now()) ON CONFLICT DO NOTHING"),
            {"t": pt.id, "s": principal.student_id, "c": body.client_ref, "sc": score, "mx": total})
    return {"score": score, "max_score": total, "pct": round(float(score / total * 100), 1) if total else 0, "feedback": feedback}
