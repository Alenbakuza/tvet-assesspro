"""Shared API dependencies: principal resolution, ETags, idempotency keys, paging and the exam client."""
from __future__ import annotations

import base64
import re
import uuid
from datetime import date
from typing import Annotated, Any

from fastapi import Depends, Request, Response
from pydantic import BeforeValidator

from assess.shared import errors
from assess.shared.auth import Principal, bearer_token, decode_exam_token, decode_token, resolve_principal
from assess.shared.db import session_factory


# Student tokens reach only these routes. Everything else is staff-only by default, so a new staff
# endpoint that forgets a role check still refuses students (defence in depth, section 7.2).
STUDENT_ROUTES = ("/me", "/config", "/uploads", "/files/", "/exam/practice-tests", "/notifications")


def _student_may_call(path: str) -> bool:
    rel = path.split("/api/v1/assess", 1)[-1]
    return any(rel == r or rel.startswith(r.rstrip("/") + "/") or (r.endswith("/") and rel.startswith(r)) for r in STUDENT_ROUTES)


async def current_principal(request: Request) -> Principal:
    token = bearer_token(request)
    if not token:
        raise errors.unauthenticated("Sign in to continue.")
    claims = decode_token(token)
    async with session_factory()() as session, session.begin():
        principal = await resolve_principal(session, claims)
    principal.request_id = request.state.request_id
    principal.ip = request.client.host if request.client else None
    if principal.kind == "student" and not _student_may_call(request.url.path):
        raise errors.forbidden("This part of AssessPro is for staff.")
    request.state.principal = principal
    return principal


Auth = Annotated[Principal, Depends(current_principal)]


async def exam_principal(request: Request) -> Principal:
    """Exam client principal: bound to one attempt and one client instance (FR-AP-EX-05, EX-12)."""
    token = bearer_token(request)
    if not token:
        raise errors.unauthenticated("Sign in with your exam token.")
    claims = decode_exam_token(token)
    p = Principal(id=uuid.UUID(claims["sub"]), kind="exam", roles={"exam_client"}, display_name="Candidate",
                  attempt_id=uuid.UUID(claims["sub"]), session_id=uuid.UUID(claims["sid"]),
                  client_id=uuid.UUID(claims["cid"]))
    p.request_id = request.state.request_id
    p.ip = request.client.host if request.client else None
    request.state.principal = p
    return p


ExamAuth = Annotated[Principal, Depends(exam_principal)]


def idempotency_key(request: Request) -> str | None:
    return request.headers.get("idempotency-key")


IdemKey = Annotated[str | None, Depends(idempotency_key)]


def if_match(request: Request) -> int | None:
    raw = request.headers.get("if-match")
    if raw is None:
        return None
    m = re.fullmatch(r'(?:W/)?"?(\d+)"?', raw.strip())
    if not m:
        raise errors.validation_failed("If-Match must be the ETag returned by the API")
    return int(m.group(1))


IfMatch = Annotated[int | None, Depends(if_match)]


def check_version(expected: int | None, actual: int) -> None:
    """412 PRECONDITION_FAILED when the client's ETag is stale (section 7.1)."""
    if expected is not None and expected != actual:
        raise errors.precondition_failed("This record changed since you opened it. Review the latest version and retry.")


def set_etag(response: Response, version: int) -> None:
    response.headers["ETag"] = f'"{version}"'


def _flex_date(v: Any) -> Any:
    if isinstance(v, str) and re.fullmatch(r"\d{4}/\d{2}/\d{2}", v):
        return v.replace("/", "-")
    if isinstance(v, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}T.*", v):
        return v[:10]  # a full timestamp from a browser: the calendar date is what filters need
    return v


FlexDate = Annotated[date, BeforeValidator(_flex_date)]


def parse_uuid(value: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except ValueError as e:
        raise errors.not_found("We could not find that record.") from e


def page_params(limit: int = 50, cursor: str | None = None) -> tuple[int, int]:
    """Opaque cursor pagination (section 7.1): ?limit=50&cursor=<opaque>, maximum limit 200."""
    if limit < 1 or limit > 200:
        raise errors.field_error("limit", "OUT_OF_RANGE", "limit must be between 1 and 200")
    offset = 0
    if cursor:
        try:
            offset = int(base64.urlsafe_b64decode(cursor + "==").decode().removeprefix("o:"))
        except ValueError as e:
            raise errors.field_error("cursor", "INVALID", "The cursor is not valid") from e
    return limit, max(0, offset)


Page = Annotated[tuple[int, int], Depends(page_params)]


def paged(items: list[Any], total: int, page: tuple[int, int]) -> dict[str, Any]:
    limit, offset = page
    nxt = offset + limit
    cursor = base64.urlsafe_b64encode(f"o:{nxt}".encode()).decode().rstrip("=") if nxt < total else None
    return {"items": items, "next_cursor": cursor, "total": total}
