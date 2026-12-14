"""Results: compute, reconcile, two-person approval, release and SIS export, corrections
(FR-AP-RS-01..07, BR-AP-06, BR-AP-09)."""
from __future__ import annotations

import io
import uuid
from collections import Counter
from decimal import Decimal
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from assess.integrations import notify
from assess.integrations.sis import get_sis
from assess.modules.marking import service as marking
from assess.modules.marking.domain import q2
from assess.modules.papers import domain as pd
from assess.modules.results import domain as d
from assess.shared import access, audit, errors, events
from assess.shared import models as m
from assess.shared.auth import Principal
from assess.shared.authz import authorize
from assess.shared.clock import utcnow
from assess.shared.ids import uuid7

ABSENT = "ABS"


async def grade_scale(session: AsyncSession, a: m.Assessment) -> m.GradeScale | None:
    if a.grade_scale_id:
        return await session.get(m.GradeScale, a.grade_scale_id)
    gid = (await session.execute(text(
        "SELECT id FROM assess.grade_scale WHERE effective_from <= current_date ORDER BY effective_from DESC LIMIT 1"))).scalar()
    return await session.get(m.GradeScale, gid) if gid else None


async def _entries(session: AsyncSession, assessment_id: uuid.UUID) -> list[dict[str, Any]]:
    rows = (await session.execute(text(
        "SELECT DISTINCT ON (sc.student_id) sc.student_id, sc.status AS candidate_status, at.id AS attempt_id, at.status AS attempt_status, "
        "st.student_no, st.first_name || ' ' || st.last_name AS name "
        "FROM assess.session_candidate sc JOIN assess.exam_session es ON es.id = sc.session_id "
        "JOIN core.student st ON st.id = sc.student_id LEFT JOIN assess.attempt at ON at.session_candidate_id = sc.id "
        "WHERE es.assessment_id = :a AND es.status <> 'cancelled' AND NOT es.is_practice AND sc.status <> 'withdrawn' "
        "ORDER BY sc.student_id, (at.status IN ('submitted', 'marked')) DESC, es.starts_at DESC"), {"a": assessment_id})).mappings().all()
    return [dict(r) for r in rows]


async def reconciliation(session: AsyncSession, assessment_id: uuid.UUID) -> dict[str, Any]:
    """Counts and checks that must pass before release (BR-AP-09)."""
    entries = await _entries(session, assessment_id)
    submitted = [e["attempt_id"] for e in entries if e["attempt_status"] in ("submitted", "marked")]
    unmarked = 0
    if submitted:
        unmarked = (await session.execute(text(
            "SELECT count(DISTINCT at.id) FROM assess.attempt at JOIN assess.session_candidate sc ON sc.id = at.session_candidate_id "
            "JOIN assess.exam_session es ON es.id = sc.session_id JOIN assess.paper_item pi ON pi.paper_version_id = es.paper_version_id "
            "WHERE at.id = ANY(:ids) AND NOT EXISTS (SELECT 1 FROM assess.current_mark cm WHERE cm.attempt_id = at.id "
            "AND cm.paper_item_id = pi.id AND cm.role IN ('auto', 'first', 'third', 'remark', 'adjustment'))"),
            {"ids": submitted})).scalar() or 0
    in_batch = set((await session.execute(text(
        "SELECT DISTINCT ma.attempt_id FROM assess.marking_assignment ma JOIN assess.marking_batch b ON b.id = ma.batch_id "
        "WHERE b.assessment_id = :a"), {"a": assessment_id})).scalars())
    not_batched = len([x for x in submitted if x not in in_batch])
    batches_open = (await session.execute(text(
        "SELECT count(*) FROM assess.marking_batch WHERE assessment_id = :a AND status NOT IN ('moderated', 'closed')"),
        {"a": assessment_id})).scalar() or 0
    disc_open = (await session.execute(text(
        "SELECT count(*) FROM assess.discrepancy dd JOIN assess.marking_batch b ON b.id = dd.batch_id WHERE b.assessment_id = :a "
        "AND dd.status = 'open'"), {"a": assessment_id})).scalar() or 0
    holds = await _holds(session, submitted)
    present = sum(1 for e in entries if e["candidate_status"] == "present")
    absent = sum(1 for e in entries if e["candidate_status"] == "absent")
    rec = d.Reconciliation(entries=len(entries), present=present, absent=absent, submitted=len(submitted),
                           marked=len(submitted) - unmarked, unmarked=unmarked + not_batched, batches_open=batches_open,
                           discrepancies_open=disc_open, holds=len(holds))
    blocking = rec.blocking()
    if not_batched:
        blocking.append(f"{not_batched} submitted scripts are not in a marking batch")
    return {**rec.__dict__, "not_batched": not_batched, "blocking": blocking, "ok": not blocking}


async def _holds(session: AsyncSession, attempt_ids: list[uuid.UUID]) -> dict[uuid.UUID, str]:
    """Results are held while an integrity case on the attempt is undecided (FR-AP-IN-04)."""
    if not attempt_ids:
        return {}
    rows = (await session.execute(text(
        "SELECT attempt_id, reference FROM assess.integrity_case WHERE attempt_id = ANY(:ids) AND status IN ('open', 'investigating', 'hearing')"),
        {"ids": attempt_ids})).all()
    return {r[0]: f"Integrity case {r[1]}" for r in rows}


async def compute(session: AsyncSession, actor: Principal, assessment_id: uuid.UUID, dry_run: bool) -> dict[str, Any]:
    """POST /assessments/{id}/results/compute (FR-AP-RS-01): raw marks from the counting marks, percentage
    with half-up rounding, symbol from the effective grade scale, supplementary cap, holds."""
    attrs = await access.assessment(session, assessment_id)
    await authorize(actor, "result", "compute", assessment_id, attrs)
    a = await session.get(m.Assessment, assessment_id, with_for_update=True)
    assert a is not None
    if a.status == "released" and not dry_run:
        raise errors.result_released("Results are released. Use a correction for any change.")
    scale = await grade_scale(session, a)
    if scale is None:
        raise errors.state_conflict("No grade scale is in force. Ask the administrator to add one.")
    entries = await _entries(session, a.id)
    attempts = [e["attempt_id"] for e in entries if e["attempt_status"] in ("submitted", "marked")]
    scores = await marking.script_scores(session, attempts)
    holds = await _holds(session, attempts)
    cap = Decimal(str(a.config["cap_pct"])) if a.is_supplementary and (a.config or {}).get("cap_pct") is not None else None
    sections = {}
    if attempts:
        sections = {r[0]: r[1] or "" for r in (await session.execute(text(
            "SELECT pi.id, pi.section FROM assess.paper_item pi JOIN assess.exam_session es ON es.paper_version_id = pi.paper_version_id "
            "WHERE es.assessment_id = :a"), {"a": a.id})).all()}
    existing = {r.student_id: r for r in (await session.execute(select(m.Result).where(m.Result.assessment_id == a.id))).scalars().all()}
    preview = []
    total = Decimal(a.total_marks)
    for e in entries:
        att = e["attempt_id"] if e["attempt_status"] in ("submitted", "marked") else None
        row: dict[str, Any] = {"student_id": e["student_id"], "student_no": e["student_no"], "name": e["name"], "attempt_id": att}
        if att is None:
            row.update(raw_marks=None, percentage=None, symbol=ABSENT, status="draft", hold_reason=None, components=None)
        else:
            sc = scores[att]
            raw = min(max(sc["total"], Decimal(0)), total)
            pct = d.apply_cap(d.percentage(raw, total), cap)
            comp: dict[str, Decimal] = {}
            for item, v in sc["items"].items():
                comp[sections.get(item, "") or "Paper"] = comp.get(sections.get(item, "") or "Paper", Decimal(0)) + (v or 0)
            row.update(raw_marks=raw, percentage=pct, symbol=d.symbol_for(pct, scale.boundaries),
                       status="held" if att in holds else "draft", hold_reason=holds.get(att),
                       components={"sections": {k: str(v) for k, v in comp.items()}, "adjustment": str(sc["delta"]),
                                   "capped": cap is not None and pct == cap})
        preview.append(row)
    rec = await reconciliation(session, a.id)
    pcts = [r["percentage"] for r in preview if r["percentage"] is not None]
    pass_pct = Decimal(scale.pass_pct if scale.pass_pct is not None else a.pass_mark_pct)
    summary = {"entries": len(preview), "with_marks": len(pcts), "absent": sum(1 for r in preview if r["symbol"] == ABSENT),
               "held": sum(1 for r in preview if r["status"] == "held"),
               "pass": sum(1 for p in pcts if p >= pass_pct), "mean_pct": round(float(sum(pcts) / len(pcts)), 2) if pcts else None,
               "symbols": dict(Counter(r["symbol"] for r in preview)), "grade_scale": scale.name}
    if dry_run:
        return {"dry_run": True, "summary": summary, "reconciliation": rec, "results": preview}
    batch = (await session.execute(select(m.ResultBatch).where(
        m.ResultBatch.assessment_id == a.id, m.ResultBatch.status != "released"))).scalar()
    if batch is None:
        batch = m.ResultBatch(id=uuid7(), assessment_id=a.id, counts=summary, status="draft", created_by=actor.id)
        session.add(batch)
        await session.flush()
    elif batch.status != "draft":
        # A recompute after approval invalidates the approvals (two-person rule applies to what is released).
        batch.status, batch.approved_by_hod, batch.approved_by_exo = "draft", None, None
        batch.approved_hod_at = batch.approved_exo_at = None
    batch.counts = {**summary, "reconciliation": rec}
    changed = 0
    for r in preview:
        cur = existing.get(r["student_id"])
        if cur is not None and cur.status in ("released", "corrected"):
            continue
        if cur is None:
            cur = m.Result(id=uuid7(), assessment_id=a.id, student_id=r["student_id"], created_by=actor.id)
            session.add(cur)
        cur.attempt_id, cur.raw_marks, cur.percentage, cur.symbol = r["attempt_id"], r["raw_marks"], r["percentage"], r["symbol"]
        cur.status, cur.hold_reason, cur.components, cur.result_batch_id = r["status"], r["hold_reason"], r["components"], batch.id
        cur.approved_by = None
        changed += 1
    await audit.record(session, actor, "results.computed", "assessment", a.id, detail={"results": changed, "batch": str(batch.id)})
    return {"dry_run": False, "batch_id": str(batch.id), "summary": summary, "reconciliation": rec, "results": preview}


async def approve(session: AsyncSession, actor: Principal, batch_id: uuid.UUID) -> dict[str, Any]:
    """BR-AP-06: the head of department approves, then the exam officer; two different people."""
    rb = await session.get(m.ResultBatch, batch_id, with_for_update=True)
    if rb is None:
        raise errors.not_found("We could not find that result batch.")
    attrs = await access.assessment(session, rb.assessment_id)
    rec = await reconciliation(session, rb.assessment_id)
    if rec["blocking"]:
        raise errors.state_conflict("Release checks are failing: " + "; ".join(rec["blocking"]) + ".", blocking=rec["blocking"])
    now = utcnow()
    if rb.status == "draft":
        await authorize(actor, "result", "approve_hod", rb.assessment_id, attrs)
        rb.status, rb.approved_by_hod, rb.approved_hod_at = d.RESULT_BATCH.next(rb.status, "approve_hod"), actor.id, now
    elif rb.status == "hod_approved":
        await authorize(actor, "result", "approve_exo", rb.assessment_id, attrs)
        if actor.id == rb.approved_by_hod:
            raise errors.forbidden("A second person must approve. You approved this batch as head of department.")
        rb.status, rb.approved_by_exo, rb.approved_exo_at = d.RESULT_BATCH.next(rb.status, "approve_exo"), actor.id, now
        await session.execute(text("UPDATE assess.result SET status = 'approved', approved_by = :by WHERE result_batch_id = :b "
                                   "AND status = 'draft'"), {"b": rb.id, "by": actor.id})
        a = await session.get(m.Assessment, rb.assessment_id)
        assert a is not None
        if a.status in ("written", "marking"):
            a.status = pd.ASSESSMENT.next(a.status, "approve")
        await events.publish(session, actor, "assess.result.approved", rb.id, {"result_batch_id": rb.id, "assessment_id": rb.assessment_id})
    else:
        raise errors.state_conflict("This batch is already approved.")
    await audit.record(session, actor, f"results.{rb.status}", "result_batch", rb.id)
    return {"status": rb.status}


async def release(session: AsyncSession, actor: Principal, batch_id: uuid.UUID) -> dict[str, Any]:
    """Release to students and export to the SIS. Held results stay held (FR-AP-RS-03, RS-04)."""
    rb = await session.get(m.ResultBatch, batch_id, with_for_update=True)
    if rb is None:
        raise errors.not_found("We could not find that result batch.")
    await authorize(actor, "result", "release", rb.assessment_id, await access.assessment(session, rb.assessment_id))
    if rb.status != "approved":
        raise errors.state_conflict("Results need approval by the head of department and the exam officer first.")
    now = utcnow()
    rb.status, rb.released_at = d.RESULT_BATCH.next(rb.status, "release"), now
    rows = (await session.execute(text(
        "UPDATE assess.result SET status = 'released', released_at = :t WHERE result_batch_id = :b AND status = 'approved' "
        "RETURNING id, student_id, attempt_id"), {"b": rb.id, "t": now})).all()
    a = await session.get(m.Assessment, rb.assessment_id)
    assert a is not None
    if a.status == "approved":
        a.status = pd.ASSESSMENT.next(a.status, "release")
    await session.execute(text("UPDATE assess.attempt SET status = 'marked' WHERE id = ANY(:ids) AND status = 'submitted'"),
                          {"ids": [r[2] for r in rows if r[2]]})
    await session.execute(text(
        "UPDATE assess.marking_batch SET status = 'closed' WHERE assessment_id = :a AND status = 'moderated'"), {"a": a.id})
    for _, student_id, _ in rows:
        await notify.send(session, person_id=student_id, person_kind="student", template_id="assess.results_released",
                          params={"assessment": a.name}, dedupe_key=f"rr:{a.id}:{student_id}", link="/results")
    export_id = await export_batch(session, rb)
    await audit.record(session, actor, "results.released", "result_batch", rb.id, detail={"released": len(rows)})
    return {"status": rb.status, "released": len(rows), "sis_export_id": str(export_id)}


async def _payload(session: AsyncSession, where: str, params: dict[str, Any]) -> list[dict[str, Any]]:
    rows = (await session.execute(text(
        "SELECT r.id AS result_id, st.student_no, sj.code AS subject_code, p.name AS period_code, a.kind, a.weight_pct, "
        "r.raw_marks, r.percentage, r.symbol, r.status FROM assess.result r JOIN core.student st ON st.id = r.student_id "
        "JOIN assess.assessment a ON a.id = r.assessment_id JOIN core.subject sj ON sj.id = a.subject_id "
        f"JOIN core.academic_period p ON p.id = a.period_id WHERE {where}"), params)).mappings().all()
    return [{k: (str(v) if isinstance(v, uuid.UUID | Decimal) else v) for k, v in r.items()} for r in rows]


async def export_batch(session: AsyncSession, rb: m.ResultBatch) -> uuid.UUID:
    payload = await _payload(session, "r.result_batch_id = :b AND r.status = 'released'", {"b": rb.id})
    ex = m.SisExport(id=uuid7(), result_batch_id=rb.id, status="queued", kind="results", payload=payload, acknowledged_count=0,
                     exceptions=[], attempts=0)
    session.add(ex)
    await session.flush()
    await send_export(session, ex)
    return ex.id


async def send_export(session: AsyncSession, ex: m.SisExport) -> None:
    """Send and reconcile acknowledgements (FR-AP-RS-04). Failures stay queued for the retry job."""
    ex.attempts += 1
    try:
        ack = await get_sis().export_results(session, list(ex.payload or []))
    except Exception as e:
        ex.status, ex.error = ("failed" if ex.attempts >= 5 else "queued"), str(e)[:500]
        return
    ex.sent_at = ex.ack_at = utcnow()
    ex.acknowledged_count, ex.exceptions = len(ack.acknowledged), ack.exceptions
    ex.status, ex.error = "acknowledged", None


async def request_correction(session: AsyncSession, actor: Principal, result_id: uuid.UUID, body: dict[str, Any],
                             appeal_id: uuid.UUID | None = None) -> uuid.UUID:
    """POST /results/{id}/corrections: the head of department requests; the exam officer approves."""
    r = await session.get(m.Result, result_id, with_for_update=True)
    if r is None:
        raise errors.not_found("We could not find that result.")
    if appeal_id is None:
        await authorize(actor, "result", "request_correction", result_id, await access.assessment(session, r.assessment_id))
    if r.status not in ("released", "corrected"):
        raise errors.state_conflict("Only released results are corrected. Recompute results that are not released.")
    pending = (await session.execute(text("SELECT 1 FROM assess.result_correction WHERE result_id = :r AND status = 'pending'"),
                                     {"r": r.id})).scalar()
    if pending:
        raise errors.state_conflict("A correction for this result is already waiting for approval.")
    a = await session.get(m.Assessment, r.assessment_id)
    assert a is not None
    raw = Decimal(str(body["raw_marks"]))
    if raw < 0 or raw > Decimal(a.total_marks):
        raise errors.mark_out_of_range(f"Enter raw marks between 0 and {Decimal(a.total_marks).normalize():f}.")
    scale = await grade_scale(session, a)
    assert scale is not None
    pct = d.percentage(raw, Decimal(a.total_marks))
    if a.is_supplementary and (a.config or {}).get("cap_pct") is not None:
        pct = d.apply_cap(pct, Decimal(str(a.config["cap_pct"])))
    rc = m.ResultCorrection(id=uuid7(), result_id=r.id, appeal_id=appeal_id, reason_code=body["reason_code"],
                            previous={"raw_marks": str(r.raw_marks), "percentage": str(r.percentage), "symbol": r.symbol},
                            corrected={"raw_marks": str(q2(raw)), "percentage": str(pct),
                                       "symbol": d.symbol_for(pct, scale.boundaries)},
                            requested_by=actor.id, status="pending", note=body.get("note"), created_by=actor.id)
    session.add(rc)
    officers = (await session.execute(text("SELECT id FROM core.staff WHERE 'exam_officer' = ANY(roles) AND active"))).scalars().all()
    for o in officers:
        await notify.send(session, person_id=o, person_kind="staff", template_id="assess.correction_pending", params={},
                          dedupe_key=f"rc:{rc.id}:{o}", link="/results/corrections")
    await audit.record(session, actor, "result.correction_requested", "result", r.id, detail={"to": rc.corrected}, reason=body.get("note"))
    await session.flush()
    return rc.id


async def decide_correction(session: AsyncSession, actor: Principal, correction_id: uuid.UUID, approve: bool,
                            note: str | None) -> dict[str, Any]:
    rc = await session.get(m.ResultCorrection, correction_id, with_for_update=True)
    if rc is None:
        raise errors.not_found("We could not find that correction.")
    r = await session.get(m.Result, rc.result_id, with_for_update=True)
    assert r is not None
    await authorize(actor, "result", "approve_correction", r.id, await access.assessment(session, r.assessment_id))
    if rc.status != "pending":
        raise errors.state_conflict("This correction is already decided.")
    if rc.requested_by == actor.id:
        raise errors.forbidden("A second person must approve a correction you requested.")
    now = utcnow()
    rc.status, rc.approved_by, rc.approved_at = ("approved" if approve else "rejected"), actor.id, now
    if note:
        rc.note = f"{rc.note or ''}\nDecision: {note}".strip()
    if approve:
        r.raw_marks = Decimal(rc.corrected["raw_marks"])
        r.percentage = Decimal(rc.corrected["percentage"])
        r.symbol, r.status = rc.corrected["symbol"], "corrected"
        await events.publish(session, actor, "assess.result.corrected", r.id,
                             {"result_id": r.id, "assessment_id": r.assessment_id, "correction_id": rc.id, "reason_code": rc.reason_code})
        payload = await _payload(session, "r.id = :r", {"r": r.id})
        ex = m.SisExport(id=uuid7(), result_batch_id=r.result_batch_id, status="queued", kind="correction", payload=payload,
                         acknowledged_count=0, exceptions=[], attempts=0, result_correction_id=rc.id)
        session.add(ex)
        await session.flush()
        await send_export(session, ex)
    await audit.record(session, actor, f"result.correction_{rc.status}", "result", r.id, reason=note)
    return {"status": rc.status}


async def mark_sheet(session: AsyncSession, actor: Principal, assessment_id: uuid.UUID) -> tuple[bytes, str]:
    """Mark sheet workbook: one row per candidate, a column per question, totals that reconcile to the
    results (FR-AP-RS-05)."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    attrs = await access.assessment(session, assessment_id)
    await authorize(actor, "result", "mark_sheet", assessment_id, attrs)
    a = await session.get(m.Assessment, assessment_id)
    assert a is not None
    entries = await _entries(session, a.id)
    attempts = [e["attempt_id"] for e in entries if e["attempt_status"] in ("submitted", "marked")]
    scores = await marking.script_scores(session, attempts)
    items = (await session.execute(text(
        "SELECT DISTINCT ON (pi.position) pi.id, pi.position, pi.marks FROM assess.paper_item pi "
        "JOIN assess.exam_session es ON es.paper_version_id = pi.paper_version_id WHERE es.assessment_id = :a ORDER BY pi.position"),
        {"a": a.id})).all()
    results = {r[0]: r for r in (await session.execute(text(
        "SELECT student_id, raw_marks, percentage, symbol, status FROM assess.result WHERE assessment_id = :a"), {"a": a.id})).all()}
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Mark sheet"
    subject = await access.subject(session, a.subject_id)
    ws.append([f"{subject['code']} {subject['name']}: {a.name}"])
    ws.append([f"Total marks {Decimal(a.total_marks).normalize():f} · generated {utcnow():%Y/%m/%d %H:%M} UTC by {actor.display_name}"])
    ws.append([])
    head = ["Student number", "Name"] + [f"Q{p} ({Decimal(mk).normalize():f})" for _, p, mk in items] + ["Adjustment", "Raw", "Percentage",
                                                                                                    "Symbol", "Result status", "Check"]
    ws.append(head)
    for c in ws[4]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="0F766E")
        c.alignment = Alignment(wrap_text=True, vertical="center")
    for e in sorted(entries, key=lambda x: x["student_no"]):
        res = results.get(e["student_id"])
        att = e["attempt_id"] if e["attempt_status"] in ("submitted", "marked") else None
        row: list[Any] = [e["student_no"], e["name"]]
        if att:
            sc = scores[att]
            row += [float(sc["items"].get(i[0])) if sc["items"].get(i[0]) is not None else None for i in items]
            row.append(float(sc["delta"]))
            total = float(min(max(sc["total"], Decimal(0)), Decimal(a.total_marks)))
        else:
            row += [None] * len(items) + [None]
            total = None
        row += [float(res[1]) if res and res[1] is not None else None, float(res[2]) if res and res[2] is not None else None,
                res[3] if res else None, res[4] if res else "not computed"]
        row.append("OK" if (res is None or (res[1] is None and total is None)) or (res and res[1] is not None and total is not None
                                                                                  and abs(float(res[1]) - total) < 0.005)
                   else ("Recompute" if res and res[4] not in ("released", "corrected") else "Corrected"))
        ws.append(row)
    for i in range(1, len(head) + 1):
        ws.column_dimensions[get_column_letter(i)].width = 14 if i > 2 else 22
    ws.freeze_panes = "C5"
    buf = io.BytesIO()
    wb.save(buf)
    await audit.record(session, actor, "results.mark_sheet", "assessment", a.id)
    return buf.getvalue(), f"mark-sheet-{subject['code']}-{a.name[:30].replace(' ', '-')}.xlsx"
