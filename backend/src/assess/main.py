"""AssessPro API (ADR-01: a modular monolith; the exam API is a separate deployment of the same code,
see exam_main.py)."""
from __future__ import annotations

import asyncio
import importlib
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

import structlog
from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from assess.api import common, errors
from assess.observability import configure_logging
from assess.settings import get_settings
from assess.shared.db import dispose_engine

API_PREFIX = "/api/v1/assess"
STAFF_MODULES = ("items", "papers", "sessions", "invigilation", "marking", "results", "appeals", "accommodations", "integrity",
                 "analytics", "admin")


def routers(include_staff: bool = True, include_exam: bool = True) -> list[APIRouter]:
    out: list[APIRouter] = []
    if include_staff:
        out.append(common.router)
        out += [importlib.import_module(f"assess.modules.{n}.api").router for n in STAFF_MODULES]
    if include_exam:
        out.append(importlib.import_module("assess.modules.exam.api").router)
    return out


def build_app(title: str, *, include_staff: bool, include_exam: bool, scheduler: bool) -> FastAPI:
    s = get_settings()
    configure_logging()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        stop = asyncio.Event()
        task = None
        if scheduler:
            from assess.workers.__main__ import scheduler_loop

            task = asyncio.create_task(scheduler_loop(stop))
        yield
        stop.set()
        if task:
            await task
        await dispose_engine()

    app = FastAPI(title=title, version=s.version, lifespan=lifespan, openapi_url="/openapi.json",
                  docs_url="/docs" if not s.is_production else None, redoc_url=None,
                  description="Assessment and examinations: item bank, papers, secure delivery, marking, results (ITS-SAD-AP-001).")
    errors.install(app)
    app.add_middleware(CORSMiddleware, allow_origins=s.cors_origins, allow_credentials=False,
                       allow_methods=["GET", "POST", "PUT", "DELETE"],
                       allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "If-Match", "X-Request-ID", "Range",
                                      "Accept-Language", "X-SafeExamBrowser-RequestHash", "X-SafeExamBrowser-ConfigKeyHash"],
                       expose_headers=["ETag", "X-Request-ID", "Retry-After", "X-Package-SHA256", "Content-Range", "Content-Disposition"])
    log = structlog.get_logger("assess.http")

    @app.middleware("http")
    async def context(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        rid = (request.headers.get("x-request-id") or uuid.uuid4().hex)[:64]
        request.state.request_id = rid
        structlog.contextvars.bind_contextvars(request_id=rid)
        start = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Request-ID"] = rid
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Cache-Control", "private, no-store")
        if not request.url.path.endswith("/stream"):
            log.info("request", method=request.method, path=request.url.path, status=response.status_code,
                     ms=round((time.perf_counter() - start) * 1000, 1))
        structlog.contextvars.clear_contextvars()
        return response

    for r in routers(include_staff, include_exam):
        app.include_router(r, prefix=API_PREFIX)
    if include_staff and s.expose_dev_endpoints and not s.is_production:
        app.include_router(common.dev, prefix=API_PREFIX)

    @app.get("/healthz", include_in_schema=False)
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/readyz", include_in_schema=False)
    async def readyz() -> dict[str, str]:
        from sqlalchemy import text

        from assess.shared.db import session_factory

        async with session_factory()() as session:
            await session.execute(text("SELECT 1"))
        return {"status": "ready"}

    return app


def create_app() -> FastAPI:
    s = get_settings()
    return build_app("AssessPro API", include_staff=True, include_exam=s.include_exam_routes, scheduler=s.run_scheduler_in_api)


app = create_app()
