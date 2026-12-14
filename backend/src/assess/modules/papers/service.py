"""Assessments, blueprints, papers and paper moderation (FR-AP-BP-01..09, FR-AP-MD-01/02/05, BR-AP-02)."""
from __future__ import annotations

import uuid
from datetime import timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from assess.integrations import documents, notify
from assess.modules.items.domain import is_auto_markable, plain_text
from assess.modules.papers import domain as d
from assess.shared import access, audit, errors, params
from assess.shared import models as m
from assess.shared.auth import Principal
from assess.shared.authz import authorize
from assess.shared.clock import utcnow
from assess.shared.errors import FieldError
from assess.shared.ids import uuid7

# --- Assessments (FR-AP-BP-01) -------------------------------------------------------------------

async def create_assessment(session: AsyncSession, actor: Principal, body: dict[str, Any]) -> uuid.UUID:
    attrs = await access.subject(session, uuid.UUID(str(body["subject_id"])))
    await authorize(actor, "assessment", "create", "new", attrs)
    existing = (await session.execute(text(
        "SELECT coalesce(sum(weight_pct), 0) FROM assess.assessment WHERE subject_id = :s AND period_id = :p "
        "AND is_supplementary = false"), {"s": body["subject_id"], "p": body["period_id"]})).scalar() or Decimal(0)
    if not body.get("is_supplementary") and Decimal(existing) + Decimal(str(body["weight_pct"])) > 100:
        raise errors.field_error("weight_pct", "WEIGHTS_EXCEED_100",
                                 f"The subject's assessments already carry {Decimal(existing).normalize():f} percent; "
                                 "weightings must sum to 100 percent.")
    if body.get("ai_suggestions_enabled") and not actor.has("hod"):
        # Q3 default: AI suggestions are enabled per assessment with HoD approval, also at creation.
        raise errors.forbidden("Only the head of department can enable AI marking suggestions.")
    a = m.Assessment(id=uuid7(), subject_id=body["subject_id"], period_id=body["period_id"], name=body["name"],
                     kind=body["kind"], delivery=body["delivery"], weight_pct=body["weight_pct"], total_marks=body["total_marks"],
                     duration_min=body.get("duration_min"), pass_mark_pct=body.get("pass_mark_pct", 50),
                     ai_suggestions_enabled=bool(body.get("ai_suggestions_enabled", await params.get(session, "ai.suggestions_default"))),
                     config=body.get("config") or {}, exam_on=body.get("exam_on"), grade_scale_id=body.get("grade_scale_id"),
                     is_supplementary=bool(body.get("is_supplementary")), created_by=actor.id)
    session.add(a)
    await session.flush()
    session.add(m.Blueprint(id=uuid7(), assessment_id=a.id, tolerance_pct=await params.get(session, "paper.blueprint_tolerance_pct"),
                            exclusion_years=await params.get(session, "paper.exclusion_years"), created_by=actor.id))
    await audit.record(session, actor, "assessment.created", "assessment", a.id, detail={"weight_pct": str(a.weight_pct)})
    return a.id


async def _rules(session: AsyncSession, assessment_id: uuid.UUID) -> tuple[m.Blueprint, list[d.Rule]]:
    bp = (await session.execute(select(m.Blueprint).where(m.Blueprint.assessment_id == assessment_id))).scalar_one()
    rows = (await session.execute(select(m.BlueprintRule).where(m.BlueprintRule.blueprint_id == bp.id))).scalars().all()
    return bp, [d.Rule(r.dimension, r.value, Decimal(r.target_marks)) for r in rows]


async def set_blueprint(session: AsyncSession, actor: Principal, assessment_id: uuid.UUID, rules: list[dict[str, Any]],
                        tolerance_pct: Decimal | None, exclusion_years: int | None) -> dict[str, Any]:
    await authorize(actor, "assessment", "blueprint", assessment_id, await access.assessment(session, assessment_id))
    a = await session.get(m.Assessment, assessment_id)
    assert a is not None
    parsed = [d.Rule(r["dimension"], str(r["value"]), Decimal(str(r["target_marks"]))) for r in rules]
    problems = d.validate_blueprint(parsed, Decimal(a.total_marks))
    if problems:
        raise errors.validation_failed(problems[0], errors=[FieldError("rules", "OVER_TOTAL", p) for p in problems])
    bp, _ = await _rules(session, assessment_id)
    if tolerance_pct is not None:
        bp.tolerance_pct = tolerance_pct
    if exclusion_years is not None:
        bp.exclusion_years = exclusion_years
    await session.execute(text("DELETE FROM assess.blueprint_rule WHERE blueprint_id = :b"), {"b": bp.id})
    for r in parsed:
        session.add(m.BlueprintRule(id=uuid7(), blueprint_id=bp.id, dimension=r.dimension, value=r.value, target_marks=r.target,
                                    created_by=actor.id))
    await session.flush()
    await audit.record(session, actor, "blueprint.set", "assessment", assessment_id, detail={"rules": len(parsed)})
    paper = (await session.execute(select(m.Paper).where(m.Paper.assessment_id == assessment_id, m.Paper.form_code == "A"))).scalar()
    items = await _version_candidates(session, paper.current_version_id) if paper and paper.current_version_id else []
    cov = d.coverage(items, parsed, Decimal(a.total_marks), Decimal(bp.tolerance_pct))
    return {"coverage": cov.rows, "gaps": cov.gaps, "over": cov.over, "within_tolerance": cov.within_tolerance}


async def _pool(session: AsyncSession, subject_id: uuid.UUID) -> list[d.Candidate]:
    rows = (await session.execute(text(
        "SELECT v.id AS vid, q.id AS qid, q.topic, q.outcome_code, q.cognitive_level, q.item_type, v.marks, q.set_id, "
        "coalesce(q.set_position, 0) AS set_position, "
        "(SELECT max(extract(year FROM coalesce(a2.exam_on, pp.created_at::date)))::int FROM assess.paper_item pi "
        " JOIN assess.paper_version pv ON pv.id = pi.paper_version_id JOIN assess.paper pp ON pp.id = pv.paper_id "
        " JOIN assess.assessment a2 ON a2.id = pp.assessment_id WHERE pi.question_version_id IN "
        " (SELECT id FROM assess.question_version WHERE question_id = q.id) AND pp.status IN ('released', 'used', 'archived')) AS last_used "
        "FROM assess.question q JOIN assess.question_version v ON v.id = q.current_version_id "
        "JOIN assess.question_bank b ON b.id = q.bank_id WHERE b.subject_id = :s AND q.status IN ('approved', 'in_use')"),
        {"s": subject_id})).mappings().all()
    return [d.Candidate(str(r["vid"]), str(r["qid"]), r["topic"], r["outcome_code"], r["cognitive_level"], r["item_type"],
                        Decimal(r["marks"]), str(r["set_id"]) if r["set_id"] else None, r["set_position"], r["last_used"])
            for r in rows]


async def _version_candidates(session: AsyncSession, version_id: uuid.UUID) -> list[d.Candidate]:
    rows = (await session.execute(text(
        "SELECT v.id AS vid, q.id AS qid, q.topic, q.outcome_code, q.cognitive_level, q.item_type, pi.marks, pi.set_id "
        "FROM assess.paper_item pi JOIN assess.question_version v ON v.id = pi.question_version_id "
        "JOIN assess.question q ON q.id = v.question_id WHERE pi.paper_version_id = :pv ORDER BY pi.position"),
        {"pv": version_id})).mappings().all()
    return [d.Candidate(str(r["vid"]), str(r["qid"]), r["topic"], r["outcome_code"], r["cognitive_level"], r["item_type"],
                        Decimal(r["marks"]), str(r["set_id"]) if r["set_id"] else None) for r in rows]


async def _write_version(session: AsyncSession, actor: Principal, paper: m.Paper, items: list[dict[str, Any]],
                         instructions: str | None, tools: list[str], coverage: dict[str, Any] | None,
                         exceptions: list[str]) -> m.PaperVersion:
    nxt = (await session.execute(select(m.PaperVersion.version).where(m.PaperVersion.paper_id == paper.id)
                                 .order_by(m.PaperVersion.version.desc()).limit(1))).scalar() or 0
    if paper.current_version_id:
        prev = await session.get(m.PaperVersion, paper.current_version_id)
        if prev is not None:
            prev.superseded_at = utcnow()
    items = [{**it, "position": i + 1} for i, it in enumerate(items)]
    pv = m.PaperVersion(id=uuid7(), paper_id=paper.id, version=nxt + 1, content_hash=d.paper_hash(instructions, tools, items),
                        instructions_html=instructions, permitted_tools=tools, coverage=coverage, exceptions=exceptions,
                        created_by=actor.id)
    session.add(pv)
    await session.flush()
    for it in items:
        session.add(m.PaperItem(id=uuid7(), paper_version_id=pv.id, question_version_id=uuid.UUID(str(it["question_version_id"])),
                                position=it["position"], section=it.get("section"), marks=Decimal(str(it["marks"])),
                                shuffle_group=it.get("shuffle_group"), locked=bool(it.get("locked")),
                                set_id=uuid.UUID(str(it["set_id"])) if it.get("set_id") else None, created_by=actor.id))
    await session.flush()
    pv.memo_complete = await memo_complete(session, pv.id)
    paper.current_version_id = pv.id
    return pv


async def memo_complete(session: AsyncSession, version_id: uuid.UUID) -> bool:
    """FR-AP-BP-05: every item has a memorandum: an auto-marking key, or a memo text or rubric."""
    rows = (await session.execute(text(
        "SELECT q.item_type, v.key, v.explanation, v.rubric_id FROM assess.paper_item pi "
        "JOIN assess.question_version v ON v.id = pi.question_version_id JOIN assess.question q ON q.id = v.question_id "
        "WHERE pi.paper_version_id = :pv"), {"pv": version_id})).all()
    if not rows:
        return False
    for item_type, key, expl, rubric in rows:
        if is_auto_markable(item_type, key):
            continue
        if not (expl or "").strip() and rubric is None:
            return False
    return True


async def _paper_for_assembly(session: AsyncSession, actor: Principal, a: m.Assessment, form: str) -> m.Paper:
    paper = (await session.execute(select(m.Paper).where(m.Paper.assessment_id == a.id, m.Paper.form_code == form))).scalar()
    if paper is None:
        paper = m.Paper(id=uuid7(), assessment_id=a.id, form_code=form, status="draft", title=f"{a.name} (form {form})",
                        created_by=actor.id)
        session.add(paper)
        await session.flush()
        if a.status == "planned":
            a.status = "paper_in_progress"
    elif paper.status != "draft":
        raise errors.state_conflict("The paper is locked while it is in moderation or approved. Create a new version first.")
    return paper


async def assemble(session: AsyncSession, actor: Principal, assessment_id: uuid.UUID, form: str = "A", seed: int | None = None,
                   keep_locked: bool = True) -> dict[str, Any]:
    """FR-AP-BP-03: automatic assembly by blueprint with exclusions; result is a new draft version."""
    await authorize(actor, "assessment", "assemble", assessment_id, await access.assessment(session, assessment_id))
    a = await session.get(m.Assessment, assessment_id)
    assert a is not None
    bp, rules = await _rules(session, assessment_id)
    if not rules:
        raise errors.state_conflict("Define the blueprint before assembling a paper.")
    paper = await _paper_for_assembly(session, actor, a, form)
    locked: list[d.Candidate] = []
    if keep_locked and paper.current_version_id:
        locked_rows = (await session.execute(select(m.PaperItem).where(m.PaperItem.paper_version_id == paper.current_version_id,
                                                                       m.PaperItem.locked.is_(True)))).scalars().all()
        lock_ids = {str(r.question_version_id) for r in locked_rows}
        locked = [c for c in await _version_candidates(session, paper.current_version_id) if c.version_id in lock_ids]
    pool = await _pool(session, a.subject_id)
    if form != "A":
        other = (await session.execute(select(m.Paper).where(m.Paper.assessment_id == a.id, m.Paper.form_code == "A"))).scalar()
        if other and other.current_version_id:
            used = {c.question_id for c in await _version_candidates(session, other.current_version_id)}
            fresh = [c for c in pool if c.question_id not in used]
            pool = fresh if sum((c.marks for c in fresh), Decimal(0)) >= Decimal(a.total_marks) else pool
    year = (a.exam_on or utcnow().date()).year
    chosen, exceptions = d.assemble(pool, rules, Decimal(a.total_marks), Decimal(bp.tolerance_pct), int(bp.exclusion_years), year,
                                    seed if seed is not None else int(uuid7().int % 2**31), locked)
    cov = d.coverage(chosen, rules, Decimal(a.total_marks), Decimal(bp.tolerance_pct))
    lock_ids = {c.version_id for c in locked}
    items = [{"question_version_id": c.version_id, "marks": c.marks, "section": _section_for(c), "set_id": c.set_id,
              "locked": c.version_id in lock_ids} for c in _order_sections(chosen)]
    prev_tools = []
    prev_instr = None
    if paper.current_version_id:
        prev = await session.get(m.PaperVersion, paper.current_version_id)
        if prev is not None:
            prev_tools, prev_instr = list(prev.permitted_tools or []), prev.instructions_html
    pv = await _write_version(session, actor, paper, items, prev_instr or _default_instructions(a), prev_tools or
                              list((a.config or {}).get("permitted_tools", ["calculator_basic"])),
                              {"rows": cov.rows, "within_tolerance": cov.within_tolerance}, exceptions)
    await audit.record(session, actor, "paper.assembled", "paper", paper.id, detail={"version": pv.version, "items": len(items),
                                                                                     "exceptions": len(exceptions)})
    return {"paper_id": str(paper.id), "version": pv.version, "items": len(items), "coverage": cov.rows,
            "within_tolerance": cov.within_tolerance, "exceptions": exceptions, "total": float(cov.total)}


def _section_for(c: d.Candidate) -> str:
    return "Section A: Objective" if c.item_type in {"mcq_single", "mcq_multi", "true_false", "matching", "ordering",
                                                       "numeric", "fill_blank"} else "Section B: Written"


def _order_sections(items: list[d.Candidate]) -> list[d.Candidate]:
    return sorted(items, key=lambda c: (_section_for(c), c.set_id or "", c.set_position))


def _default_instructions(a: m.Assessment) -> str:
    return (f"<p>Answer all questions. This paper has a total of {Decimal(a.total_marks).normalize():f} marks and you have "
            f"{a.duration_min or 0} minutes.</p><p>Your answers are saved automatically. Flag a question to come back to it.</p>")


async def save_items(session: AsyncSession, actor: Principal, paper_id: uuid.UUID, items: list[dict[str, Any]],
                     instructions: str | None, tools: list[str] | None, expected_version: int | None) -> dict[str, Any]:
    """Manual edit (A-09): add, remove, replace, reorder, lock. Every save creates a version."""
    await authorize(actor, "paper", "edit", paper_id, await access.paper(session, paper_id))
    paper = await session.get(m.Paper, paper_id, with_for_update=True)
    assert paper is not None
    if paper.status != "draft":
        raise errors.state_conflict("The paper is locked while it is in moderation or approved.")
    if expected_version is not None and paper.row_version != expected_version:
        raise errors.precondition_failed("This paper changed since you opened it. Review the latest version and retry.")
    a = await session.get(m.Assessment, paper.assessment_id)
    assert a is not None
    vids = [uuid.UUID(str(i["question_version_id"])) for i in items]
    if len(set(vids)) != len(vids):
        raise errors.field_error("items", "DUPLICATE", "An item appears twice in the paper.")
    meta = {str(r[0]): r for r in (await session.execute(text(
        "SELECT v.id, v.marks, q.set_id, q.status, b.subject_id FROM assess.question_version v JOIN assess.question q ON q.id = v.question_id "
        "JOIN assess.question_bank b ON b.id = q.bank_id WHERE v.id = ANY(:ids)"), {"ids": vids})).all()}
    for v in vids:
        r = meta.get(str(v))
        if r is None or r[4] != a.subject_id:
            raise errors.field_error("items", "INVALID_ITEM", "Every item must come from this subject's bank.")
        if r[3] not in ("approved", "in_use"):
            raise errors.field_error("items", "NOT_APPROVED", "Only approved items can be placed in a paper.")
    norm = [{"question_version_id": str(i["question_version_id"]), "marks": i.get("marks") or meta[str(i["question_version_id"])][1],
             "section": i.get("section"), "locked": bool(i.get("locked")),
             "set_id": str(meta[str(i["question_version_id"])][2]) if meta[str(i["question_version_id"])][2] else None,
             "shuffle_group": i.get("shuffle_group")} for i in items]
    if not d.sets_adjacent(norm):
        raise errors.field_error("items", "SET_SPLIT", "Items from the same set must be next to each other.")
    bp, rules = await _rules(session, a.id)
    cands = [d.Candidate(str(x["question_version_id"]), "", "", None, "", "", Decimal(str(x["marks"]))) for x in norm]
    rows = (await session.execute(text(
        "SELECT v.id, q.topic, q.outcome_code, q.cognitive_level, q.item_type FROM assess.question_version v "
        "JOIN assess.question q ON q.id = v.question_id WHERE v.id = ANY(:ids)"), {"ids": vids})).all()
    info = {str(r[0]): r for r in rows}
    for c in cands:
        r = info[c.version_id]
        c.topic, c.outcome, c.cognitive_level, c.item_type = r[1], r[2], r[3], r[4]
    cov = d.coverage(cands, rules, Decimal(a.total_marks), Decimal(bp.tolerance_pct))
    prev = await session.get(m.PaperVersion, paper.current_version_id) if paper.current_version_id else None
    pv = await _write_version(session, actor, paper, norm, instructions if instructions is not None else (prev.instructions_html if prev else None),
                              tools if tools is not None else list(prev.permitted_tools or []) if prev else [],
                              {"rows": cov.rows, "within_tolerance": cov.within_tolerance}, cov.gaps + cov.over)
    await session.flush()
    await audit.record(session, actor, "paper.saved", "paper", paper.id, detail={"version": pv.version})
    return {"version": pv.version, "coverage": cov.rows, "within_tolerance": cov.within_tolerance, "total": float(cov.total),
            "row_version": paper.row_version}


async def submit_for_moderation(session: AsyncSession, actor: Principal, paper_id: uuid.UUID, tolerance_reason: str | None,
                                moderator_ids: list[uuid.UUID], external_ids: list[uuid.UUID]) -> dict[str, Any]:
    attrs = await access.paper(session, paper_id)
    await authorize(actor, "paper", "submit", paper_id, attrs)
    paper = await session.get(m.Paper, paper_id, with_for_update=True)
    assert paper is not None and paper.current_version_id is not None
    pv = await session.get(m.PaperVersion, paper.current_version_id)
    a = await session.get(m.Assessment, paper.assessment_id)
    assert pv is not None and a is not None
    problems: list[FieldError] = []
    if not await memo_complete(session, pv.id):
        problems.append(FieldError("memo", "MEMO_INCOMPLETE", "Every item needs a memorandum, key or rubric before moderation."))
    total = sum((Decimal(x) for x in (await session.execute(select(m.PaperItem.marks).where(
        m.PaperItem.paper_version_id == pv.id))).scalars()), Decimal(0))
    if total != Decimal(a.total_marks):
        problems.append(FieldError("items", "TOTAL_MISMATCH",
                                   f"The paper has {total.normalize():f} marks; the assessment needs {Decimal(a.total_marks).normalize():f}."))
    if not (pv.coverage or {}).get("within_tolerance") and not (tolerance_reason or "").strip():
        problems.append(FieldError("tolerance_reason", "BLUEPRINT_TOLERANCE",
                                   "The paper is outside the blueprint tolerance. Give a reason to submit it anyway."))
    if problems:
        raise errors.validation_failed(f"{len(problems)} things need attention before moderation", errors=problems)
    subject = await access.subject(session, a.subject_id)
    if not moderator_ids:
        moderator_ids = list((await session.execute(text(
            "SELECT id FROM core.staff WHERE active AND 'moderator' = ANY(roles) AND :s = ANY(subject_ids) AND id <> :me "
            "ORDER BY full_name LIMIT 1"), {"s": a.subject_id, "me": actor.id})).scalars())
    if not moderator_ids:
        raise errors.conflict("No internal moderator is assigned to this subject. Ask the head of department to assign one.")
    if actor.id in moderator_ids or actor.id in external_ids:
        raise errors.field_error("moderator_ids", "SELF_MODERATION", "You cannot moderate your own paper.")
    if subject["requires_external_moderation"] and not external_ids:
        external_ids = list((await session.execute(text(
            "SELECT id FROM core.staff WHERE active AND 'external_moderator' = ANY(roles) AND :s = ANY(subject_ids) "
            "AND (access_expires_at IS NULL OR access_expires_at > now()) ORDER BY full_name LIMIT 1"), {"s": a.subject_id})).scalars())
        if not external_ids:
            raise errors.conflict("This subject needs external moderation, but no external moderator is assigned.")
    paper.status = d.PAPER.next(paper.status, "submit")
    paper.tolerance_reason = tolerance_reason
    seed = int(uuid7().int % 2**31)
    due = (utcnow() + timedelta(days=7)).date()
    for mid in moderator_ids:
        session.add(m.ModerationReview(id=uuid7(), target_type="paper_version", target_id=pv.id, moderator_id=mid,
                                       is_external=False, checklist_code="paper", due_on=due, seed=seed, created_by=actor.id))
        await notify.send(session, person_id=mid, person_kind="staff", template_id="assess.moderation_assigned",
                          params={"paper": paper.title}, dedupe_key=f"mod:{pv.id}:{mid}", link=f"/papers/{paper.id}/review")
    for eid in external_ids:
        session.add(m.ModerationReview(id=uuid7(), target_type="paper_version", target_id=pv.id, moderator_id=eid,
                                       is_external=True, checklist_code="paper", due_on=due, seed=seed, created_by=actor.id))
        await notify.send(session, person_id=eid, person_kind="staff", template_id="assess.moderation_assigned",
                          params={"paper": paper.title}, dedupe_key=f"mod:{pv.id}:{eid}", link=f"/papers/{paper.id}/review")
    session.add(m.PaperApproval(id=uuid7(), paper_version_id=pv.id, stage="author", decided_by=actor.id, decision="submitted",
                                content_hash=pv.content_hash, comment=tolerance_reason))
    await audit.record(session, actor, "paper.submitted", "paper", paper.id, detail={"version": pv.version})
    return {"status": paper.status, "reviews": len(moderator_ids) + len(external_ids)}


async def record_review(session: AsyncSession, actor: Principal, review_id: uuid.UUID, body: dict[str, Any]) -> dict[str, Any]:
    """FR-AP-MD-01: a review cannot be completed with unanswered mandatory checks."""
    rv = await session.get(m.ModerationReview, review_id, with_for_update=True)
    if rv is None or rv.target_type != "paper_version":
        raise errors.not_found("We could not find that moderation task.")
    if rv.moderator_id != actor.id:
        raise errors.forbidden("This moderation task is assigned to someone else.")
    if rv.status == "completed":
        raise errors.state_conflict("This review is already completed.")
    pv = await session.get(m.PaperVersion, rv.target_id)
    assert pv is not None
    paper = await session.get(m.Paper, pv.paper_id, with_for_update=True)
    assert paper is not None
    await authorize(actor, "paper", "moderate", paper.id, await access.paper(session, paper.id))
    if paper.current_version_id != pv.id or paper.status != "in_moderation":
        raise errors.state_conflict("The paper changed since this review was assigned.")
    checklist = await params.get(session, "moderation.paper_checklist")
    answers = {a["check_code"]: a for a in body.get("answers", [])}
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
        await audit.record(session, actor, "moderation.saved", "moderation_review", rv.id)
        return {"status": rv.status}
    unanswered = [c["label"] for c in checklist if c.get("mandatory") and answers.get(c["code"], {}).get("answer") not in ("yes", "no", "na")]
    if unanswered:
        raise errors.validation_failed("Answer every mandatory check before completing the review",
                                       errors=[FieldError("answers", "REQUIRED", u) for u in unanswered])
    if decision != "approved" and not (body.get("summary") or "").strip():
        raise errors.field_error("summary", "REQUIRED", "Explain what needs to change.")
    rv.status, rv.decision, rv.completed_at = "completed", decision, utcnow()
    stage = "external" if rv.is_external else "moderator"
    session.add(m.PaperApproval(id=uuid7(), paper_version_id=pv.id, stage=stage, decided_by=actor.id,
                                decision="approved" if decision == "approved" else "changes_required",
                                content_hash=pv.content_hash, comment=body.get("summary")))
    if decision != "approved":
        paper.status = d.PAPER.next(paper.status, "changes_required")
        await session.execute(text("UPDATE assess.moderation_review SET status = 'completed', completed_at = now() "
                                   "WHERE target_id = :pv AND status <> 'completed'"), {"pv": pv.id})
        await notify.send(session, person_id=pv.created_by or actor.id, person_kind="staff",
                          template_id="assess.paper_changes_required", params={"paper": paper.title},
                          dedupe_key=f"changes:{pv.id}:{rv.id}", link=f"/papers/{paper.id}")
    else:
        open_reviews = (await session.execute(text(
            "SELECT count(*) FROM assess.moderation_review WHERE target_id = :pv AND (status <> 'completed' OR decision <> 'approved')"),
            {"pv": pv.id})).scalar()
        if open_reviews == 0:
            paper.status = d.PAPER.next(paper.status, "moderators_approve")
    await audit.record(session, actor, f"moderation.{decision}", "paper", paper.id, detail={"review_id": str(rv.id)},
                       reason=body.get("summary"))
    return {"status": rv.status, "paper_status": paper.status}


async def hod_decide(session: AsyncSession, actor: Principal, paper_id: uuid.UUID, decision: str, comment: str | None,
                     content_hash_hex: str | None) -> dict[str, Any]:
    await authorize(actor, "paper", "hod_approve", paper_id, await access.paper(session, paper_id))
    paper = await session.get(m.Paper, paper_id, with_for_update=True)
    assert paper is not None and paper.current_version_id is not None
    pv = await session.get(m.PaperVersion, paper.current_version_id)
    assert pv is not None
    if content_hash_hex and bytes(pv.content_hash).hex() != content_hash_hex:
        raise errors.precondition_failed("The paper changed since you reviewed it. Review the latest version.")
    if pv.created_by == actor.id:
        raise errors.forbidden("The head of department approval must come from someone other than the author.")
    if decision == "approved":
        paper.status = d.PAPER.next(paper.status, "hod_approve")
        pv.approved_by, pv.approved_at = actor.id, utcnow()
    else:
        if not (comment or "").strip():
            raise errors.field_error("comment", "REQUIRED", "Explain what needs to change.")
        paper.status = d.PAPER.next(paper.status, "changes_required")
    session.add(m.PaperApproval(id=uuid7(), paper_version_id=pv.id, stage="hod", decided_by=actor.id,
                                decision="approved" if decision == "approved" else "changes_required",
                                content_hash=pv.content_hash, comment=comment))
    await audit.record(session, actor, f"paper.hod_{decision}", "paper", paper.id,
                       detail={"version": pv.version, "hash": bytes(pv.content_hash).hex()[:16]}, reason=comment)
    return {"status": paper.status}


async def new_version(session: AsyncSession, actor: Principal, paper_id: uuid.UUID, reason: str) -> dict[str, Any]:
    """FR-AP-BP-06: an approved paper is read-only; changes need a new version and a new approval."""
    await authorize(actor, "paper", "edit", paper_id, await access.paper(session, paper_id))
    paper = await session.get(m.Paper, paper_id, with_for_update=True)
    assert paper is not None and paper.current_version_id is not None
    old = await session.get(m.PaperVersion, paper.current_version_id)
    assert old is not None
    items = (await session.execute(select(m.PaperItem).where(m.PaperItem.paper_version_id == old.id)
                                   .order_by(m.PaperItem.position))).scalars().all()
    paper.status = d.PAPER.next(paper.status, "new_version")
    pv = await _write_version(session, actor, paper, [
        {"question_version_id": str(i.question_version_id), "marks": i.marks, "section": i.section, "locked": i.locked,
         "set_id": str(i.set_id) if i.set_id else None, "shuffle_group": i.shuffle_group} for i in items],
        old.instructions_html, list(old.permitted_tools or []), old.coverage, list(old.exceptions or []))
    await audit.record(session, actor, "paper.new_version", "paper", paper.id, detail={"version": pv.version}, reason=reason)
    return {"version": pv.version, "status": paper.status}


async def paper_content(session: AsyncSession, version_id: uuid.UUID, include_keys: bool) -> list[dict[str, Any]]:
    rows = (await session.execute(text(
        "SELECT pi.id, pi.position, pi.section, pi.marks, pi.locked, pi.set_id, pi.shuffle_group, v.id AS version_id, "
        "v.version, v.stem_html, v.key, v.explanation, v.rubric_id, v.shuffle_options, v.media, v.time_est_sec, q.id AS question_id, "
        "q.item_type, q.topic, q.outcome_code, q.cognitive_level, q.status AS item_status, qs.title AS set_title, "
        "qs.stimulus_html AS set_stimulus FROM assess.paper_item pi JOIN assess.question_version v ON v.id = pi.question_version_id "
        "JOIN assess.question q ON q.id = v.question_id LEFT JOIN assess.question_set qs ON qs.id = pi.set_id "
        "WHERE pi.paper_version_id = :pv ORDER BY pi.position"), {"pv": version_id})).mappings().all()
    vids = [r["version_id"] for r in rows]
    opts = (await session.execute(select(m.QuestionOption).where(m.QuestionOption.version_id.in_(vids))
                                  .order_by(m.QuestionOption.position))).scalars().all() if vids else []
    by_v: dict[uuid.UUID, list[dict[str, Any]]] = {}
    for o in opts:
        od = {"label": o.label, "body_html": o.body_html, "position": o.position, "fixed_position": o.fixed_position}
        if include_keys:
            od["is_correct"] = o.is_correct
        by_v.setdefault(o.version_id, []).append(od)
    out = []
    for r in rows:
        item = {k: r[k] for k in ("id", "position", "section", "marks", "locked", "set_id", "shuffle_group", "version_id", "version",
                                  "stem_html", "shuffle_options", "media", "time_est_sec", "question_id", "item_type", "topic",
                                  "outcome_code", "cognitive_level", "item_status", "set_title", "set_stimulus")}
        item["options"] = by_v.get(r["version_id"], [])
        if r["item_type"] == "matching":
            pairs = (r["key"] or {}).get("pairs") or []
            # Present the left column in order and the right column sorted, without revealing the pairing.
            item["matching"] = {"left": [p[0] for p in pairs], "right": sorted(p[1] for p in pairs)}
        if r["item_type"] == "fill_blank":
            item["blanks"] = len((r["key"] or {}).get("blanks") or [])
        if r["item_type"] == "numeric":
            k = r["key"] or {}
            item["units"] = k.get("units") or ([k["unit"]] if k.get("unit") else [])
        if include_keys:
            item["key"], item["explanation"], item["rubric_id"] = r["key"], r["explanation"], r["rubric_id"]
            item["auto_markable"] = is_auto_markable(r["item_type"], r["key"])
        out.append(item)
    return out


async def export_pdf(session: AsyncSession, actor: Principal, paper_id: uuid.UUID, variant: str) -> tuple[bytes, str]:
    """FR-AP-BP-07/08/09: watermarked print, large print and memorandum exports, each logged."""
    attrs = await access.paper(session, paper_id)
    await authorize(actor, "paper", "export", paper_id, attrs)
    paper = await session.get(m.Paper, paper_id)
    assert paper is not None and paper.current_version_id is not None
    if actor.has("exam_officer") and not actor.has("lecturer", "hod", "moderator") and variant != "print":
        await _require_break_glass(session, actor, paper_id)
    pv = await session.get(m.PaperVersion, paper.current_version_id)
    a = await session.get(m.Assessment, paper.assessment_id)
    assert pv is not None and a is not None
    subject = await access.subject(session, a.subject_id)
    items = await paper_content(session, pv.id, include_keys=variant == "memo")
    now = utcnow()
    watermark = f"CONFIDENTIAL · {actor.display_name} · {now:%Y/%m/%d %H:%M} UTC · v{pv.version}"
    ref = f"AP-{str(paper.id)[:8].upper()}-V{pv.version}"
    pdf = documents.render_pdf("paper.html", paper=paper, version=pv, assessment=a, subject=subject, items=items,
                               variant=variant, watermark=watermark, reference=ref, plain=plain_text,
                               generated_at=now)
    await audit.record(session, actor, "paper.exported", "paper", paper.id,
                       detail={"variant": variant, "version": pv.version, "watermark": watermark})
    return pdf, f"{subject['code']}-{a.name}-{variant}-v{pv.version}.pdf".replace(" ", "_")


async def _require_break_glass(session: AsyncSession, actor: Principal, paper_id: uuid.UUID) -> None:
    ok = (await session.execute(text(
        "SELECT count(*) FROM assess.paper_approval pa JOIN assess.paper_version pv ON pv.id = pa.paper_version_id "
        "WHERE pv.paper_id = :p AND pa.stage = 'break_glass' AND pa.decision = 'approved' "
        "AND pa.comment LIKE :who AND pa.decided_at > now() - interval '60 minutes'"),
        {"p": paper_id, "who": f"%requested_by={actor.id}%"})).scalar()
    if not ok:
        raise errors.forbidden("Exam officers see paper content only through the break-glass procedure.")


async def break_glass_request(session: AsyncSession, actor: Principal, paper_id: uuid.UUID, reason: str) -> uuid.UUID:
    """FR-AP-AD-03: emergency retrieval needs dual approval; each use alerts the head of department."""
    await authorize(actor, "paper", "break_glass", paper_id, await access.paper(session, paper_id))
    paper = await session.get(m.Paper, paper_id)
    assert paper is not None and paper.current_version_id is not None
    pv = await session.get(m.PaperVersion, paper.current_version_id)
    assert pv is not None
    pa = m.PaperApproval(id=uuid7(), paper_version_id=pv.id, stage="break_glass", decided_by=actor.id, decision="requested",
                         content_hash=pv.content_hash, comment=f"{reason} | requested_by={actor.id}")
    session.add(pa)
    attrs = await access.paper(session, paper_id)
    hods = (await session.execute(text("SELECT id FROM core.staff WHERE active AND 'hod' = ANY(roles) AND department = :d"),
                                  {"d": attrs["department"]})).scalars().all()
    for h in hods:
        await notify.send(session, person_id=h, person_kind="staff", template_id="assess.break_glass", priority="urgent",
                          params={"paper": paper.title, "actor": actor.display_name}, dedupe_key=f"bg:{pa.id}:{h}",
                          link=f"/papers/{paper.id}")
    await audit.record(session, actor, "paper.break_glass_requested", "paper", paper_id, reason=reason)
    return pa.id


async def break_glass_approve(session: AsyncSession, actor: Principal, paper_id: uuid.UUID, approval_id: uuid.UUID) -> None:
    await authorize(actor, "paper", "hod_approve", paper_id, await access.paper(session, paper_id))
    req = await session.get(m.PaperApproval, approval_id)
    if req is None or req.stage != "break_glass" or req.decision != "requested":
        raise errors.not_found("We could not find that break-glass request.")
    if req.decided_by == actor.id:
        raise errors.forbidden("Break-glass access needs a second person to approve it.")
    session.add(m.PaperApproval(id=uuid7(), paper_version_id=req.paper_version_id, stage="break_glass", decided_by=actor.id,
                                decision="approved", content_hash=req.content_hash, comment=req.comment))
    await audit.record(session, actor, "paper.break_glass_approved", "paper", paper_id)
