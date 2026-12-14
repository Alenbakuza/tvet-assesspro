"""Marking (FR-AP-MK-01..08), discrepancies (BR-AP-08) and moderation of marks (FR-AP-MD-03..05).

Marks are append-only (ADR-AP-04): every save inserts a new row that supersedes the marker's previous
row for the same item and role. assess.current_mark shows the latest per role, and the counting mark
per item follows domain.PRECEDENCE.
"""
from __future__ import annotations

import hashlib
import secrets
import uuid
from collections import defaultdict
from decimal import Decimal
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from assess.integrations import notify
from assess.integrations.ai_gateway import get_gateway
from assess.modules.marking import domain as d
from assess.modules.papers import domain as pd
from assess.modules.papers.service import paper_content
from assess.shared import access, audit, errors, events, params
from assess.shared import models as m
from assess.shared.auth import SYSTEM, Principal
from assess.shared.authz import authorize
from assess.shared.clock import utcnow
from assess.shared.errors import FieldError
from assess.shared.ids import uuid7

HUMAN_ROLES = ("first", "second", "third", "remark")


def script_code(attempt_id: uuid.UUID | str) -> str:
    """Anonymous script code shown to markers (BR-AP-05). Stable per attempt, reveals nothing."""
    h = hashlib.sha256(f"script:{attempt_id}".encode()).hexdigest().upper()
    return f"S-{h[:4]}-{h[4:8]}"


async def assessment_attempts(session: AsyncSession, assessment_id: uuid.UUID) -> list[uuid.UUID]:
    return list((await session.execute(text(
        "SELECT at.id FROM assess.attempt at JOIN assess.session_candidate sc ON sc.id = at.session_candidate_id "
        "JOIN assess.exam_session es ON es.id = sc.session_id WHERE es.assessment_id = :a AND NOT es.is_practice "
        "AND at.status IN ('submitted', 'marked') ORDER BY at.id"), {"a": assessment_id})).scalars())


async def _items_for_attempt(session: AsyncSession, attempt_id: uuid.UUID) -> tuple[uuid.UUID, list[dict[str, Any]]]:
    pv = (await session.execute(text(
        "SELECT es.paper_version_id FROM assess.attempt at JOIN assess.session_candidate sc ON sc.id = at.session_candidate_id "
        "JOIN assess.exam_session es ON es.id = sc.session_id WHERE at.id = :a"), {"a": attempt_id})).scalar()
    if pv is None:
        raise errors.not_found("We could not find the paper for this script.")
    return pv, await paper_content(session, pv, include_keys=True)


_content_cache: dict[uuid.UUID, list[dict[str, Any]]] = {}


async def auto_mark_attempt(session: AsyncSession, attempt_id: uuid.UUID) -> int:
    """Score objective items once (FR-AP-MK-01). Re-running is harmless: items with an auto mark are skipped."""
    pv, items = await _items_for_attempt(session, attempt_id)
    have = set((await session.execute(text(
        "SELECT paper_item_id FROM assess.mark WHERE attempt_id = :a AND role = 'auto'"), {"a": attempt_id})).scalars())
    responses = {r[0]: (r[1], r[2]) for r in (await session.execute(text(
        "SELECT paper_item_id, answer, answer_text FROM assess.response WHERE attempt_id = :a"), {"a": attempt_id})).all()}
    n = 0
    for it in items:
        if not it["auto_markable"] or it["id"] in have:
            continue
        ans, ans_text = responses.get(it["id"], (None, None))
        score = d.auto_mark(it["item_type"], it["key"], it["options"], ans if isinstance(ans, dict) else None, ans_text,
                            Decimal(it["marks"]))
        if score is None:
            continue
        session.add(m.Mark(id=uuid7(), attempt_id=attempt_id, paper_item_id=it["id"], role="auto", marks=score,
                           flags=[] if ans is not None else ["no_response"], entered_at=utcnow()))
        n += 1
    return n


async def current_marks(session: AsyncSession, attempt_ids: list[uuid.UUID]) -> dict[uuid.UUID, dict[uuid.UUID | None, dict[str, Decimal]]]:
    rows = (await session.execute(text(
        "SELECT attempt_id, paper_item_id, role, marks FROM assess.current_mark WHERE attempt_id = ANY(:ids)"),
        {"ids": attempt_ids})).all()
    out: dict[uuid.UUID, dict[uuid.UUID | None, dict[str, Decimal]]] = defaultdict(lambda: defaultdict(dict))
    for a, item, role, marks in rows:
        out[a][item][role] = Decimal(marks)
    return out


async def script_scores(session: AsyncSession, attempt_ids: list[uuid.UUID]) -> dict[uuid.UUID, dict[str, Any]]:
    """Counting marks per item and script total. A script-level adjustment (no item) adds a delta."""
    cur = await current_marks(session, attempt_ids)
    out: dict[uuid.UUID, dict[str, Any]] = {}
    for a in attempt_ids:
        items: dict[uuid.UUID, Decimal | None] = {}
        delta = Decimal(0)
        for item, roles in cur.get(a, {}).items():
            if item is None:
                delta += roles.get("adjustment", Decimal(0))
                continue
            items[item] = d.effective_marks(roles)
        total = sum((v for v in items.values() if v is not None), Decimal(0)) + delta
        out[a] = {"items": items, "delta": delta, "total": d.q2(total)}
    return out


# ---------------------------------------------------------------------------------------------
# Batches and allocation (FR-AP-MK-02, MK-04)
# ---------------------------------------------------------------------------------------------

async def create_batch(session: AsyncSession, actor: Principal, assessment_id: uuid.UUID, body: dict[str, Any]) -> dict[str, Any]:
    attrs = await access.assessment(session, assessment_id)
    await authorize(actor, "marking_batch", "create", "new", attrs)
    a = await session.get(m.Assessment, assessment_id, with_for_update=True)
    assert a is not None
    if a.status in ("approved", "released"):
        raise errors.result_released("Results for this assessment are approved; use the correction process.")
    markers = [str(x) for x in body.get("marker_ids") or []]
    if not markers:
        raise errors.field_error("marker_ids", "REQUIRED", "Choose at least one marker.")
    valid = set(str(x) for x in (await session.execute(text(
        "SELECT id FROM core.staff WHERE id = ANY(:ids) AND active AND roles && ARRAY['marker', 'lecturer', 'moderator', 'hod']"),
        {"ids": [uuid.UUID(x) for x in markers]})).scalars())
    if len(valid) != len(set(markers)):
        raise errors.field_error("marker_ids", "NOT_A_MARKER", "Every marker must be an active staff member with a marking role.")
    taken = set((await session.execute(text(
        "SELECT DISTINCT ma.attempt_id FROM assess.marking_assignment ma JOIN assess.marking_batch b ON b.id = ma.batch_id "
        "WHERE b.assessment_id = :a AND ma.role = 'first'"), {"a": a.id})).scalars())
    attempts = [x for x in await assessment_attempts(session, a.id) if x not in taken]
    if not attempts:
        raise errors.state_conflict("There are no submitted scripts waiting for marking.")
    pct = int(body["second_marking_pct"]) if body.get("second_marking_pct") is not None else int(await params.get(session, "marking.second_pct"))
    threshold = Decimal(str(await params.get(session, "marking.discrepancy_pct")))
    seed = int(body.get("seed") or secrets.randbits(48))
    batch = m.MarkingBatch(id=uuid7(), assessment_id=a.id, scope={"attempts": len(attempts)}, status="created",
                           second_marking_pct=pct, discrepancy_threshold=threshold, name=body.get("name") or f"{a.name} batch",
                           seed=seed, created_by=actor.id)
    session.add(batch)
    await session.flush()
    for x in attempts:
        await auto_mark_attempt(session, x)
    alloc = d.allocate([str(x) for x in attempts], markers, seed)
    seconds = d.second_marking_sample(sorted(alloc), pct, seed) if len(markers) > 1 else []
    for att, marker in alloc.items():
        session.add(m.MarkingAssignment(id=uuid7(), batch_id=batch.id, marker_id=uuid.UUID(marker), role="first",
                                        attempt_id=uuid.UUID(att), status="assigned", created_by=actor.id))
    for att in seconds:
        second = d.second_marker_for(alloc[att], markers, seed)
        if second:
            session.add(m.MarkingAssignment(id=uuid7(), batch_id=batch.id, marker_id=uuid.UUID(second), role="second",
                                            attempt_id=uuid.UUID(att), status="assigned", created_by=actor.id))
    batch.status = d.BATCH.next(batch.status, "allocate")
    if a.status == "written":
        a.status = pd.ASSESSMENT.next(a.status, "marking")
    elif a.status == "scheduled":
        a.status = "marking"
    counts: dict[str, int] = defaultdict(int)
    for marker in alloc.values():
        counts[marker] += 1
    for marker, n in counts.items():
        await notify.send(session, person_id=uuid.UUID(marker), person_kind="staff", template_id="assess.marking_assigned",
                          params={"count": n, "assessment": a.name}, dedupe_key=f"mk:{batch.id}:{marker}", link="/marking")
    await audit.record(session, actor, "marking.batch_created", "marking_batch", batch.id,
                       detail={"scripts": len(attempts), "markers": len(markers), "second": len(seconds), "seed": seed})
    return {"id": str(batch.id), "scripts": len(attempts), "second_marked": len(seconds), "allocation": dict(counts)}


async def _assignment(session: AsyncSession, actor: Principal, assignment_id: uuid.UUID, action: str,
                      lock: bool = False) -> m.MarkingAssignment:
    attrs = await access.assignment(session, assignment_id)
    await authorize(actor, "marking_assignment", action, assignment_id, attrs, hide_existence=True)
    ma = await session.get(m.MarkingAssignment, assignment_id, with_for_update=lock)
    assert ma is not None
    return ma


async def _criteria(session: AsyncSession, rubric_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[dict[str, Any]]]:
    if not rubric_ids:
        return {}
    rows = (await session.execute(text(
        "SELECT id, rubric_id, position, criterion, levels, weight FROM assess.rubric_criterion WHERE rubric_id = ANY(:ids) "
        "ORDER BY rubric_id, position"), {"ids": rubric_ids})).mappings().all()
    out: dict[uuid.UUID, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        out[r["rubric_id"]].append({"id": str(r["id"]), "criterion": r["criterion"], "levels": r["levels"], "weight": r["weight"]})
    return out


async def script(session: AsyncSession, actor: Principal, assignment_id: uuid.UUID) -> dict[str, Any]:
    """Blind script view (BR-AP-05): no name or student number, and a second marker never sees the first
    marker's marks. Third markers and re-markers see the earlier marks only when resolving."""
    ma = await _assignment(session, actor, assignment_id, "read")
    pv, items = await _items_for_attempt(session, ma.attempt_id)
    batch = await session.get(m.MarkingBatch, ma.batch_id)
    assert batch is not None
    a = await session.get(m.Assessment, batch.assessment_id)
    assert a is not None
    responses = {r["paper_item_id"]: dict(r) for r in (await session.execute(text(
        "SELECT paper_item_id, answer, answer_text, flagged, saved_at FROM assess.response WHERE attempt_id = :a"),
        {"a": ma.attempt_id})).mappings().all()}
    cur = (await current_marks(session, [ma.attempt_id])).get(ma.attempt_id, {})
    rubrics = await _criteria(session, list({it["rubric_id"] for it in items if it.get("rubric_id")}))
    exemplars = defaultdict(list)
    for r in (await session.execute(text(
            "SELECT question_version_id, level_label, answer_text, rationale FROM assess.exemplar WHERE question_version_id = ANY(:v)"),
            {"v": [it["version_id"] for it in items]})).mappings().all():
        exemplars[r["question_version_id"]].append({"level": r["level_label"], "answer_text": r["answer_text"], "rationale": r["rationale"]})
    own = {r["paper_item_id"]: dict(r) for r in (await session.execute(text(
        "SELECT paper_item_id, marks, rubric_levels, comment, flags, entered_at FROM assess.current_mark WHERE attempt_id = :a "
        "AND role = :r AND marker_id = :me"), {"a": ma.attempt_id, "r": ma.role, "me": actor.id})).mappings().all()}
    can_see_others = ma.role == "third"  # re-marks for appeals are blind (FR-AP-AA-03)
    out_items = []
    for it in items:
        roles = cur.get(it["id"], {})
        entry: dict[str, Any] = {
            "paper_item_id": str(it["id"]), "position": it["position"], "section": it["section"], "item_type": it["item_type"],
            "stem_html": it["stem_html"], "marks": it["marks"], "options": it["options"], "matching": it.get("matching"),
            "set_title": it["set_title"], "set_stimulus": it["set_stimulus"], "memo": {"key": it["key"], "explanation": it["explanation"]},
            "auto_markable": it["auto_markable"], "rubric": rubrics.get(it["rubric_id"]) if it.get("rubric_id") else None,
            "exemplars": exemplars.get(it["version_id"], []), "response": responses.get(it["id"]),
            "auto_mark": roles.get("auto"), "my_mark": own.get(it["id"]),
        }
        if can_see_others:
            entry["other_marks"] = {k: v for k, v in roles.items() if k in ("first", "second", "third")}
        out_items.append(entry)
    return {"assignment_id": str(ma.id), "script_code": script_code(ma.attempt_id), "role": ma.role, "status": ma.status,
            "assessment": {"name": a.name, "total_marks": a.total_marks, "ai_suggestions_enabled": a.ai_suggestions_enabled},
            "batch": {"id": str(batch.id), "name": batch.name, "status": batch.status}, "items": out_items,
            "started_at": ma.started_at, "completed_at": ma.completed_at}


async def save_marks(session: AsyncSession, actor: Principal, assignment_id: uuid.UUID, entries: list[dict[str, Any]]) -> dict[str, Any]:
    """PUT /marking/assignments/{id}/marks: append-only, range-validated (FR-AP-MK-03)."""
    ma = await _assignment(session, actor, assignment_id, "mark", lock=True)
    if ma.status == "done":
        raise errors.state_conflict("This script is complete. Ask the head of department to reopen it.")
    batch = await session.get(m.MarkingBatch, ma.batch_id)
    assert batch is not None
    a = await session.get(m.Assessment, batch.assessment_id)
    assert a is not None
    if a.status in ("approved", "released"):
        raise errors.result_released("Results are approved; use the correction process.")
    if batch.status not in ("in_marking", "marked", "compared", "moderation") and ma.role not in ("remark",):
        raise errors.state_conflict("This batch is not open for marking.")
    pv, items = await _items_for_attempt(session, ma.attempt_id)
    by_id = {str(it["id"]): it for it in items}
    rubrics = await _criteria(session, list({it["rubric_id"] for it in items if it.get("rubric_id")}))
    prev = {str(r[0]): r[1] for r in (await session.execute(text(
        "SELECT paper_item_id, id FROM assess.current_mark WHERE attempt_id = :a AND role = :r"),
        {"a": ma.attempt_id, "r": ma.role})).all()}
    problems: list[FieldError] = []
    saved = 0
    now = utcnow()
    for e in entries:
        pid = str(e["paper_item_id"])
        it = by_id.get(pid)
        if it is None:
            raise errors.field_error("paper_item_id", "UNKNOWN_ITEM", "A mark refers to a question that is not in this script.")
        if it["auto_markable"] and ma.role in ("first", "second"):
            problems.append(FieldError(pid, "AUTO_MARKED", f"Question {it['position']} is marked automatically."))
            continue
        marks = d.parse_number(e.get("marks"))
        if marks is None:
            problems.append(FieldError(pid, "REQUIRED", f"Enter a mark for question {it['position']}."))
            continue
        crit = {c["id"]: c for c in rubrics.get(it["rubric_id"], [])} if it.get("rubric_id") else None
        issues = d.validate_mark(marks, Decimal(it["marks"]), e.get("rubric_levels"), crit)
        if issues:
            raise errors.mark_out_of_range(issues[0], errors=[FieldError(pid, "MARK_OUT_OF_RANGE", x) for x in issues])
        mk = m.Mark(id=uuid7(), attempt_id=ma.attempt_id, paper_item_id=it["id"], role=ma.role, marker_id=actor.id,
                    marks=d.q2(marks), rubric_levels=e.get("rubric_levels"), comment=(e.get("comment") or None),
                    supersedes_id=prev.get(pid), ai_suggestion=e.get("ai_suggestion"), flags=list(e.get("flags") or []),
                    appeal_id=ma.appeal_id if ma.role == "remark" else None, entered_at=now)
        session.add(mk)
        await session.flush()
        for lv in e.get("rubric_levels") or []:
            lvl = next(x for x in crit[str(lv["criterion_id"])]["levels"] if str(x["label"]) == str(lv["level"])) if crit else None
            session.add(m.RubricScore(id=uuid7(), mark_id=mk.id, criterion_id=uuid.UUID(str(lv["criterion_id"])),
                                      level_label=str(lv["level"]), marks=Decimal(str(lv.get("marks", lvl["marks"] if lvl else 0)))))
        saved += 1
    if problems and not saved:
        raise errors.validation_failed(problems[0].message, errors=problems)
    if ma.status == "assigned":
        ma.status, ma.started_at = "in_progress", now
    return {"saved": saved, "problems": [p.as_dict() for p in problems], "status": ma.status}


async def suggestion(session: AsyncSession, actor: Principal, assignment_id: uuid.UUID, paper_item_id: uuid.UUID) -> dict[str, Any]:
    """AI marking suggestion (FR-AP-MK-06, ADR-AP-05): only when enabled for the assessment, only for
    rubric items, logged when opened, never applied automatically."""
    ma = await _assignment(session, actor, assignment_id, "suggestion")
    batch = await session.get(m.MarkingBatch, ma.batch_id)
    assert batch is not None
    a = await session.get(m.Assessment, batch.assessment_id)
    assert a is not None
    if not a.ai_suggestions_enabled:
        return {"status": "disabled", "levels": [], "total": None, "confidence": 0, "evidence": []}
    if ma.role == "second":
        # Second markers mark independently; a suggestion would anchor them (D-13).
        return {"status": "disabled", "levels": [], "total": None, "confidence": 0, "evidence": [], "reason": "second_marking"}
    pv, items = await _items_for_attempt(session, ma.attempt_id)
    it = next((x for x in items if x["id"] == paper_item_id), None)
    if it is None or not it.get("rubric_id"):
        return {"status": "no_suggestion", "levels": [], "total": None, "confidence": 0, "evidence": []}
    crit = (await _criteria(session, [it["rubric_id"]])).get(it["rubric_id"], [])
    answer = (await session.execute(text("SELECT answer_text FROM assess.response WHERE attempt_id = :a AND paper_item_id = :p"),
                                    {"a": ma.attempt_id, "p": paper_item_id})).scalar() or ""
    ex = [dict(r) for r in (await session.execute(text(
        "SELECT level_label AS level, answer_text FROM assess.exemplar WHERE question_version_id = :v"),
        {"v": it["version_id"]})).mappings().all()]
    memo = " ".join(str(v) for v in (it["key"] or {}).values() if isinstance(v, str)) + " " + (it["explanation"] or "")
    sug = await get_gateway().suggest(answer, crit, ex, memo)
    await audit.record(session, actor, "ai.suggestion_viewed", "marking_assignment", ma.id,
                       detail={"item": str(paper_item_id), "status": sug.status, "confidence": sug.confidence, "model": sug.meta.get("model")})
    return {"status": sug.status, "levels": sug.levels, "total": sug.total, "confidence": sug.confidence, "evidence": sug.evidence,
            "model": sug.meta.get("model"), "redaction": sug.meta.get("redaction")}


async def complete(session: AsyncSession, actor: Principal, assignment_id: uuid.UUID) -> dict[str, Any]:
    ma = await _assignment(session, actor, assignment_id, "complete", lock=True)
    if ma.status == "done":
        return {"status": "done"}
    pv, items = await _items_for_attempt(session, ma.attempt_id)
    have = set((await session.execute(text(
        "SELECT paper_item_id FROM assess.current_mark WHERE attempt_id = :a AND role = :r"), {"a": ma.attempt_id, "r": ma.role})).scalars())
    need = [it for it in items if not it["auto_markable"]] if ma.role in ("first", "second", "remark") else []
    missing = [it["position"] for it in need if it["id"] not in have]
    if missing:
        raise errors.validation_failed(f"Mark every question before completing. Missing: {', '.join(str(x) for x in missing)}.",
                                       errors=[FieldError("marks", "MISSING", str(x)) for x in missing])
    now = utcnow()
    ma.status, ma.completed_at = "done", now
    if ma.started_at:
        ma.seconds_spent = int((now - ma.started_at).total_seconds())
    await audit.record(session, actor, "marking.script_completed", "marking_assignment", ma.id)
    if ma.role == "remark" and ma.appeal_id:
        from assess.modules.appeals import service as appeals

        await appeals.remark_received(session, ma)
    else:
        await advance_batch(session, ma.batch_id)
    return {"status": "done"}


async def advance_batch(session: AsyncSession, batch_id: uuid.UUID) -> str:
    """When every first and second assignment is done, compare and record discrepancies (FR-AP-MK-05)."""
    batch = await session.get(m.MarkingBatch, batch_id, with_for_update=True)
    assert batch is not None
    if batch.status != "in_marking":
        return batch.status
    open_count = (await session.execute(text(
        "SELECT count(*) FROM assess.marking_assignment WHERE batch_id = :b AND role IN ('first', 'second') AND status <> 'done'"),
        {"b": batch.id})).scalar()
    if open_count:
        return batch.status
    batch.status = d.BATCH.next(batch.status, "all_marked")
    await compare(session, batch)
    return batch.status


async def compare(session: AsyncSession, batch: m.MarkingBatch) -> int:
    pairs = (await session.execute(text(
        "SELECT attempt_id FROM assess.marking_assignment WHERE batch_id = :b AND role = 'second'"), {"b": batch.id})).scalars().all()
    script_limit = Decimal(str(await params.get(session, "marking.discrepancy_script_marks")))
    found = 0
    for att in pairs:
        cur = (await current_marks(session, [att])).get(att, {})
        _, items = await _items_for_attempt(session, att)
        mx = {str(it["id"]): Decimal(it["marks"]) for it in items}
        first = {str(k): v["first"] for k, v in cur.items() if k is not None and "first" in v}
        second = {str(k): v["second"] for k, v in cur.items() if k is not None and "second" in v}
        for dsc in d.find_discrepancies(first, second, mx, Decimal(batch.discrepancy_threshold), script_limit):
            session.add(m.Discrepancy(id=uuid7(), attempt_id=att, paper_item_id=uuid.UUID(dsc.paper_item_id) if dsc.paper_item_id else None,
                                      first_mark=dsc.first, second_mark=dsc.second, status="open", batch_id=batch.id))
            found += 1
    batch.status = d.BATCH.next(batch.status, "compare")
    await audit.record(session, SYSTEM, "marking.compared", "marking_batch", batch.id, detail={"discrepancies": found})
    return found


async def resolve_discrepancy(session: AsyncSession, actor: Principal, discrepancy_id: uuid.UUID, body: dict[str, Any]) -> dict[str, Any]:
    """POST /discrepancies/{id}/resolve: the head of department (or an assigned third marker) sets the final
    mark with a reason. Item-level: a third mark. Script-level: the chosen marker's item marks stand."""
    dsc = await session.get(m.Discrepancy, discrepancy_id, with_for_update=True)
    if dsc is None or dsc.batch_id is None:
        raise errors.not_found("We could not find that discrepancy.")
    third = (await session.execute(text(
        "SELECT id FROM assess.marking_assignment WHERE batch_id = :b AND attempt_id = :a AND role = 'third' AND marker_id = :me"),
        {"b": dsc.batch_id, "a": dsc.attempt_id, "me": actor.id})).scalar()
    if not third:
        await authorize(actor, "marking_batch", "resolve_discrepancy", dsc.batch_id, await access.batch(session, dsc.batch_id))
    if dsc.status == "resolved":
        raise errors.state_conflict("This discrepancy is already resolved.")
    note = (body.get("note") or "").strip()
    if len(note) < 5:
        raise errors.field_error("note", "REQUIRED", "Give a reason for the final mark.")
    now = utcnow()
    _, items = await _items_for_attempt(session, dsc.attempt_id)
    mx = {it["id"]: Decimal(it["marks"]) for it in items}
    prev = {r[0]: r[1] for r in (await session.execute(text(
        "SELECT paper_item_id, id FROM assess.current_mark WHERE attempt_id = :a AND role = 'third'"), {"a": dsc.attempt_id})).all()}
    if dsc.paper_item_id is not None:
        final = d.parse_number(body.get("final_mark"))
        if final is None and body.get("use") in ("first", "second"):
            final = Decimal(dsc.first_mark if body["use"] == "first" else dsc.second_mark)
        if final is None or final < 0 or final > mx[dsc.paper_item_id]:
            raise errors.mark_out_of_range(f"Enter a final mark between 0 and {mx[dsc.paper_item_id].normalize():f}.")
        session.add(m.Mark(id=uuid7(), attempt_id=dsc.attempt_id, paper_item_id=dsc.paper_item_id, role="third", marker_id=actor.id,
                           marks=d.q2(final), comment=note, reason_code="discrepancy", supersedes_id=prev.get(dsc.paper_item_id),
                           flags=[], entered_at=now))
        dsc.final_mark = d.q2(final)
    else:
        use = body.get("use")
        if use not in ("first", "second"):
            raise errors.field_error("use", "REQUIRED", "Choose whose marks stand for this script.")
        cur = (await current_marks(session, [dsc.attempt_id])).get(dsc.attempt_id, {})
        total = Decimal(0)
        for item, roles in cur.items():
            if item is None or use not in roles:
                continue
            session.add(m.Mark(id=uuid7(), attempt_id=dsc.attempt_id, paper_item_id=item, role="third", marker_id=actor.id,
                               marks=roles[use], comment=note, reason_code=f"discrepancy_{use}", supersedes_id=prev.get(item),
                               flags=[], entered_at=now))
            total += roles[use]
        dsc.final_mark = d.q2(total)
    dsc.status, dsc.resolved_by, dsc.resolution_note = "resolved", actor.id, note
    await audit.record(session, actor, "marking.discrepancy_resolved", "discrepancy", dsc.id, detail={"final": dsc.final_mark}, reason=note)
    return {"status": "resolved", "final_mark": dsc.final_mark}


async def assign_third(session: AsyncSession, actor: Principal, discrepancy_id: uuid.UUID, marker_id: uuid.UUID) -> dict[str, str]:
    dsc = await session.get(m.Discrepancy, discrepancy_id)
    if dsc is None or dsc.batch_id is None:
        raise errors.not_found("We could not find that discrepancy.")
    await authorize(actor, "marking_batch", "resolve_discrepancy", dsc.batch_id, await access.batch(session, dsc.batch_id))
    earlier = set((await session.execute(text(
        "SELECT marker_id FROM assess.marking_assignment WHERE batch_id = :b AND attempt_id = :a"),
        {"b": dsc.batch_id, "a": dsc.attempt_id})).scalars())
    if marker_id in earlier:
        raise errors.field_error("marker_id", "PREVIOUS_MARKER", "The third marker must be someone who has not marked this script.")
    exists = (await session.execute(text(
        "SELECT id FROM assess.marking_assignment WHERE batch_id = :b AND attempt_id = :a AND role = 'third'"),
        {"b": dsc.batch_id, "a": dsc.attempt_id})).scalar()
    if exists:
        await session.execute(text("UPDATE assess.marking_assignment SET marker_id = :m WHERE id = :i"), {"m": marker_id, "i": exists})
        aid = exists
    else:
        ma = m.MarkingAssignment(id=uuid7(), batch_id=dsc.batch_id, marker_id=marker_id, role="third", attempt_id=dsc.attempt_id,
                                 status="assigned", created_by=actor.id)
        session.add(ma)
        aid = ma.id
    await audit.record(session, actor, "marking.third_assigned", "discrepancy", dsc.id)
    return {"assignment_id": str(aid)}


# ---------------------------------------------------------------------------------------------
# Moderation of marks (FR-AP-MD-03..05)
# ---------------------------------------------------------------------------------------------

async def draw_sample(session: AsyncSession, actor: Principal, batch_id: uuid.UUID, moderator_id: uuid.UUID | None,
                      external: bool) -> dict[str, Any]:
    attrs = await access.batch(session, batch_id)
    await authorize(actor, "marking_batch", "sample", batch_id, attrs)
    batch = await session.get(m.MarkingBatch, batch_id, with_for_update=True)
    assert batch is not None
    if batch.status == "in_marking":
        raise errors.state_conflict("Finish marking before drawing the moderation sample.")
    open_d = (await session.execute(text("SELECT count(*) FROM assess.discrepancy WHERE batch_id = :b AND status = 'open'"),
                                    {"b": batch.id})).scalar()
    if open_d:
        raise errors.state_conflict(f"Resolve the {open_d} open discrepancies first.")
    if batch.status == "marked":
        await compare(session, batch)
        return await draw_sample(session, actor, batch_id, moderator_id, external)
    if batch.status != "compared":
        raise errors.state_conflict("A sample has already been drawn for this batch.")
    a = await session.get(m.Assessment, batch.assessment_id)
    assert a is not None
    attempts = list((await session.execute(text(
        "SELECT DISTINCT attempt_id FROM assess.marking_assignment WHERE batch_id = :b AND role = 'first'"), {"b": batch.id})).scalars())
    scores = await script_scores(session, attempts)
    p = await params.get_many(session, ["moderation.sample_pct", "moderation.sample_min", "moderation.borderline_band_pct"])
    seed = secrets.randbits(48)
    sample = d.moderation_sample({str(k): v["total"] for k, v in scores.items()}, Decimal(a.total_marks), Decimal(a.pass_mark_pct or 50),
                                 int(p["moderation.sample_pct"]), int(p["moderation.sample_min"]),
                                 Decimal(str(p["moderation.borderline_band_pct"])), seed)
    mod = moderator_id or actor.id
    if mod in set((await session.execute(text("SELECT DISTINCT marker_id FROM assess.marking_assignment WHERE batch_id = :b"),
                                          {"b": batch.id})).scalars()):
        raise errors.field_error("moderator_id", "WAS_MARKER", "The moderator cannot be one of the batch's markers.")
    rv = m.ModerationReview(id=uuid7(), target_type="marking_batch", target_id=batch.id, moderator_id=mod, is_external=external,
                            status="assigned", checklist_code="marks", seed=seed, created_by=actor.id)
    session.add(rv)
    await session.flush()
    for att, reason in sample:
        session.add(m.ModerationSample(id=uuid7(), review_id=rv.id, attempt_id=uuid.UUID(att), reason=reason, seed=seed))
    batch.status = d.BATCH.next(batch.status, "draw_sample")
    await notify.send(session, person_id=mod, person_kind="staff", template_id="assess.moderation_assigned",
                      params={"paper": f"marks for {a.name}"}, dedupe_key=f"mm:{rv.id}", link=f"/moderation/{rv.id}")
    await audit.record(session, actor, "moderation.sample_drawn", "marking_batch", batch.id, detail={"size": len(sample), "seed": seed})
    return {"review_id": str(rv.id), "size": len(sample), "seed": seed,
            "sample": [{"script_code": script_code(x), "reason": r, "total": scores[uuid.UUID(x)]["total"]} for x, r in sample]}


async def sample_view(session: AsyncSession, actor: Principal, review_id: uuid.UUID) -> dict[str, Any]:
    rv = await session.get(m.ModerationReview, review_id)
    if rv is None or rv.target_type != "marking_batch" or (rv.moderator_id != actor.id and not actor.has("hod", "exam_officer")):
        raise errors.not_found("We could not find that moderation task.")
    batch = await session.get(m.MarkingBatch, rv.target_id)
    assert batch is not None
    a = await session.get(m.Assessment, batch.assessment_id)
    assert a is not None
    rows = (await session.execute(text(
        "SELECT id, attempt_id, reason, moderator_mark, difference FROM assess.moderation_sample WHERE review_id = :r ORDER BY reason, attempt_id"),
        {"r": rv.id})).mappings().all()
    scores = await script_scores(session, [r["attempt_id"] for r in rows])
    return {"review_id": str(rv.id), "batch": {"id": str(batch.id), "name": batch.name, "status": batch.status},
            "assessment": {"name": a.name, "total_marks": a.total_marks, "pass_mark_pct": a.pass_mark_pct},
            "samples": [{"id": str(r["id"]), "attempt_id": str(r["attempt_id"]), "script_code": script_code(r["attempt_id"]),
                         "reason": r["reason"], "marker_total": scores[r["attempt_id"]]["total"], "moderator_mark": r["moderator_mark"],
                         "difference": r["difference"]} for r in rows]}


async def moderator_script(session: AsyncSession, actor: Principal, review_id: uuid.UUID, attempt_id: uuid.UUID) -> dict[str, Any]:
    """The moderator sees the script with the counting marks and comments, still without identity."""
    rv = await session.get(m.ModerationReview, review_id)
    if rv is None or rv.moderator_id != actor.id:
        raise errors.not_found("We could not find that moderation task.")
    inside = (await session.execute(text("SELECT 1 FROM assess.moderation_sample WHERE review_id = :r AND attempt_id = :a"),
                                    {"r": rv.id, "a": attempt_id})).scalar()
    if not inside:
        raise errors.blind_violation("This script is not in your sample.")
    _, items = await _items_for_attempt(session, attempt_id)
    responses = {r[0]: r[1] for r in (await session.execute(text(
        "SELECT paper_item_id, answer FROM assess.response WHERE attempt_id = :a"), {"a": attempt_id})).all()}
    comments = {(r[0], r[1]): r[2] for r in (await session.execute(text(
        "SELECT paper_item_id, role, comment FROM assess.current_mark WHERE attempt_id = :a"), {"a": attempt_id})).all()}
    scores = (await script_scores(session, [attempt_id]))[attempt_id]
    return {"script_code": script_code(attempt_id), "total": scores["total"],
            "items": [{"paper_item_id": str(it["id"]), "position": it["position"], "stem_html": it["stem_html"], "marks": it["marks"],
                       "item_type": it["item_type"], "options": it["options"], "memo": {"key": it["key"], "explanation": it["explanation"]},
                       "response": responses.get(it["id"]), "awarded": scores["items"].get(it["id"]),
                       "comment": comments.get((it["id"], "first")) or comments.get((it["id"], "third"))} for it in items]}


async def record_sample_mark(session: AsyncSession, actor: Principal, review_id: uuid.UUID, sample_id: uuid.UUID,
                             moderator_mark: Decimal) -> dict[str, Any]:
    rv = await session.get(m.ModerationReview, review_id)
    if rv is None or rv.moderator_id != actor.id:
        raise errors.not_found("We could not find that moderation task.")
    if rv.status == "completed":
        raise errors.state_conflict("This review is completed.")
    ms = await session.get(m.ModerationSample, sample_id, with_for_update=True)
    if ms is None or ms.review_id != rv.id:
        raise errors.not_found("We could not find that sampled script.")
    batch = await session.get(m.MarkingBatch, rv.target_id)
    assert batch is not None
    a = await session.get(m.Assessment, batch.assessment_id)
    assert a is not None
    if moderator_mark < 0 or moderator_mark > Decimal(a.total_marks):
        raise errors.mark_out_of_range(f"Enter a mark between 0 and {Decimal(a.total_marks).normalize():f}.")
    total = (await script_scores(session, [ms.attempt_id]))[ms.attempt_id]["total"]
    ms.moderator_mark, ms.difference = d.q2(moderator_mark), d.q2(moderator_mark - total)
    if rv.status == "assigned":
        rv.status = "in_progress"
    return {"difference": ms.difference}


async def record_marks_review(session: AsyncSession, actor: Principal, review_id: uuid.UUID, body: dict[str, Any]) -> dict[str, Any]:
    """Complete marks moderation: mandatory checklist, every sampled script moderated, then sign off or
    send back for re-marking (FR-AP-MD-04). Sign-off publishes assess.marks.moderated."""
    rv = await session.get(m.ModerationReview, review_id, with_for_update=True)
    if rv is None or rv.target_type != "marking_batch":
        raise errors.not_found("We could not find that moderation task.")
    if rv.moderator_id != actor.id:
        raise errors.forbidden("This moderation task is assigned to someone else.")
    await authorize(actor, "marking_batch", "moderate", rv.target_id, await access.batch(session, rv.target_id))
    if rv.status == "completed":
        raise errors.state_conflict("This review is already completed.")
    batch = await session.get(m.MarkingBatch, rv.target_id, with_for_update=True)
    assert batch is not None
    await session.execute(text("DELETE FROM assess.moderation_comment WHERE review_id = :r"), {"r": rv.id})
    for a in body.get("answers", []):
        session.add(m.ModerationComment(id=uuid7(), review_id=rv.id, check_code=a["check_code"], answer=a.get("answer"),
                                        comment=a.get("comment")))
    for c in body.get("comments", []):
        session.add(m.ModerationComment(id=uuid7(), review_id=rv.id, item_ref=str(c.get("item_ref") or ""), comment=c["comment"]))
    rv.summary = body.get("summary")
    decision = body.get("decision")
    if not decision:
        rv.status = "in_progress"
        return {"status": rv.status}
    checklist = await params.get(session, "moderation.marks_checklist")
    answers = {a["check_code"]: a for a in body.get("answers", [])}
    unanswered = [c["label"] for c in checklist if c.get("mandatory") and answers.get(c["code"], {}).get("answer") not in ("yes", "no", "na")]
    if unanswered:
        raise errors.validation_failed("Answer every mandatory check before completing the review",
                                       errors=[FieldError("answers", "REQUIRED", u) for u in unanswered])
    pending = (await session.execute(text(
        "SELECT count(*) FROM assess.moderation_sample WHERE review_id = :r AND moderator_mark IS NULL"), {"r": rv.id})).scalar()
    if pending:
        raise errors.validation_failed(f"Moderate every sampled script first ({pending} left).")
    if decision != "approved" and not (body.get("summary") or "").strip():
        raise errors.field_error("summary", "REQUIRED", "Explain what needs to change.")
    rv.status, rv.decision, rv.completed_at = "completed", decision, utcnow()
    if decision == "approved":
        batch.status = d.BATCH.next(batch.status, "sign_off")
        diffs = [Decimal(x) for x in (await session.execute(text(
            "SELECT difference FROM assess.moderation_sample WHERE review_id = :r"), {"r": rv.id})).scalars()]
        await events.publish(session, actor, "assess.marks.moderated", batch.id,
                             {"batch_id": batch.id, "assessment_id": batch.assessment_id, "sample_size": len(diffs),
                              "mean_difference": d.q2(sum(diffs, Decimal(0)) / len(diffs)) if diffs else 0})
    else:
        batch.status = d.BATCH.next(batch.status, "remark")
        # Reopen the sampled scripts' first marking for review; the head of department may also adjust.
        await session.execute(text(
            "UPDATE assess.marking_assignment SET status = 'in_progress', completed_at = NULL WHERE batch_id = :b AND role = 'first' "
            "AND attempt_id IN (SELECT attempt_id FROM assess.moderation_sample WHERE review_id = :r)"), {"b": batch.id, "r": rv.id})
    await audit.record(session, actor, f"moderation.marks_{decision}", "marking_batch", batch.id, reason=body.get("summary"))
    return {"status": rv.status, "batch_status": batch.status}


async def adjust(session: AsyncSession, actor: Principal, body: dict[str, Any]) -> dict[str, Any]:
    """POST /marks/adjustments (FR-AP-MD-05): the head of department adjusts one script's items or a
    whole batch by a delta, with a reason code. Each adjustment is a new mark row."""
    batch_id = uuid.UUID(str(body["batch_id"]))
    await authorize(actor, "marking_batch", "adjust", batch_id, await access.batch(session, batch_id))
    batch = await session.get(m.MarkingBatch, batch_id)
    assert batch is not None
    a = await session.get(m.Assessment, batch.assessment_id)
    assert a is not None
    if a.status in ("approved", "released"):
        raise errors.result_released("Results are approved; use the correction process.")
    reason, code = (body.get("reason") or "").strip(), body.get("reason_code")
    if not code or len(reason) < 5:
        raise errors.field_error("reason", "REQUIRED", "Choose a reason code and explain the adjustment.")
    now = utcnow()
    n = 0
    if body.get("scope") == "batch":
        delta = d.parse_number(body.get("delta"))
        if delta is None or abs(delta) > Decimal(a.total_marks) / 4:
            raise errors.mark_out_of_range("A batch adjustment must be within a quarter of the total marks.")
        attempts = list((await session.execute(text(
            "SELECT DISTINCT attempt_id FROM assess.marking_assignment WHERE batch_id = :b AND role = 'first'"), {"b": batch.id})).scalars())
        prev = {r[0]: r[1] for r in (await session.execute(text(
            "SELECT attempt_id, id FROM assess.current_mark WHERE attempt_id = ANY(:ids) AND paper_item_id IS NULL AND role = 'adjustment'"),
            {"ids": attempts})).all()}
        cur = await current_marks(session, attempts)
        for att in attempts:
            existing = cur.get(att, {}).get(None, {}).get("adjustment", Decimal(0))
            session.add(m.Mark(id=uuid7(), attempt_id=att, paper_item_id=None, role="adjustment", marker_id=actor.id,
                               marks=d.q2(existing + delta), reason_code=code, comment=reason, supersedes_id=prev.get(att),
                               flags=["batch_delta"], approved_by=actor.id, entered_at=now))
            n += 1
    else:
        att = uuid.UUID(str(body["attempt_id"]))
        _, items = await _items_for_attempt(session, att)
        mx = {str(it["id"]): Decimal(it["marks"]) for it in items}
        prev = {str(r[0]): r[1] for r in (await session.execute(text(
            "SELECT paper_item_id, id FROM assess.current_mark WHERE attempt_id = :a AND role = 'adjustment'"), {"a": att})).all()}
        for e in body.get("items") or []:
            pid = str(e["paper_item_id"])
            val = d.parse_number(e.get("marks"))
            if pid not in mx or val is None or val < 0 or val > mx[pid]:
                raise errors.mark_out_of_range("An adjusted mark is outside the item's range.")
            session.add(m.Mark(id=uuid7(), attempt_id=att, paper_item_id=uuid.UUID(pid), role="adjustment", marker_id=actor.id,
                               marks=d.q2(val), reason_code=code, comment=reason, supersedes_id=prev.get(pid), flags=[],
                               approved_by=actor.id, entered_at=now))
            n += 1
    await audit.record(session, actor, "marks.adjusted", "marking_batch", batch.id, detail={"rows": n, "scope": body.get("scope")},
                       reason=reason)
    return {"adjusted": n}


async def progress(session: AsyncSession, batch_id: uuid.UUID) -> dict[str, Any]:
    rows = (await session.execute(text(
        "SELECT ma.marker_id, st.full_name, ma.role, count(*) AS total, count(*) FILTER (WHERE ma.status = 'done') AS done, "
        "count(*) FILTER (WHERE ma.status = 'in_progress') AS in_progress, round(avg(ma.seconds_spent) FILTER (WHERE ma.status = 'done'))::int AS avg_sec "
        "FROM assess.marking_assignment ma JOIN core.staff st ON st.id = ma.marker_id WHERE ma.batch_id = :b "
        "GROUP BY ma.marker_id, st.full_name, ma.role ORDER BY ma.role, st.full_name"), {"b": batch_id})).mappings().all()
    disc = (await session.execute(text(
        "SELECT count(*) FILTER (WHERE status = 'open') AS open, count(*) FILTER (WHERE status = 'resolved') AS resolved "
        "FROM assess.discrepancy WHERE batch_id = :b"), {"b": batch_id})).mappings().one()
    reviews = (await session.execute(text(
        "SELECT r.id, r.status, r.decision, r.is_external, st.full_name AS moderator FROM assess.moderation_review r "
        "JOIN core.staff st ON st.id = r.moderator_id WHERE r.target_type = 'marking_batch' AND r.target_id = :b ORDER BY r.created_at"),
        {"b": batch_id})).mappings().all()
    return {"markers": [dict(r) for r in rows], "discrepancies": dict(disc), "reviews": [dict(r) for r in reviews]}
