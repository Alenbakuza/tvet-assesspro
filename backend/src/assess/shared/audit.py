"""Audit client (section 10.6).

In the Smart TVET platform this calls the core audit service. Standalone, the local
adapter writes to ``core.audit_entry`` inside the caller's transaction, so the audit
entry commits with the state change. Entries are hash-chained: each stores the hash of
the previous entry plus an HMAC of its own content, so deletion or alteration is
detectable (see :func:`verify_chain`).
"""
from __future__ import annotations

import json
import uuid
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from assess.settings import get_settings
from assess.shared.auth import Principal
from assess.shared.clock import utcnow
from assess.shared.crypto import hmac_hex

SENSITIVE_KEYS = {"token", "notes", "answer", "answer_text", "mobile", "email", "diagnosis", "password", "statement"}


def _mask(detail: Any) -> Any:
    if isinstance(detail, dict):
        return {k: ("***" if k in SENSITIVE_KEYS else _mask(v)) for k, v in detail.items()}
    if isinstance(detail, list):
        return [_mask(x) for x in detail]
    return detail


def _default(o: Any) -> str:
    return str(o)


async def record(
    session: AsyncSession,
    principal: Principal,
    action: str,
    resource_kind: str,
    resource_id: Any,
    *,
    detail: dict[str, Any] | None = None,
    reason: str | None = None,
    outcome: str = "success",
) -> None:
    # Serialise chain appends (lock held until the transaction ends).
    await session.execute(text("SELECT pg_advisory_xact_lock(hashtext('core.audit_entry'))"))
    prev = (await session.execute(text("SELECT hash FROM core.audit_entry ORDER BY seq DESC LIMIT 1"))).scalar()
    entry_id = uuid.uuid4()
    at = utcnow()
    masked = _mask(detail) if detail else None
    canonical = json.dumps(
        {"id": str(entry_id), "at": at.isoformat(), "actor": str(principal.id), "action": action,
         "kind": resource_kind, "rid": str(resource_id), "outcome": outcome, "detail": masked,
         "reason": reason, "prev": prev},
        sort_keys=True, default=_default,
    )
    digest = hmac_hex(get_settings().audit_hmac_key, canonical)
    await session.execute(
        text(
            "INSERT INTO core.audit_entry (id, at, actor_id, actor_role, action, resource_kind, resource_id, "
            "outcome, detail, reason, request_id, prev_hash, hash) VALUES (:id, :at, :actor, :role, :action, "
            ":kind, :rid, :outcome, CAST(:detail AS jsonb), :reason, :req, :prev, :hash)"
        ),
        {
            "id": entry_id, "at": at, "actor": principal.id if principal.kind != "system" else None,
            "role": principal.primary_role, "action": action, "kind": resource_kind, "rid": str(resource_id),
            "outcome": outcome, "detail": json.dumps(masked, default=_default) if masked else None,
            "reason": reason, "req": principal.request_id, "prev": prev, "hash": digest,
        },
    )


async def verify_chain(session: AsyncSession) -> tuple[bool, int]:
    """Recompute the chain. Returns (ok, entries checked)."""
    rows = (await session.execute(text(
        "SELECT id, at, actor_id, action, resource_kind, resource_id, outcome, detail, reason, prev_hash, hash "
        "FROM core.audit_entry ORDER BY seq"))).mappings().all()
    prev: str | None = None
    key = get_settings().audit_hmac_key
    for r in rows:
        if r["prev_hash"] != prev:
            return False, len(rows)
        canonical = json.dumps(
            {"id": str(r["id"]), "at": r["at"].isoformat(), "actor": str(r["actor_id"] or "00000000-0000-0000-0000-000000000000"),
             "action": r["action"], "kind": r["resource_kind"], "rid": r["resource_id"], "outcome": r["outcome"],
             "detail": r["detail"], "reason": r["reason"], "prev": r["prev_hash"]},
            sort_keys=True, default=_default,
        )
        if hmac_hex(key, canonical) != r["hash"]:
            return False, len(rows)
        prev = r["hash"]
    return True, len(rows)
