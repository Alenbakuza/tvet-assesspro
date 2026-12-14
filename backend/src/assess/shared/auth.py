"""Authentication (section 10.2).

Three token families:

* Staff and student access tokens. In production these are Keycloak tokens validated against the realm
  JWKS (signature, issuer, audience, expiry, azp). Locally (AUTH_MODE=dev) the API signs HS256 tokens
  for seeded users; the settings guard refuses dev mode outside local/dev/test.
* Exam session tokens. A candidate exchanges a one-time exam token (issued by the invigilator after an
  identity check) for a short-lived exam session token bound to one attempt and one client instance
  (FR-AP-EX-05). These are always signed by the exam API with its own key.
* The system principal used by workers.

Attributes (subjects, department, campus, access expiry) are always loaded from data, so a stale token
cannot widen scope.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import timedelta
from functools import lru_cache
from typing import Any

import jwt
from fastapi import Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from assess.settings import get_settings
from assess.shared import errors
from assess.shared.clock import utcnow

STAFF_ROLES = {
    "lecturer", "moderator", "external_moderator", "hod", "exam_officer", "invigilator", "marker",
    "accessibility_officer", "integrity_officer", "administrator", "analyst", "information_officer",
}
ALLOWED_AZP = {"assess-author-console", "assess-invigilator-console", "assess-marking-workbench",
               "assess-admin", "assess-student", "assess-dev"}
ROLE_ORDER = ["administrator", "exam_officer", "hod", "integrity_officer", "accessibility_officer", "moderator",
              "external_moderator", "lecturer", "marker", "invigilator", "analyst", "information_officer", "student",
              "exam_client", "system"]


@dataclass
class Principal:
    id: uuid.UUID
    kind: str  # staff | student | exam | system
    roles: set[str]
    display_name: str = ""
    student_id: uuid.UUID | None = None
    subject_ids: list[uuid.UUID] = field(default_factory=list)
    campus_ids: list[uuid.UUID] = field(default_factory=list)
    department: str | None = None
    locale: str = "en-ZA"
    # exam client only
    attempt_id: uuid.UUID | None = None
    session_id: uuid.UUID | None = None
    client_id: uuid.UUID | None = None
    request_id: str | None = None
    ip: str | None = None

    def has(self, *roles: str) -> bool:
        return bool(self.roles.intersection(roles))

    @property
    def is_staff(self) -> bool:
        return self.kind == "staff"

    @property
    def primary_role(self) -> str:
        return next((r for r in ROLE_ORDER if r in self.roles), "unknown")

    def cerbos_attrs(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "student_id": str(self.student_id) if self.student_id else None,
            "subject_ids": [str(s) for s in self.subject_ids],
            "campus_ids": [str(c) for c in self.campus_ids],
            "department": self.department,
        }


SYSTEM = Principal(id=uuid.UUID(int=0), kind="system", roles={"system"}, display_name="AssessPro system")


def issue_dev_token(person_id: uuid.UUID, kind: str, roles: list[str], minutes: int | None = None) -> str:
    s = get_settings()
    now = utcnow()
    claims = {
        "sub": str(person_id), "kind": kind, "roles": roles, "iss": "assess-dev", "aud": s.oidc_audience,
        "azp": "assess-dev", "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=minutes or s.access_token_minutes * 12)).timestamp()),
    }
    return jwt.encode(claims, s.dev_jwt_secret, algorithm="HS256")


def issue_exam_token(attempt_id: uuid.UUID, session_id: uuid.UUID, client_id: uuid.UUID, hours: int = 6) -> str:
    s = get_settings()
    now = utcnow()
    claims = {"sub": str(attempt_id), "sid": str(session_id), "cid": str(client_id), "kind": "exam",
              "iss": "assess-exam", "aud": "assess-exam-client", "iat": int(now.timestamp()),
              "exp": int((now + timedelta(hours=hours)).timestamp())}
    return jwt.encode(claims, s.exam_token_secret, algorithm="HS256")


# Expiry is checked against the application clock (shared.clock), not the wall clock, so that a frozen
# clock in tests and the demo seed sees the same time everywhere. Real OIDC tokens use the wall clock.
_CLOCK_EXP: Any = {"verify_exp": False, "require": ["exp"]}


def _check_exp(claims: dict[str, Any]) -> None:
    if float(claims["exp"]) < utcnow().timestamp():
        raise jwt.ExpiredSignatureError("Signature has expired")


def decode_exam_token(token: str) -> dict[str, Any]:
    try:
        claims: dict[str, Any] = jwt.decode(token, get_settings().exam_token_secret, algorithms=["HS256"],
                                            audience="assess-exam-client", issuer="assess-exam", options=_CLOCK_EXP)
        _check_exp(claims)
    except jwt.ExpiredSignatureError as e:
        raise errors.unauthenticated("Your exam sign-in has expired. Ask the invigilator for a new token.") from e
    except jwt.PyJWTError as e:
        raise errors.unauthenticated("Invalid exam session") from e
    return claims


@lru_cache
def _jwks_client(url: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(url, cache_keys=True, lifespan=300)


def decode_token(token: str) -> dict[str, Any]:
    s = get_settings()
    try:
        if s.auth_mode == "dev":
            claims: dict[str, Any] = jwt.decode(token, s.dev_jwt_secret, algorithms=["HS256"],
                                                audience=s.oidc_audience, issuer="assess-dev", options=_CLOCK_EXP)
            _check_exp(claims)
        else:
            jwks_url = s.oidc_jwks_url or f"{s.oidc_issuer}/protocol/openid-connect/certs"
            key = _jwks_client(jwks_url).get_signing_key_from_jwt(token)
            claims = jwt.decode(token, key.key, algorithms=["RS256", "ES256"], audience=s.oidc_audience,
                                issuer=s.oidc_issuer)
            if claims.get("azp") not in ALLOWED_AZP:
                raise errors.unauthenticated("Token was issued to an unknown client")
            claims.setdefault("roles", claims.get("realm_access", {}).get("roles", []))
            claims.setdefault("kind", claims.get("person_kind", "staff"))
            claims["sub"] = claims.get("person_id", claims["sub"])
    except jwt.ExpiredSignatureError as e:
        raise errors.unauthenticated("Your session has expired. Sign in again.") from e
    except jwt.PyJWTError as e:
        raise errors.unauthenticated("Invalid access token") from e
    return claims


async def resolve_principal(session: AsyncSession, claims: dict[str, Any]) -> Principal:
    try:
        pid = uuid.UUID(str(claims["sub"]))
    except (KeyError, ValueError) as e:
        raise errors.unauthenticated("Invalid subject") from e
    kind = str(claims.get("kind", ""))
    token_roles = {str(r) for r in claims.get("roles", [])}
    if kind == "student":
        row = (await session.execute(text(
            "SELECT id, first_name, campus_id, status, preferred_locale FROM core.student WHERE id = :id"),
            {"id": pid})).mappings().first()
        if row is None or row["status"] == "withdrawn":
            raise errors.unauthenticated("Student account is not active")
        return Principal(id=pid, kind="student", roles={"student"}, display_name=row["first_name"],
                         student_id=pid, campus_ids=[row["campus_id"]], locale=row["preferred_locale"])
    if kind == "staff":
        row = (await session.execute(text(
            "SELECT id, full_name, roles, campus_ids, subject_ids, department, active, access_expires_at, "
            "preferred_locale FROM core.staff WHERE id = :id"), {"id": pid})).mappings().first()
        if row is None or not row["active"]:
            raise errors.unauthenticated("Staff account is not active")
        if row["access_expires_at"] is not None and row["access_expires_at"] <= utcnow():
            # FR-AP-MD-02: external moderator access expires on the set date.
            raise errors.unauthenticated("Your access to AssessPro has expired")
        roles = set(row["roles"]) & STAFF_ROLES
        if token_roles & STAFF_ROLES:
            roles &= token_roles  # a token can narrow but never widen the roles on record
        return Principal(id=pid, kind="staff", roles=roles, display_name=row["full_name"],
                         campus_ids=list(row["campus_ids"]), subject_ids=list(row["subject_ids"]),
                         department=row["department"], locale=row["preferred_locale"])
    raise errors.unauthenticated("Unknown principal kind")


def bearer_token(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip()
    # EventSource cannot send headers: server-sent event streams accept the token as a query parameter.
    if request.url.path.endswith("/stream"):
        return request.query_params.get("access_token")
    return None
