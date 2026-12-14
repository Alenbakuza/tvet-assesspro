"""Exception handlers producing RFC 9457 problem+json (section 7.2)."""
from __future__ import annotations

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm.exc import StaleDataError

from assess.shared import audit
from assess.shared.db import unit_of_work
from assess.shared.errors import AppError

log = structlog.get_logger("assess.api")

PROBLEM_BASE = "https://errors.smarttvet.example/assess/"

CONSTRAINT_CODES = {
    "ux_appeal_one_open_per_result": ("CONFLICT", "There is already an open appeal for this result."),
    "session_candidate_session_id_student_id_key": ("CONFLICT", "The student is already entered for this session."),
    "ux_result_batch_one_open": ("CONFLICT", "There is already an open result batch for this assessment."),
    "question_tag_question_id_tag_key": ("CONFLICT", "The item already has this tag."),
    "seb_config_name_key": ("CONFLICT", "A secure browser configuration with this name already exists."),
    "attempt_receipt_ref_key": ("CONFLICT", "Duplicate receipt reference."),
}


def problem(request: Request, status: int, code: str, title: str, detail: str | None = None,
            errors: list[dict[str, str]] | None = None, extra: dict[str, object] | None = None) -> JSONResponse:
    body: dict[str, object] = {
        "type": PROBLEM_BASE + code.lower().replace("_", "-"),
        "title": title,
        "status": status,
        "code": code,
        "detail": detail or title,
        "instance": request.url.path,
        "request_id": getattr(request.state, "request_id", None),
    }
    if errors:
        body["errors"] = errors
    if extra:
        body.update({k: v for k, v in extra.items() if k in {"checks", "current", "action", "flags", "window", "similar", "exceptions", "blocking"}})
    headers = {"Retry-After": "30"} if status in (429, 503) else None
    return JSONResponse(body, status_code=status, media_type="application/problem+json", headers=headers)


def install(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(request: Request, exc: AppError) -> JSONResponse:
        if exc.status == 403 and getattr(request.state, "principal", None) is not None:
            try:  # Denials are audited (10.6, J-11) in their own transaction.
                async with unit_of_work(None) as s:
                    await audit.record(s, request.state.principal, "authz.denied",
                                       str(exc.extra.get("resource_kind", "api")),
                                       exc.extra.get("resource_id", request.url.path), outcome="denied",
                                       detail={"path": request.url.path, "action": exc.extra.get("action")})
            except Exception:
                log.exception("audit.denied_write_failed")
        log.info("request.error", code=exc.code, status=exc.status, path=request.url.path)
        return problem(request, exc.status, exc.code, exc.title, exc.detail,
                       [e.as_dict() for e in exc.errors] or None, exc.extra)

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        errs = []
        for e in exc.errors():
            loc = [str(x) for x in e.get("loc", []) if x not in ("body", "query", "path", "header")]
            errs.append({"field": ".".join(loc) or "request", "code": str(e.get("type", "invalid")).upper(),
                         "message": str(e.get("msg", "Invalid value"))})
        return problem(request, 422, "VALIDATION_FAILED", "Validation failed", f"{len(errs)} field(s) are invalid", errs)

    @app.exception_handler(StaleDataError)
    async def _stale(request: Request, exc: StaleDataError) -> JSONResponse:
        return problem(request, 412, "PRECONDITION_FAILED", "This record changed, review and retry")

    @app.exception_handler(IntegrityError)
    async def _integrity(request: Request, exc: IntegrityError) -> JSONResponse:
        name = getattr(getattr(exc.orig, "diag", None), "constraint_name", None) or ""
        code, msg = CONSTRAINT_CODES.get(name, ("CONFLICT", "The change conflicts with existing data."))
        log.warning("db.integrity", constraint=name)
        return problem(request, 409, code, "Conflict", msg)

    @app.exception_handler(DBAPIError)
    async def _dbapi(request: Request, exc: DBAPIError) -> JSONResponse:
        sqlstate = getattr(exc.orig, "sqlstate", None)
        if sqlstate == "23514":  # check_violation raised by a guard trigger
            return problem(request, 409, "CONFLICT", "Conflict", str(getattr(exc.orig, "diag", None) and exc.orig.diag.message_primary))  # type: ignore[union-attr]
        if sqlstate == "42501":
            log.error("db.privilege_violation")
            return problem(request, 403, "FORBIDDEN", "You do not have access")
        if sqlstate == "57014":
            return problem(request, 503, "UPSTREAM_UNAVAILABLE", "The request took too long. Try again.")
        log.exception("db.error", sqlstate=sqlstate)
        return problem(request, 500, "INTERNAL_ERROR", "Something went wrong",
                       "Something went wrong on our side. Quote the request id if you contact support.")

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        log.exception("request.unhandled", path=request.url.path)
        return problem(request, 500, "INTERNAL_ERROR", "Something went wrong",
                       "Something went wrong on our side. Quote the request id if you contact support.")
