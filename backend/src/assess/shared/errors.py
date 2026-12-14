"""Error model (section 7.2): RFC 9457 problem+json with stable codes."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any


@dataclass
class FieldError:
    field: str
    code: str
    message: str

    def as_dict(self) -> dict[str, str]:
        return {"field": self.field, "code": self.code, "message": self.message}


@dataclass
class AppError(Exception):
    code: str
    status: int
    title: str
    detail: str | None = None
    errors: list[FieldError] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)

    def __str__(self) -> str:
        return f"{self.code}: {self.detail or self.title}"


def _mk(code: str, status: int, title: str) -> Callable[..., AppError]:
    def factory(detail: str | None = None, *, errors: list[FieldError] | None = None, **extra: Any) -> AppError:
        return AppError(code, status, title, detail, errors or [], extra)

    factory.__name__ = code.lower()
    return factory


validation_failed = _mk("VALIDATION_FAILED", 422, "Validation failed")
unauthenticated = _mk("UNAUTHENTICATED", 401, "Sign in required")
forbidden = _mk("FORBIDDEN", 403, "You do not have access")
not_found = _mk("NOT_FOUND", 404, "Not found")
conflict = _mk("CONFLICT", 409, "Conflict with current state")
state_conflict = _mk("STATE_CONFLICT", 409, "This action is not allowed in the current status")
precondition_failed = _mk("PRECONDITION_FAILED", 412, "This record changed, review and retry")
idempotency_conflict = _mk("IDEMPOTENCY_CONFLICT", 409, "Idempotency key reused with a different request")
rate_limited = _mk("RATE_LIMITED", 429, "Too many requests")
upstream_unavailable = _mk("UPSTREAM_UNAVAILABLE", 503, "A required external system is unavailable")
# AssessPro codes (7.2)
session_not_started = _mk("SESSION_NOT_STARTED", 409, "The session has not been started by an invigilator")
session_closed = _mk("SESSION_CLOSED", 409, "The session or attempt has ended")
client_not_permitted = _mk("CLIENT_NOT_PERMITTED", 403, "This exam must be opened in the secure exam browser")
attempt_locked = _mk("ATTEMPT_LOCKED", 409, "The attempt was submitted or locked by the invigilator")
paper_not_released = _mk("PAPER_NOT_RELEASED", 409, "The paper has not completed approval")
blind_violation = _mk("BLIND_VIOLATION", 403, "This would reveal identity or another marker's mark")
mark_out_of_range = _mk("MARK_OUT_OF_RANGE", 422, "The mark is outside the allowed range")
result_released = _mk("RESULT_RELEASED", 409, "Results are released; use the correction process")


def field_error(field_name: str, code: str, message: str) -> AppError:
    return validation_failed(message, errors=[FieldError(field_name, code, message)])
