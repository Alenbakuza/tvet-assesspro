"""Queries and appeals (FR-AP-AA-01..05, BR-AP-10): window check, triage, blind re-mark by a new marker,
decision that may raise or lower the mark, and a correction for any change."""
from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from assess.integrations import notify
from assess.modules.appeals.domain import APPEAL, in_window, outcome
from assess.modules.marking import service as marking
from assess.modules.results import service as results
from assess.shared import audit, errors, events, params
from assess.shared import models as m
from assess.shared.auth import SYSTEM, Principal
from assess.shared.authz import authorize
from assess.shared.clock import utcnow
from assess.shared.ids import reference, uuid7


def _event(session: AsyncSession, ap: m.Appeal, event: str, actor: Principal | None, detail: dict[str, Any] | None = None) -> None:
    session.add(m.AppealEvent(id=uuid7(), appeal_id=ap.id, event=event, actor_id=actor.id if actor and actor.kind == "staff" else None,
                              detail=detail, at=utcnow()))


async def submit(session: AsyncSession, actor: Principal, body: dict[str, Any]) -> dict[str, Any]:
    r = await session.get(m.Result, body["result_id"])
    if r is None or r.student_id != actor.student_id:
        raise errors.not_found("We could not find that result.")
    await authorize(actor, "appeal", "submit", "new", {"student_id": str(r.student_id)})
    if r.status not in ("released", "corrected") or r.released_at is None:
        raise errors.state_conflict("You can appeal only a released result.")
    days = int(await params.get(session, "appeal.window_days"))
    if not in_window(utcnow(), r.released_at, days):
        raise errors.state_conflict(f"The appeal window of {days} working days after release has closed.")
    open_one = (await session.execute(text(
        "SELECT reference FROM assess.appeal WHERE result_id = :r AND status NOT IN ('rejected', 'closed')"), {"r": r.id})).scalar()
    if open_one:
        raise errors.conflict(f"You already have an open appeal for this result ({open_one}).")
    fee = int(await params.get(session, "appeal.fee_cents"))
    ap = m.Appeal(id=uuid7(), result_id=r.id, student_id=r.student_id, reason=body["reason"].strip(), status="submitted",
                  submitted_at=utcnow(), kind=body.get("kind", "appeal"), reference=reference("APL"),
                  evidence_file_ids=body.get("evidence_file_ids") or [], previous_marks=r.raw_marks,
                  fee_ref=f"FEE-PENDING-{fee}" if fee and body.get("kind", "appeal") == "appeal" else None, created_by=actor.id)
    session.add(ap)
    await session.flush()
    _event(session, ap, "submitted", actor, {"kind": ap.kind})
    await notify.send(session, person_id=r.student_id, person_kind="student", template_id="assess.appeal_received",
                      params={"reference": ap.reference}, dedupe_key=f"apr:{ap.id}", link=f"/appeals/{ap.id}")
    await audit.record(session, actor, "appeal.submitted", "appeal", ap.id, detail={"kind": ap.kind})
    return {"id": str(ap.id), "reference": ap.reference, "status": ap.status, "fee_ref": ap.fee_ref}


async def _load(session: AsyncSession, actor: Principal, appeal_id: uuid.UUID, action: str) -> m.Appeal:
    ap = await session.get(m.Appeal, appeal_id, with_for_update=True)
    if ap is None:
        raise errors.not_found("We could not find that appeal.")
    await authorize(actor, "appeal", action, ap.id, {"student_id": str(ap.student_id)})
    return ap


async def triage(session: AsyncSession, actor: Principal, appeal_id: uuid.UUID, accept: bool, reason: str | None) -> dict[str, Any]:
    ap = await _load(session, actor, appeal_id, "triage")
    if not accept and not (reason or "").strip():
        raise errors.field_error("reason", "REQUIRED", "Tell the student why the appeal cannot be accepted.")
    ap.status = APPEAL.next(ap.status, "accept" if accept else "reject")
    _event(session, ap, ap.status, actor, {"reason": bool(reason)})
    if not accept:
        ap.decision_note, ap.decided_at, ap.decided_by = reason, utcnow(), actor.id
        await notify.send(session, person_id=ap.student_id, person_kind="student", template_id="assess.appeal_rejected",
                          params={"reference": ap.reference, "reason": reason}, dedupe_key=f"apx:{ap.id}", link=f"/appeals/{ap.id}")
    await audit.record(session, actor, f"appeal.{ap.status}", "appeal", ap.id, reason=reason)
    return {"status": ap.status}


async def assign_remark(session: AsyncSession, actor: Principal, appeal_id: uuid.UUID, marker_id: uuid.UUID) -> dict[str, Any]:
    """FR-AP-AA-03: the re-marker is not a previous marker of the script and marks blind."""
    ap = await _load(session, actor, appeal_id, "assign_remark")
    r = await session.get(m.Result, ap.result_id)
    assert r is not None
    if r.attempt_id is None:
        raise errors.state_conflict("There is no script to re-mark for this result.")
    prev = set((await session.execute(text(
        "SELECT marker_id FROM assess.marking_assignment WHERE attempt_id = :a UNION SELECT marker_id FROM assess.mark "
        "WHERE attempt_id = :a AND marker_id IS NOT NULL"), {"a": r.attempt_id})).scalars())
    if marker_id in prev:
        raise errors.field_error("marker_id", "PREVIOUS_MARKER", "Choose someone who has not marked this script before.")
    batch_id = (await session.execute(text(
        "SELECT batch_id FROM assess.marking_assignment WHERE attempt_id = :a AND role = 'first' LIMIT 1"), {"a": r.attempt_id})).scalar()
    if batch_id is None:
        raise errors.state_conflict("The script was not marked in a batch.")
    ap.status = APPEAL.next(ap.status, "assign_remark")
    ma = m.MarkingAssignment(id=uuid7(), batch_id=batch_id, marker_id=marker_id, role="remark", attempt_id=r.attempt_id,
                             status="assigned", appeal_id=ap.id, created_by=actor.id)
    session.add(ma)
    _event(session, ap, "remark_assigned", actor)
    await notify.send(session, person_id=marker_id, person_kind="staff", template_id="assess.marking_assigned",
                      params={"count": 1, "assessment": f"appeal {ap.reference}"}, dedupe_key=f"rm:{ap.id}", link="/marking")
    await audit.record(session, actor, "appeal.remark_assigned", "appeal", ap.id)
    return {"status": ap.status, "assignment_id": str(ma.id)}


async def remark_received(session: AsyncSession, ma: m.MarkingAssignment) -> None:
    ap = await session.get(m.Appeal, ma.appeal_id, with_for_update=True)
    if ap is None or ap.status != "remarking":
        return
    score = (await marking.script_scores(session, [ma.attempt_id]))[ma.attempt_id]["total"]
    ap.remark_marks = score
    ap.status = APPEAL.next(ap.status, "remark_received")
    _event(session, ap, "remark_received", SYSTEM, {"marks": str(score)})


async def review(session: AsyncSession, actor: Principal, appeal_id: uuid.UUID) -> dict[str, Any]:
    """A query settled by review (for example a transcription check) without a re-mark."""
    ap = await _load(session, actor, appeal_id, "decide")
    ap.status = APPEAL.next(ap.status, "review")
    _event(session, ap, "reviewed", actor)
    return {"status": ap.status}


async def decide(session: AsyncSession, actor: Principal, appeal_id: uuid.UUID, final_marks: Decimal, note: str) -> dict[str, Any]:
    """BR-AP-10: the mark may go up or down. A change creates a result correction for the exam officer."""
    ap = await _load(session, actor, appeal_id, "decide")
    r = await session.get(m.Result, ap.result_id)
    assert r is not None
    a = await session.get(m.Assessment, r.assessment_id)
    assert a is not None
    if final_marks < 0 or final_marks > Decimal(a.total_marks):
        raise errors.mark_out_of_range(f"Enter marks between 0 and {Decimal(a.total_marks).normalize():f}.")
    ap.status = APPEAL.next(ap.status, "decide")
    previous = Decimal(ap.previous_marks if ap.previous_marks is not None else (r.raw_marks or 0))
    ap.final_marks, ap.outcome, ap.decision_note = final_marks, outcome(previous, final_marks), note
    ap.decided_by, ap.decided_at = actor.id, utcnow()
    correction_id = None
    if ap.outcome != "unchanged":
        correction_id = await results.request_correction(session, actor, r.id, {"raw_marks": str(final_marks), "reason_code": "appeal",
                                                                                 "note": f"Appeal {ap.reference}: {note}"}, appeal_id=ap.id)
    _event(session, ap, "decided", actor, {"outcome": ap.outcome})
    await events.publish(session, actor, "assess.appeal.decided", ap.id,
                         {"appeal_id": ap.id, "result_id": r.id, "outcome": ap.outcome, "kind": ap.kind})
    await notify.send(session, person_id=ap.student_id, person_kind="student", template_id="assess.appeal_decided",
                      params={"reference": ap.reference, "outcome": ap.outcome}, dedupe_key=f"apd:{ap.id}", link=f"/appeals/{ap.id}")
    await audit.record(session, actor, "appeal.decided", "appeal", ap.id, detail={"outcome": ap.outcome}, reason=note)
    return {"status": ap.status, "outcome": ap.outcome, "correction_id": str(correction_id) if correction_id else None}


async def close(session: AsyncSession, actor: Principal, appeal_id: uuid.UUID) -> dict[str, Any]:
    ap = await _load(session, actor, appeal_id, "triage")
    ap.status = APPEAL.next(ap.status, "close")
    _event(session, ap, "closed", actor)
    return {"status": ap.status}
