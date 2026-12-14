"""Academic integrity (FR-AP-IV-03..06): cases from incidents, flags, similarity and anomalies; evidence;
outcomes with sanctions and marks holds."""
from __future__ import annotations

import itertools
import json
import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from assess.integrations import notify
from assess.integrations.similarity import common_phrasing, compare
from assess.modules.integrity.domain import AttemptFeatures, score_attempt
from assess.shared import audit, errors, events, params
from assess.shared import models as m
from assess.shared.auth import SYSTEM, Principal
from assess.shared.authz import authorize
from assess.shared.clock import utcnow
from assess.shared.ids import reference, uuid7

OUTCOMES = {"no_case", "warning", "mark_penalty", "zero", "referred"}


async def _attempt_context(session: AsyncSession, attempt_id: uuid.UUID) -> dict[str, Any]:
    row = (await session.execute(text(
        "SELECT sc.student_id, es.assessment_id, es.id AS session_id FROM assess.attempt at "
        "JOIN assess.session_candidate sc ON sc.id = at.session_candidate_id JOIN assess.exam_session es ON es.id = sc.session_id "
        "WHERE at.id = :a"), {"a": attempt_id})).mappings().first()
    if row is None:
        raise errors.not_found("We could not find that attempt.")
    return dict(row)


async def open_case(session: AsyncSession, actor: Principal, body: dict[str, Any]) -> dict[str, Any]:
    await authorize(actor, "integrity_case", "create", "new")
    attempt_id = body.get("attempt_id")
    student_id = body.get("student_id")
    assessment_id = body.get("assessment_id")
    incident_id = body.get("incident_id")
    if incident_id:
        inc = await session.get(m.ExamIncident, incident_id, with_for_update=True)
        if inc is None:
            raise errors.not_found("We could not find that incident.")
        if inc.escalated_case_id:
            raise errors.conflict("This incident is already a case.")
        if inc.session_candidate_id:
            attempt_id = attempt_id or (await session.execute(text(
                "SELECT id FROM assess.attempt WHERE session_candidate_id = :c"), {"c": inc.session_candidate_id})).scalar()
            student_id = student_id or (await session.execute(text(
                "SELECT student_id FROM assess.session_candidate WHERE id = :c"), {"c": inc.session_candidate_id})).scalar()
    if attempt_id:
        ctx = await _attempt_context(session, attempt_id)
        student_id, assessment_id = ctx["student_id"], ctx["assessment_id"]
    if not student_id:
        raise errors.field_error("student_id", "REQUIRED", "Choose the student or the script the case is about.")
    owner = (await session.execute(text(
        "SELECT id FROM core.staff WHERE 'integrity_officer' = ANY(roles) AND active ORDER BY staff_no LIMIT 1"))).scalar()
    if owner is None:
        raise errors.state_conflict("No integrity officer is set up.")
    case = m.IntegrityCase(id=uuid7(), student_id=student_id, source=body["source"], assessment_id=assessment_id, status="open",
                           owner_id=actor.id if actor.has("integrity_officer") else owner, marks_hold=bool(body.get("marks_hold", True)),
                           reference=reference("INT"), title=body["title"], summary=body.get("summary"), attempt_id=attempt_id,
                           incident_id=incident_id, statements=[], evidence_file_ids=body.get("evidence_file_ids") or None,
                           created_by=actor.id)
    session.add(case)
    await session.flush()
    if incident_id:
        await session.execute(text("UPDATE assess.exam_incident SET escalated_case_id = :c WHERE id = :i"), {"c": case.id, "i": incident_id})
    if body.get("similarity_report_id"):
        await session.execute(text("UPDATE assess.similarity_report SET status = 'case' WHERE id = :r"), {"r": body["similarity_report_id"]})
    if body.get("anomaly_id"):
        await session.execute(text("UPDATE assess.anomaly SET outcome = 'case', reviewed_by = :by, reviewed_at = now() WHERE id = :a"),
                              {"a": body["anomaly_id"], "by": actor.id})
    if case.marks_hold and attempt_id:
        await session.execute(text(
            "UPDATE assess.result SET status = 'held', hold_reason = :r WHERE attempt_id = :a AND status IN ('draft', 'approved')"),
            {"a": attempt_id, "r": f"Integrity case {case.reference}"})
    await events.publish(session, actor, "assess.integrity.flagged", case.id,
                         {"case_id": case.id, "source": case.source, "assessment_id": assessment_id})
    if case.owner_id != actor.id:
        await notify.send(session, person_id=case.owner_id, person_kind="staff", template_id="assess.integrity_flag",
                          params={"assessment": body["title"]}, dedupe_key=f"ic:{case.id}", link=f"/integrity/{case.id}")
    await audit.record(session, actor, "integrity.case_opened", "integrity_case", case.id, detail={"source": case.source})
    return {"id": str(case.id), "reference": case.reference}


async def update_case(session: AsyncSession, actor: Principal, case_id: uuid.UUID, body: dict[str, Any]) -> dict[str, Any]:
    await authorize(actor, "integrity_case", "update", case_id)
    case = await session.get(m.IntegrityCase, case_id, with_for_update=True)
    if case is None:
        raise errors.not_found("We could not find that case.")
    if case.status in ("decided", "closed"):
        raise errors.state_conflict("This case is decided.")
    order = ["open", "investigating", "hearing"]
    if body.get("status"):
        if body["status"] not in order or order.index(body["status"]) < order.index(case.status):
            raise errors.state_conflict("A case moves forward: open, investigating, hearing.")
        case.status = body["status"]
    if body.get("hearing_at"):
        case.hearing_at = body["hearing_at"]
    if body.get("summary") is not None:
        case.summary = body["summary"]
    if body.get("statement"):
        case.statements = [*(case.statements or []), {"by": actor.display_name, "at": utcnow().isoformat(), "text": body["statement"][:8000],
                                                      "party": body.get("party", "officer")}]
    if body.get("evidence_file_ids"):
        case.evidence_file_ids = list({*(case.evidence_file_ids or []), *body["evidence_file_ids"]})
    await audit.record(session, actor, "integrity.case_updated", "integrity_case", case.id, detail={"status": case.status})
    await session.flush()
    return {"status": case.status}


async def outcome(session: AsyncSession, actor: Principal, case_id: uuid.UUID, body: dict[str, Any]) -> dict[str, Any]:
    """POST /integrity/cases/{id}/outcome: record the outcome and sanction; the marks hold is released
    and, for a penalty, an adjustment mark is recorded so recomputed results reflect it."""
    await authorize(actor, "integrity_case", "decide", case_id)
    case = await session.get(m.IntegrityCase, case_id, with_for_update=True)
    if case is None:
        raise errors.not_found("We could not find that case.")
    if case.status in ("decided", "closed"):
        raise errors.state_conflict("This case is already decided.")
    oc = body["outcome"]
    if oc not in OUTCOMES:
        raise errors.field_error("outcome", "INVALID", "Choose an outcome.")
    case.status, case.outcome, case.sanction, case.decided_at = "decided", oc, body.get("sanction"), utcnow()
    if oc in ("mark_penalty", "zero") and case.attempt_id:
        a = await session.get(m.Assessment, case.assessment_id)
        assert a is not None
        from assess.modules.marking.service import script_scores

        current = (await script_scores(session, [case.attempt_id]))[case.attempt_id]
        penalty = Decimal(str(body.get("penalty_marks") or 0)) if oc == "mark_penalty" else current["total"]
        if penalty <= 0:
            raise errors.field_error("penalty_marks", "REQUIRED", "Enter the marks to deduct.")
        prev = (await session.execute(text(
            "SELECT id, marks FROM assess.current_mark WHERE attempt_id = :a AND paper_item_id IS NULL AND role = 'adjustment'"),
            {"a": case.attempt_id})).first()
        session.add(m.Mark(id=uuid7(), attempt_id=case.attempt_id, paper_item_id=None, role="adjustment", marker_id=actor.id,
                           marks=Decimal(prev[1] if prev else 0) - penalty, reason_code="integrity", comment=f"Case {case.reference}",
                           supersedes_id=prev[0] if prev else None, flags=["integrity"], approved_by=actor.id, entered_at=utcnow()))
    if case.attempt_id:
        await session.execute(text(
            "UPDATE assess.result SET status = 'draft', hold_reason = NULL WHERE attempt_id = :a AND status = 'held'"),
            {"a": case.attempt_id})
    case.marks_hold = False
    await audit.record(session, actor, "integrity.decided", "integrity_case", case.id, detail={"outcome": oc}, reason=body.get("sanction"))
    return {"status": case.status, "outcome": oc}


async def similarity_check(session: AsyncSession, actor: Principal, assessment_id: uuid.UUID,
                           paper_item_id: uuid.UUID | None) -> dict[str, Any]:
    """POST /similarity/checks: pairwise n-gram containment over written answers (in-house fallback;
    the licensed provider is an integration point). Answers under 30 words are skipped."""
    await authorize(actor, "integrity_case", "similarity", assessment_id)
    threshold = float(await params.get(session, "similarity.threshold_pct"))
    min_words = int(await params.get(session, "similarity.min_common_words"))
    rows = (await session.execute(text(
        "SELECT r.attempt_id, r.paper_item_id, r.answer_text FROM assess.response r JOIN assess.attempt at ON at.id = r.attempt_id "
        "JOIN assess.session_candidate sc ON sc.id = at.session_candidate_id JOIN assess.exam_session es ON es.id = sc.session_id "
        "JOIN assess.paper_item pi ON pi.id = r.paper_item_id JOIN assess.question_version v ON v.id = pi.question_version_id "
        "JOIN assess.question q ON q.id = v.question_id WHERE es.assessment_id = :a AND q.item_type IN ('long', 'short', 'calculation') "
        "AND (CAST(:p AS uuid) IS NULL OR r.paper_item_id = CAST(:p AS uuid)) AND at.status IN ('submitted', 'marked') "
        "AND array_length(regexp_split_to_array(coalesce(r.answer_text, ''), '\\s+'), 1) >= 30"),
        {"a": assessment_id, "p": paper_item_id})).all()
    by_item: dict[uuid.UUID, list[tuple[uuid.UUID, str]]] = {}
    for att, pid, txt in rows:
        by_item.setdefault(pid, []).append((att, txt))
    found = 0
    compared = 0
    for pid, answers in by_item.items():
        template = common_phrasing([t for _, t in answers])
        for (a1, t1), (a2, t2) in itertools.combinations(answers, 2):
            compared += 1
            res = compare(t1, t2, ignore=template)
            if res.score_pct < threshold or sum(e - s for s, e in res.spans_a) < min_words:
                continue
            x, y = sorted([a1, a2], key=str)
            exists = (await session.execute(text(
                "SELECT 1 FROM assess.similarity_report WHERE attempt_id = :x AND other_attempt_id = :y AND paper_item_id = :p"),
                {"x": x, "y": y, "p": pid})).scalar()
            if exists:
                continue
            spans = {"a": res.spans_a, "b": res.spans_b} if x == a1 else {"a": res.spans_b, "b": res.spans_a}
            session.add(m.SimilarityReport(id=uuid7(), attempt_id=x, other_attempt_id=y, paper_item_id=pid, assessment_id=assessment_id,
                                           provider="in_house_ngram", score_pct=Decimal(str(res.score_pct)), spans=spans, status="open",
                                           created_by=actor.id))
            found += 1
    await audit.record(session, actor, "integrity.similarity_run", "assessment", assessment_id, detail={"pairs": compared, "flagged": found})
    return {"pairs_compared": compared, "flagged": found, "threshold_pct": threshold}


async def score_anomalies(session: AsyncSession, assessment_id: uuid.UUID | None = None) -> int:
    """Worker: score submitted attempts that have no anomaly review yet (FR-AP-IV-04)."""
    rows = (await session.execute(text(
        "SELECT at.id, es.id AS session_id, es.duration_min, at.started_at, at.submitted_at, "
        "(SELECT count(*) FROM assess.attempt_event e WHERE e.attempt_id = at.id AND e.event IN ('fullscreen_exit', 'focus_lost')) AS focus, "
        "(SELECT count(*) FROM assess.attempt_event e WHERE e.attempt_id = at.id AND e.event = 'connection_lost') AS disc, "
        "(SELECT count(*) FROM assess.attempt_event e WHERE e.attempt_id = at.id AND e.event = 'paste') AS pastes, "
        "(SELECT coalesce(sum((e.detail->>'chars')::int), 0) FROM assess.attempt_event e WHERE e.attempt_id = at.id AND e.event = 'paste') AS paste_chars, "
        "(SELECT count(*) FROM assess.response r WHERE r.attempt_id = at.id AND r.answer IS NOT NULL) AS answered, "
        "(SELECT array_agg(coalesce(r.time_spent_sec, 0)) FROM assess.response r WHERE r.attempt_id = at.id) AS secs "
        "FROM assess.attempt at JOIN assess.session_candidate sc ON sc.id = at.session_candidate_id "
        "JOIN assess.exam_session es ON es.id = sc.session_id WHERE at.status IN ('submitted', 'marked') AND at.started_at IS NOT NULL "
        "AND at.submitted_at > now() - interval '30 days' AND (CAST(:a AS uuid) IS NULL OR es.assessment_id = CAST(:a AS uuid))"),
        {"a": assessment_id})).mappings().all()
    by_session: dict[uuid.UUID, list[float]] = {}
    for r in rows:
        by_session.setdefault(r["session_id"], []).append((r["submitted_at"] - r["started_at"]).total_seconds() / 60)
    n = 0
    for r in rows:
        f = AttemptFeatures(str(r["id"]), r["duration_min"], (r["submitted_at"] - r["started_at"]).total_seconds() / 60, r["focus"],
                            r["disc"], r["pastes"], r["paste_chars"], r["answered"], list(r["secs"] or []))
        for flag in score_attempt(f, by_session[r["session_id"]]):
            res = await session.execute(text(
                "INSERT INTO assess.anomaly (attempt_id, rule, score, reasons, session_id) VALUES (:a, :r, :s, CAST(:x AS jsonb), :sid) "
                "ON CONFLICT (attempt_id, rule) DO NOTHING"),
                {"a": r["id"], "r": flag.rule, "s": Decimal(str(round(flag.score, 4))), "x": json.dumps(flag.reasons),
                 "sid": r["session_id"]})
            n += res.rowcount or 0  # type: ignore[attr-defined]
    if n:
        await audit.record(session, SYSTEM, "integrity.anomalies_scored", "assessment", assessment_id or "*", detail={"new": n})
    return n
