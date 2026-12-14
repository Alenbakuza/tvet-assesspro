"""Typed start-up configuration (Twelve-Factor, sections 5.1 and 15.1).

Business parameters that the College changes (autosave interval, thresholds, windows) are NOT here:
they live in core.setting with an effective date (section 8.6) and are read through shared/params.py.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="", env_file=".env", extra="ignore")

    environment: Literal["local", "test", "dev", "staging", "production"] = "local"
    service_name: str = "assess-api"
    version: str = "0.1.0"
    college_name: str = "[College Name] TVET College"
    timezone: str = "Africa/Johannesburg"

    # Database. The app logs in with an owner role and switches to the least-privilege `assess_app`
    # role on every connection, which has no UPDATE or DELETE on marks or attempt events.
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/assess"
    migration_database_url_override: str | None = Field(default=None, alias="MIGRATION_DATABASE_URL")
    db_set_role: str | None = "assess_app"
    db_pool_size: int = 10
    db_statement_timeout_ms: int = 10_000

    # Authentication (section 10.2). `dev` signs local tokens for seeded users; `oidc` validates
    # Keycloak access tokens against the realm JWKS.
    auth_mode: Literal["dev", "oidc"] = "dev"
    dev_jwt_secret: str = "dev-only-secret-change-me-0123456789abcdef"  # noqa: S105 - refused outside local/dev/test
    oidc_issuer: str = "http://localhost:8080/realms/tvet"
    oidc_audience: str = "assess-api"
    oidc_jwks_url: str | None = None
    access_token_minutes: int = 10
    exam_token_secret: str = "local-exam-session-token-secret-0123456789"  # noqa: S105 - refused in production

    # Authorisation: when set, decisions go to a Cerbos PDP; otherwise the in-process evaluator reads
    # the same policies/*.yaml files.
    cerbos_url: str | None = None

    # Keys. Field encryption key and HMAC keys are base64 / text; the KMS master key wraps per-session
    # paper data keys (ADR-AP-02). In production these come from Vault/KMS through External Secrets.
    field_encryption_key: str = "bG9jYWwtZGV2LW9ubHkta2V5LTMyLWJ5dGVzLWxvbmc="
    kms_master_key: str = "bG9jYWwtZGV2LWttcy1tYXN0ZXIta2V5LTMyYnl0ZXM="
    kms_key_id: str = "kms:tvet/assess/paper-master"
    token_pepper: str = "local-dev-token-pepper"  # noqa: S105 - refused in production
    audit_hmac_key: str = "local-dev-audit-hmac-key"
    file_link_secret: str = "local-file-link-secret"  # noqa: S105 - refused in production

    # Secure exam browser (FR-AP-EX-04). Locally the exam client simulates the SEB headers.
    seb_enforce: bool = False

    # Storage and integrations. Each adapter uses its in-process stub when the URL is unset.
    file_storage_dir: str = "./var/files"
    max_upload_bytes: int = 25 * 1024 * 1024
    ai_gateway_url: str | None = None
    notify_api_url: str | None = None
    sis_api_url: str | None = None
    similarity_api_url: str | None = None
    rabbitmq_url: str | None = None
    redis_url: str | None = None
    public_base_url: str = "http://localhost:8000"

    # The exam API (section 4.4) is a separate deployment of the same code. Locally the main API also
    # serves the exam routes so one process is enough.
    include_exam_routes: bool = True
    run_scheduler_in_api: bool = True

    cors_origins: list[str] = [f"http://localhost:{p}" for p in range(5173, 5179)] + [
        f"http://127.0.0.1:{p}" for p in range(5173, 5179)
    ]
    expose_dev_endpoints: bool = True

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split(cls, v: object) -> object:
        if isinstance(v, str):
            return [s.strip() for s in v.split(",") if s.strip()]
        return v

    @property
    def migration_database_url(self) -> str:
        return self.migration_database_url_override or self.database_url

    @property
    def is_production(self) -> bool:
        return self.environment in {"staging", "production"}


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if s.is_production:
        # Fail fast: development conveniences must never reach staging or production.
        problems = []
        if s.auth_mode != "oidc":
            problems.append("AUTH_MODE must be oidc")
        if s.expose_dev_endpoints:
            problems.append("EXPOSE_DEV_ENDPOINTS must be false")
        if not s.seb_enforce:
            problems.append("SEB_ENFORCE must be true")
        if not s.cerbos_url:
            problems.append("CERBOS_URL is required")
        local = (s.audit_hmac_key, s.token_pepper, s.file_link_secret, s.exam_token_secret)
        if any(v.startswith("local-") for v in local) or s.field_encryption_key.startswith("bG9jYWwtZGV2") \
                or s.kms_master_key.startswith("bG9jYWwtZGV2"):
            problems.append("keys and secrets must come from the secrets store")
        if problems:
            raise RuntimeError("Refusing to start: " + "; ".join(problems))
    return s
