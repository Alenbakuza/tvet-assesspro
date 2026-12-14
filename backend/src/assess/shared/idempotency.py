"""Idempotent POST endpoints (sections 7.1 and 8.2).

The key row is inserted first inside the command's transaction; a concurrent duplicate
blocks on the unique key until the first commits, then replays the stored response.
A different payload with the same key returns IDEMPOTENCY_CONFLICT.
"""
from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Any

from fastapi.encoders import jsonable_encoder
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from assess.shared import errors
from assess.shared.auth import Principal
from assess.shared.clock import utcnow
from assess.shared.crypto import sha256_hex

TTL = timedelta(hours=24)


async def run(
    session: AsyncSession,
    principal: Principal,
    endpoint: str,
    key: str | None,
    payload: Any,
    handler: Callable[[], Awaitable[Any]],
) -> Any:
    if not key:
        return await handler()
    if len(key) > 200:
        raise errors.validation_failed("Idempotency-Key is too long")
    request_hash = sha256_hex(json.dumps(jsonable_encoder(payload), sort_keys=True))
    pid = str(principal.id)
    await session.execute(text("DELETE FROM assess.idempotency_key WHERE expires_at < now() AND principal_id = :p"), {"p": pid})
    inserted = await session.execute(
        text("INSERT INTO assess.idempotency_key (principal_id, endpoint, key, request_hash, expires_at) "
             "VALUES (:p, :e, :k, :h, :x) ON CONFLICT DO NOTHING"),
        {"p": pid, "e": endpoint, "k": key, "h": request_hash, "x": utcnow() + TTL},
    )
    if (inserted.rowcount or 0) == 0:  # type: ignore[attr-defined]
        row = (await session.execute(
            text("SELECT request_hash, response_body FROM assess.idempotency_key "
                 "WHERE principal_id = :p AND endpoint = :e AND key = :k"),
            {"p": pid, "e": endpoint, "k": key})).mappings().one()
        if row["request_hash"] != request_hash:
            raise errors.idempotency_conflict("This Idempotency-Key was already used with a different request.")
        if row["response_body"] is None:
            raise errors.conflict("The original request with this key is still being processed.")
        return row["response_body"]
    result = await handler()
    body = jsonable_encoder(result)
    await session.execute(
        text("UPDATE assess.idempotency_key SET response_body = CAST(:b AS jsonb), status_code = 200 "
             "WHERE principal_id = :p AND endpoint = :e AND key = :k"),
        {"b": json.dumps(body), "p": pid, "e": endpoint, "k": key},
    )
    return result
