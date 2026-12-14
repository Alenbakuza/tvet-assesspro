"""Student information system adapter (section 7.4), reached through the integration hub.

In: entry lists (enrolments by subject and period). Out: approved results and corrections, with an
acknowledgement per row. The local stub reads core.enrolment (the student record service's read model)
and acknowledges every exported row except students whose number starts with "X" (to exercise the
exception list). With SIS_API_URL set, the HTTP adapter calls the integration hub instead.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any, Protocol

import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from tenacity import retry, stop_after_attempt, wait_exponential

from assess.settings import get_settings
from assess.shared import errors


@dataclass
class Entry:
    student_id: uuid.UUID
    student_no: str
    status: str  # enrolled | withdrawn


@dataclass
class ExportAck:
    acknowledged: list[str]
    exceptions: list[dict[str, str]]


class SisAdapter(Protocol):
    async def entries(self, session: AsyncSession, subject_id: uuid.UUID, period_id: uuid.UUID) -> list[Entry]: ...
    async def export_results(self, session: AsyncSession, rows: list[dict[str, Any]]) -> ExportAck: ...


class StubSis:
    async def entries(self, session: AsyncSession, subject_id: uuid.UUID, period_id: uuid.UUID) -> list[Entry]:
        rows = (await session.execute(text(
            "SELECT e.student_id, s.student_no, e.status FROM core.enrolment e JOIN core.student s ON s.id = e.student_id "
            "WHERE e.subject_id = :s AND e.period_id = :p ORDER BY s.student_no"),
            {"s": subject_id, "p": period_id})).all()
        return [Entry(r[0], r[1], "withdrawn" if r[2] == "withdrawn" else "enrolled") for r in rows]

    async def export_results(self, session: AsyncSession, rows: list[dict[str, Any]]) -> ExportAck:
        ack, exc = [], []
        for r in rows:
            if str(r.get("student_no", "")).startswith("X"):
                exc.append({"result_id": str(r["result_id"]), "error": "Student not found in the SIS"})
            else:
                ack.append(str(r["result_id"]))
        return ExportAck(ack, exc)


class HttpSis:
    def __init__(self, base_url: str) -> None:
        self.client = httpx.AsyncClient(base_url=base_url, timeout=httpx.Timeout(10.0, connect=3.0))

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=0.5, max=5), reraise=True)
    async def entries(self, session: AsyncSession, subject_id: uuid.UUID, period_id: uuid.UUID) -> list[Entry]:
        try:
            r = await self.client.get("/sis/v1/entries", params={"subject_id": str(subject_id), "period_id": str(period_id)})
            r.raise_for_status()
        except httpx.HTTPError as e:
            raise errors.upstream_unavailable("The student information system is unavailable. Use the file import.") from e
        return [Entry(uuid.UUID(x["student_id"]), x["student_no"], x["status"]) for x in r.json()["items"]]

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=0.5, max=5), reraise=True)
    async def export_results(self, session: AsyncSession, rows: list[dict[str, Any]]) -> ExportAck:
        r = await self.client.post("/sis/v1/results", json={"rows": rows})
        r.raise_for_status()
        body = r.json()
        return ExportAck(body.get("acknowledged", []), body.get("exceptions", []))


def get_sis() -> SisAdapter:
    url = get_settings().sis_api_url
    return HttpSis(url) if url else StubSis()
