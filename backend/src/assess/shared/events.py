"""Event envelope and transactional outbox (ADR-06, section 4.7).

Events are written to ``assess.outbox_event`` in the same transaction as the state change.
The relay (workers/jobs.py: outbox_relay) publishes them; consumers are idempotent via
``assess.inbox_event``. Payloads carry identifiers and minimum fields only - never national
identity numbers, bank details or free-text personal content.
"""
from __future__ import annotations

import json
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from assess.shared.auth import Principal
from assess.shared.ids import uuid7

SCHEMA_BASE = "https://schemas.smarttvet.example/assess"

# Events published by AssessPro (section 4.7) and their schema versions.
PUBLISHED = {
    "assess.paper.released": 1,
    "assess.session.started": 1,
    "assess.attempt.submitted": 1,
    "assess.marks.moderated": 1,
    "assess.result.approved": 1,
    "assess.result.corrected": 1,
    "assess.appeal.decided": 1,
    "assess.integrity.flagged": 1,
}
FORBIDDEN_KEYS = {"id_number", "bank_account", "account_number", "answer", "answer_text", "reason", "notes", "mobile", "email", "name"}


def _json_default(o: Any) -> Any:
    if isinstance(o, uuid.UUID):
        return str(o)
    if isinstance(o, datetime):
        return o.isoformat().replace("+00:00", "Z")
    if isinstance(o, date):
        return o.isoformat()
    if isinstance(o, Decimal):
        return float(o)
    raise TypeError(type(o))


async def publish(
    session: AsyncSession, principal: Principal, event_type: str, subject: Any, data: dict[str, Any]
) -> uuid.UUID:
    if event_type not in PUBLISHED:
        raise ValueError(f"Unregistered event type {event_type}")
    leaked = FORBIDDEN_KEYS & set(data)
    if leaked:
        raise ValueError(f"Event payload must not contain personal fields: {sorted(leaked)}")
    event_id = uuid7()
    short = event_type.removeprefix("assess.")
    await session.execute(
        text(
            "INSERT INTO assess.outbox_event (id, type, subject, dataschema, data, correlation_id) "
            "VALUES (:id, :type, :subject, :schema, CAST(:data AS jsonb), :corr)"
        ),
        {
            "id": event_id, "type": event_type, "subject": str(subject),
            "schema": f"{SCHEMA_BASE}/{short}/{PUBLISHED[event_type]}",
            "data": json.dumps(data, default=_json_default), "corr": principal.request_id,
        },
    )
    return event_id


def envelope(row: dict[str, Any]) -> dict[str, Any]:
    """CloudEvents 1.0 JSON for an outbox row."""
    return {
        "specversion": "1.0",
        "id": str(row["id"]),
        "source": row["source"],
        "type": row["type"],
        "time": row["time"].isoformat().replace("+00:00", "Z"),
        "subject": row["subject"],
        "dataschema": row["dataschema"],
        "datacontenttype": "application/json",
        "data": row["data"],
        "correlationid": row.get("correlation_id"),
        "traceparent": row.get("traceparent"),
    }


async def mark_consumed(session: AsyncSession, consumer: str, event_id: uuid.UUID, event_type: str) -> bool:
    """Insert into the inbox first; returns False if the event was already handled."""
    res = await session.execute(
        text("INSERT INTO assess.inbox_event (consumer, event_id, event_type) VALUES (:c, :e, :t) "
             "ON CONFLICT DO NOTHING"),
        {"c": consumer, "e": event_id, "t": event_type},
    )
    return (res.rowcount or 0) == 1  # type: ignore[attr-defined]
