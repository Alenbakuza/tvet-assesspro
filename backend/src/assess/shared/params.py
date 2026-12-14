"""Business parameters with effective dates (section 8.6).

Values live in core.setting (key, JSON value, effective date). The latest row whose effective date has
passed wins. Defaults below are the specification's values and apply until a row is saved.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

DEFAULTS: dict[str, Any] = {
    "exam.autosave_seconds": 15,
    "exam.offline_max_minutes": 30,
    "exam.grace_seconds": 60,
    "exam.extension_limit_minutes": 30,
    "exam.disconnect_alert_seconds": 120,
    "token.ttl_minutes": 15,
    "marking.second_pct": 10,
    "marking.discrepancy_pct": 10,
    "marking.discrepancy_script_marks": 5,
    "moderation.sample_pct": 10,
    "moderation.sample_min": 10,
    "moderation.borderline_band_pct": 5,
    "paper.exclusion_years": 2,
    "paper.blueprint_tolerance_pct": 2,
    "appeal.window_days": 10,
    "appeal.fee_cents": 0,
    "similarity.threshold_pct": 25,
    "similarity.min_common_words": 40,  # shared runs shorter than this are not evidence of copying
    "ai.suggestions_default": False,
    "item.duplicate_threshold": 0.85,
    "item.min_discrimination": 0.1,
    "reports.min_group_size": 5,
    "retention.scripts_years": 5,
    "retention.attempt_events_months": 24,
    "moderation.paper_checklist": [
        {"code": "alignment", "label": "Questions align with the learning outcomes and the blueprint", "mandatory": True},
        {"code": "level", "label": "Cognitive levels match the subject level", "mandatory": True},
        {"code": "clarity", "label": "Questions are clear and unambiguous", "mandatory": True},
        {"code": "fairness", "label": "Questions are free of bias and accessible", "mandatory": True},
        {"code": "memo", "label": "The memorandum is accurate and complete", "mandatory": True},
        {"code": "marks", "label": "Mark allocation is appropriate", "mandatory": False},
    ],
    "moderation.marks_checklist": [
        {"code": "memo_applied", "label": "The memorandum was applied consistently", "mandatory": True},
        {"code": "totals", "label": "Totals and transfers are correct", "mandatory": True},
        {"code": "feedback", "label": "Marker comments support the marks", "mandatory": False},
    ],
}


async def get(session: AsyncSession, key: str) -> Any:
    row = (await session.execute(
        text("SELECT value FROM core.setting WHERE key = :k AND effective_from <= now() "
             "ORDER BY effective_from DESC LIMIT 1"), {"k": key})).scalar()
    if row is None:
        return DEFAULTS.get(key)
    return row


async def get_many(session: AsyncSession, keys: list[str]) -> dict[str, Any]:
    rows = (await session.execute(
        text("SELECT DISTINCT ON (key) key, value FROM core.setting WHERE key = ANY(:k) AND effective_from <= now() "
             "ORDER BY key, effective_from DESC"), {"k": keys})).all()
    found = {r[0]: r[1] for r in rows}
    return {k: found.get(k, DEFAULTS.get(k)) for k in keys}


async def all_current(session: AsyncSession) -> dict[str, Any]:
    return await get_many(session, list(DEFAULTS))
