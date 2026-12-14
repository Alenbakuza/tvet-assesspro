"""Resource attribute loaders for authorisation checks (section 7.1: every endpoint declares a Cerbos
resource kind; attributes come from data, never from the request)."""
from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from assess.shared import errors


async def _one(session: AsyncSession, sql: str, params: dict[str, Any], what: str = "record") -> dict[str, Any]:
    row = (await session.execute(text(sql), params)).mappings().first()
    if row is None:
        raise errors.not_found(f"We could not find that {what}.")
    return dict(row)


async def subject(session: AsyncSession, subject_id: uuid.UUID) -> dict[str, Any]:
    r = await _one(session, "SELECT id AS subject_id, department, code, name, requires_external_moderation "
                            "FROM core.subject WHERE id = :id", {"id": subject_id}, "subject")
    r["subject_id"] = str(r["subject_id"])
    return r


async def item(session: AsyncSession, question_id: uuid.UUID) -> dict[str, Any]:
    r = await _one(session, "SELECT q.id, q.author_id, q.status, b.subject_id, s.department FROM assess.question q "
                            "JOIN assess.question_bank b ON b.id = q.bank_id JOIN core.subject s ON s.id = b.subject_id "
                            "WHERE q.id = :id", {"id": question_id}, "item")
    return {"author_id": str(r["author_id"]), "subject_id": str(r["subject_id"]), "department": r["department"],
            "status": r["status"]}


async def assessment(session: AsyncSession, assessment_id: uuid.UUID) -> dict[str, Any]:
    r = await _one(session, "SELECT a.id, a.subject_id, s.department FROM assess.assessment a "
                            "JOIN core.subject s ON s.id = a.subject_id WHERE a.id = :id", {"id": assessment_id}, "assessment")
    return {"subject_id": str(r["subject_id"]), "department": r["department"]}


async def paper(session: AsyncSession, paper_id: uuid.UUID) -> dict[str, Any]:
    r = await _one(session, "SELECT p.id, p.status, p.current_version_id, a.subject_id, s.department FROM assess.paper p "
                            "JOIN assess.assessment a ON a.id = p.assessment_id JOIN core.subject s ON s.id = a.subject_id "
                            "WHERE p.id = :id", {"id": paper_id}, "paper")
    mods = (await session.execute(text(
        "SELECT DISTINCT moderator_id FROM assess.moderation_review WHERE target_type = 'paper_version' AND target_id IN "
        "(SELECT id FROM assess.paper_version WHERE paper_id = :id)"), {"id": paper_id})).scalars().all()
    return {"subject_id": str(r["subject_id"]), "department": r["department"], "status": r["status"],
            "moderator_ids": [str(m) for m in mods]}


async def session_attrs(session: AsyncSession, session_id: uuid.UUID) -> dict[str, Any]:
    await _one(session, "SELECT id FROM assess.exam_session WHERE id = :id", {"id": session_id}, "session")
    inv = (await session.execute(text("SELECT staff_id FROM assess.invigilator_assignment WHERE session_id = :id"),
                                 {"id": session_id})).scalars().all()
    return {"invigilator_ids": [str(i) for i in inv]}


async def batch(session: AsyncSession, batch_id: uuid.UUID) -> dict[str, Any]:
    r = await _one(session, "SELECT b.id, a.subject_id, s.department FROM assess.marking_batch b "
                            "JOIN assess.assessment a ON a.id = b.assessment_id JOIN core.subject s ON s.id = a.subject_id "
                            "WHERE b.id = :id", {"id": batch_id}, "marking batch")
    mods = (await session.execute(text(
        "SELECT moderator_id FROM assess.moderation_review WHERE target_type = 'marking_batch' AND target_id = :id"),
        {"id": batch_id})).scalars().all()
    return {"subject_id": str(r["subject_id"]), "department": r["department"], "moderator_ids": [str(m) for m in mods]}


async def assignment(session: AsyncSession, assignment_id: uuid.UUID) -> dict[str, Any]:
    r = await _one(session, "SELECT marker_id FROM assess.marking_assignment WHERE id = :id", {"id": assignment_id},
                   "marking assignment")
    return {"marker_id": str(r["marker_id"])}
