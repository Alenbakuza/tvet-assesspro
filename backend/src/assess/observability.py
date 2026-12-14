"""Structured JSON logs (section 13.2). No personal data, secrets or message bodies."""
from __future__ import annotations

import logging
import sys
from typing import Any

import structlog

from assess.settings import get_settings


def configure_logging() -> None:
    s = get_settings()
    shared: list[Any] = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
    ]
    renderer = structlog.dev.ConsoleRenderer() if s.environment in ("local",) else structlog.processors.JSONRenderer()
    structlog.configure(
        processors=[*shared, structlog.processors.dict_tracebacks if s.environment != "local" else structlog.processors.format_exc_info,
                    lambda _, __, ev: {**ev, "service": s.service_name, "version": s.version, "environment": s.environment},
                    renderer],
        wrapper_class=structlog.make_filtering_bound_logger(logging.INFO if s.environment != "test" else logging.WARNING),
        logger_factory=structlog.PrintLoggerFactory(sys.stdout),
        cache_logger_on_first_use=True,
    )
