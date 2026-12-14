"""Analytics API (section 7.3, screens N-01, N-02)."""
from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter

from assess.api.deps import Auth
from assess.modules.analytics import service
from assess.shared import access
from assess.shared.authz import authorize
from assess.shared.db import unit_of_work

router = APIRouter(tags=["analytics"])


@router.get("/analytics/assessments/{assessment_id}")
async def assessment(assessment_id: uuid.UUID, principal: Auth) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        attrs = await access.assessment(s, assessment_id)
        await authorize(principal, "analytics", "read_assessment", assessment_id, attrs)
        return await service.assessment_stats(s, assessment_id)


@router.get("/analytics/overview")
async def overview(principal: Auth, period_id: uuid.UUID | None = None) -> dict[str, Any]:
    async with unit_of_work(principal) as s:
        await authorize(principal, "analytics", "read_overview", "*")
        return await service.overview(s, period_id)
