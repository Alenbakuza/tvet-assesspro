"""Notification service client (section 8.3).

Applications never talk to a messaging provider. Locally the stub writes every message to
core.notification, which feeds the in-app bell and the development inbox (GET /dev/inbox). With
NOTIFY_API_URL set, messages go to POST /core/notify/v1/messages instead.
"""
from __future__ import annotations

import json
import uuid
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

TEMPLATES: dict[str, str] = {
    "assess.timetable": "Your exam timetable is ready: {subject} on {date} at {time}, {venue}.",
    "assess.session_reminder": "Reminder: {subject} exam tomorrow at {time}, {venue}. Bring your student card.",
    "assess.results_released": "Your result for {assessment} is available in AssessPro.",
    "assess.appeal_received": "We received your appeal {reference}. We will tell you the outcome.",
    "assess.appeal_decided": "Your appeal {reference} has been decided: {outcome}.",
    "assess.appeal_rejected": "Your appeal {reference} could not be accepted: {reason}.",
    "assess.accommodation_decided": "Your accommodation request was {decision}.",
    "assess.moderation_assigned": "A paper is waiting for your moderation: {paper}.",
    "assess.marking_assigned": "You have {count} scripts to mark for {assessment}.",
    "assess.paper_changes_required": "Changes were requested on {paper}.",
    "assess.item_review": "An item is waiting for your review: {topic}.",
    "assess.break_glass": "Break-glass access to {paper} was used by {actor}.",
    "assess.integrity_flag": "A new integrity flag needs review for {assessment}.",
    "assess.correction_pending": "A result correction is waiting for your approval.",
}


def render(template_id: str, params: dict[str, Any]) -> str:
    body = TEMPLATES.get(template_id, template_id)
    try:
        return body.format(**params)
    except (KeyError, IndexError):
        return body


async def send(
    session: AsyncSession, *, person_id: uuid.UUID, person_kind: str, template_id: str,
    params: dict[str, Any] | None = None, priority: str = "normal", dedupe_key: str | None = None,
    link: str | None = None, locale: str = "en-ZA",
) -> None:
    if template_id not in TEMPLATES:
        raise ValueError(f"Unknown template {template_id}")
    await session.execute(text(
        "INSERT INTO core.notification (person_id, person_kind, template_id, priority, locale, params, dedupe_key, link) "
        "VALUES (:p, :k, :t, :pr, :l, CAST(:params AS jsonb), :d, :link) ON CONFLICT (dedupe_key) DO NOTHING"),
        {"p": person_id, "k": person_kind, "t": template_id, "pr": priority, "l": locale,
         "params": json.dumps(params or {}, default=str), "d": dedupe_key, "link": link})
