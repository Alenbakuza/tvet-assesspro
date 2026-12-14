"""Item bank use cases (FR-AP-QB-01..10). One handler per use case; the caller owns the transaction."""
from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from assess.integrations import notify
from assess.integrations.ai_gateway import get_gateway
from assess.modules.items import domain as d
from assess.shared import access, audit, errors, params
from assess.shared import models as m
from assess.shared.auth import Principal
from assess.shared.authz import authorize
from assess.shared.clock import utcnow
from assess.shared.errors import FieldError
from assess.shared.ids import uuid7


async def bank_for_subject(session: AsyncSession, subject_id: uuid.UUID, owner: Principal) -> uuid.UUID:
    bank = (await session.execute(select(m.QuestionBank.id).where(m.QuestionBank.subject_id == subject_id)
                                  .order_by(m.QuestionBank.created_at).limit(1))).scalar()
    if bank:
        return bank
    s = await access.subject(session, subject_id)
    qb = m.QuestionBank(id=uuid7(), subject_id=subject_id, name=f"{s['code']} item bank", owner_id=owner.id,
                        visibility="department", created_by=owner.id)
    session.add(qb)
    await session.flush()
    return qb.id


def _draft_from(body: dict[str, Any]) -> d.ItemDraft:
    return d.ItemDraft(
        item_type=body["item_type"], topic=body.get("topic") or "", outcome_code=body.get("outcome_code"),
        cognitive_level=body["cognitive_level"], stem_html=d.sanitise_html(body.get("stem_html") or ""),
        marks=Decimal(str(body["marks"])), difficulty_est=Decimal(str(body["difficulty_est"])) if body.get("difficulty_est") is not None else None,
        time_est_sec=body.get("time_est_sec"), language=body.get("language") or "en", keywords=list(body.get("keywords") or []),
        key=body.get("key"), options=list(body.get("options") or []), explanation=body.get("explanation"),
        rubric_id=str(body["rubric_id"]) if body.get("rubric_id") else None)


async def _write_version(session: AsyncSession, actor: Principal, question: m.Question, draft: d.ItemDraft, version_no: int,
                         provenance: str = "human", ai_meta: dict[str, Any] | None = None) -> m.QuestionVersion:
    for opt in draft.options:
        opt["body_html"] = d.sanitise_html(str(opt.get("body_html", "")))
    payload = {"stem": draft.stem_html, "marks": str(draft.marks), "key": draft.key, "options": draft.options,
               "explanation": draft.explanation, "type": draft.item_type}
    v = m.QuestionVersion(
        id=uuid7(), question_id=question.id, version=version_no, stem_html=draft.stem_html, marks=draft.marks,
        difficulty_est=draft.difficulty_est, time_est_sec=draft.time_est_sec, language=draft.language, key=draft.key,
        explanation=draft.explanation, provenance=provenance, content_hash=d.content_hash(payload),
        rubric_id=uuid.UUID(draft.rubric_id) if draft.rubric_id else None, keywords=draft.keywords,
        plain_text=d.plain_text(draft.stem_html), ai_meta=ai_meta, created_by=actor.id,
        shuffle_options=bool((draft.key or {}).get("shuffle_options", True)))
    session.add(v)
    await session.flush()
    for i, o in enumerate(draft.options):
        session.add(m.QuestionOption(id=uuid7(), version_id=v.id, position=i + 1, label=o.get("label") or chr(65 + i),
                                     body_html=o["body_html"], is_correct=bool(o.get("is_correct")), feedback=o.get("feedback"),
                                     fixed_position=bool(o.get("fixed_position")), created_by=actor.id))
    return v


async def create_item(session: AsyncSession, actor: Principal, body: dict[str, Any], provenance: str = "human",
                      ai_meta: dict[str, Any] | None = None) -> uuid.UUID:
    subject_id = uuid.UUID(str(body["subject_id"]))
    attrs = await access.subject(session, subject_id)
    await authorize(actor, "item", "create", "new", attrs)
    if body["item_type"] not in d.ITEM_TYPES:
        raise errors.field_error("item_type", "INVALID", "Choose a supported item type.")
    draft = _draft_from(body)
    bank_id = await bank_for_subject(session, subject_id, actor)
    q = m.Question(id=uuid7(), bank_id=bank_id, item_type=draft.item_type, topic=draft.topic or "Unassigned",
                   outcome_code=draft.outcome_code, cognitive_level=draft.cognitive_level, status="draft",
                   set_id=uuid.UUID(str(body["set_id"])) if body.get("set_id") else None, set_position=body.get("set_position"),
                   author_id=actor.id, created_by=actor.id)
    session.add(q)
    await session.flush()
    v = await _write_version(session, actor, q, draft, 1, provenance, ai_meta)
    q.current_version_id = v.id
    for tag in body.get("tags") or []:
        session.add(m.QuestionTag(id=uuid7(), question_id=q.id, tag=str(tag)[:40]))
    await audit.record(session, actor, "item.created", "item", q.id, detail={"type": q.item_type, "provenance": provenance})
    return q.id


async def update_item(session: AsyncSession, actor: Principal, question_id: uuid.UUID, body: dict[str, Any],
                      expected_version: int | None) -> dict[str, Any]:
    q = await session.get(m.Question, question_id)
    if q is None:
        raise errors.not_found("We could not find that item.")
    await authorize(actor, "item", "update", question_id, await access.item(session, question_id))
    if expected_version is not None and q.row_version != expected_version:
        raise errors.precondition_failed("This item changed since you opened it. Review the latest version and retry.")
    if q.status == "in_review":
        raise errors.state_conflict("The item is in review. Ask the reviewer to request changes before editing.")
    cur = await session.get(m.QuestionVersion, q.current_version_id)
    assert cur is not None
    draft = _draft_from({**body, "item_type": q.item_type})
    new_version = False
    if q.status in d.FROZEN or cur.approved_at is not None:
        # BR-AP-01 / FR-AP-QB-04: a used or approved item is never edited; edits create version n+1.
        nxt = (await session.execute(select(m.QuestionVersion.version).where(m.QuestionVersion.question_id == q.id)
                                     .order_by(m.QuestionVersion.version.desc()).limit(1))).scalar() or 0
        v = await _write_version(session, actor, q, draft, nxt + 1)
        q.current_version_id = v.id
        q.status = "draft"
        q.review_flag = None
        new_version = True
    else:
        await session.execute(text("DELETE FROM assess.question_option WHERE version_id = :v"), {"v": cur.id})
        await session.flush()
        for opt in draft.options:
            opt["body_html"] = d.sanitise_html(str(opt.get("body_html", "")))
        payload = {"stem": draft.stem_html, "marks": str(draft.marks), "key": draft.key, "options": draft.options,
                   "explanation": draft.explanation, "type": draft.item_type}
        cur.stem_html, cur.marks, cur.difficulty_est = draft.stem_html, draft.marks, draft.difficulty_est
        cur.time_est_sec, cur.language, cur.key, cur.explanation = draft.time_est_sec, draft.language, draft.key, draft.explanation
        cur.rubric_id = uuid.UUID(draft.rubric_id) if draft.rubric_id else None
        cur.keywords, cur.plain_text, cur.content_hash = draft.keywords, d.plain_text(draft.stem_html), d.content_hash(payload)
        cur.updated_by = actor.id
        if cur.provenance == "ai_draft":
            cur.provenance = "ai_assisted"  # edited by a person (FR-AP-QB-08)
        for i, o in enumerate(draft.options):
            session.add(m.QuestionOption(id=uuid7(), version_id=cur.id, position=i + 1, label=o.get("label") or chr(65 + i),
                                         body_html=o["body_html"], is_correct=bool(o.get("is_correct")),
                                         feedback=o.get("feedback"), fixed_position=bool(o.get("fixed_position"))))
    q.topic, q.outcome_code, q.cognitive_level = draft.topic or q.topic, draft.outcome_code, draft.cognitive_level
    if "set_id" in body:
        q.set_id = uuid.UUID(str(body["set_id"])) if body.get("set_id") else None
        q.set_position = body.get("set_position")
    q.updated_by = actor.id
    if "tags" in body:
        await session.execute(text("DELETE FROM assess.question_tag WHERE question_id = :q"), {"q": q.id})
        for tag in sorted({str(t)[:40] for t in body.get("tags") or []}):
            session.add(m.QuestionTag(id=uuid7(), question_id=q.id, tag=tag))
    await session.flush()
    await audit.record(session, actor, "item.version_created" if new_version else "item.updated", "item", q.id,
                       detail={"version_id": str(q.current_version_id)})
    return {"id": str(q.id), "new_version": new_version, "row_version": q.row_version}


async def _current_draft(session: AsyncSession, q: m.Question) -> tuple[m.QuestionVersion, d.ItemDraft]:
    v = await session.get(m.QuestionVersion, q.current_version_id)
    assert v is not None
    opts = (await session.execute(select(m.QuestionOption).where(m.QuestionOption.version_id == v.id)
                                  .order_by(m.QuestionOption.position))).scalars().all()
    draft = d.ItemDraft(q.item_type, q.topic, q.outcome_code, q.cognitive_level, v.stem_html, v.marks, v.difficulty_est,
                        v.time_est_sec, v.language, list(v.keywords or []), v.key,
                        [{"label": o.label, "body_html": o.body_html, "is_correct": o.is_correct} for o in opts],
                        v.explanation, str(v.rubric_id) if v.rubric_id else None)
    return v, draft


async def submit_item(session: AsyncSession, actor: Principal, question_id: uuid.UUID) -> None:
    q = await session.get(m.Question, question_id, with_for_update=True)
    if q is None:
        raise errors.not_found("We could not find that item.")
    await authorize(actor, "item", "submit", question_id, await access.item(session, question_id))
    _, draft = await _current_draft(session, q)
    missing = d.missing_metadata(draft)
    if missing:
        raise errors.validation_failed(f"{len(missing)} things need attention before review",
                                       errors=[FieldError(f, "REQUIRED", msg) for f, msg in missing])
    q.status = d.ITEM.next(q.status, "submit")
    q.updated_by = actor.id
    await audit.record(session, actor, "item.submitted", "item", q.id)
    # Notify moderators of the subject.
    attrs = await access.item(session, question_id)
    mods = (await session.execute(text(
        "SELECT id FROM core.staff WHERE active AND 'moderator' = ANY(roles) AND CAST(:s AS uuid) = ANY(subject_ids)"),
        {"s": attrs["subject_id"]})).scalars().all()
    for mid in mods:
        await notify.send(session, person_id=mid, person_kind="staff", template_id="assess.item_review",
                          params={"topic": q.topic}, dedupe_key=f"item-review:{q.id}:{q.current_version_id}:{mid}",
                          link=f"/items/{q.id}")


async def review_item(session: AsyncSession, actor: Principal, question_id: uuid.UUID, decision: str, comment: str | None,
                      confirm_ai: bool = False) -> str:
    q = await session.get(m.Question, question_id, with_for_update=True)
    if q is None:
        raise errors.not_found("We could not find that item.")
    attrs = await access.item(session, question_id)
    await authorize(actor, "item", "approve" if decision == "approved" else "review", question_id, attrs)
    v, draft = await _current_draft(session, q)
    stage = "moderator" if actor.has("moderator", "hod") else "peer"
    if decision == "changes_requested":
        if not (comment or "").strip():
            raise errors.field_error("comment", "REQUIRED", "Say what needs to change.")
        q.status = d.ITEM.next(q.status, "request_changes")
    elif decision == "approved":
        if str(q.author_id) == str(actor.id):
            raise errors.forbidden("The approver must be a different person from the author.")
        missing = d.missing_metadata(draft)
        if missing:
            raise errors.validation_failed("The item cannot be approved with missing metadata",
                                           errors=[FieldError(f, "REQUIRED", msg) for f, msg in missing])
        if v.provenance == "ai_draft" and v.ai_confirmed_by is None and not confirm_ai:
            raise errors.conflict("This item was drafted by AI and has not been edited. Edit it, or confirm that you "
                                  "reviewed the AI draft.", action="confirm_ai")
        if v.provenance == "ai_draft" and confirm_ai:
            v.ai_confirmed_by = actor.id
        q.status = d.ITEM.next(q.status, "approve")
        v.approved_by, v.approved_at = actor.id, utcnow()
    session.add(m.ItemReview(id=uuid7(), question_id=q.id, version_id=v.id, reviewer_id=actor.id, stage=stage,
                             decision=decision, comment=comment))
    q.reviewer_id = actor.id
    await audit.record(session, actor, f"item.review.{decision}", "item", q.id, reason=comment)
    return q.status


async def retire_item(session: AsyncSession, actor: Principal, question_id: uuid.UUID, reason: str) -> None:
    q = await session.get(m.Question, question_id, with_for_update=True)
    if q is None:
        raise errors.not_found("We could not find that item.")
    await authorize(actor, "item", "retire", question_id, await access.item(session, question_id))
    action = "withdraw" if q.status in ("approved", "draft") else "supersede"
    q.status = d.ITEM.next(q.status, action)
    await audit.record(session, actor, "item.retired", "item", q.id, reason=reason)


async def similar_items(session: AsyncSession, subject_id: uuid.UUID, textv: str, exclude: uuid.UUID | None = None) -> list[dict[str, Any]]:
    """FR-AP-QB-07: similar existing items (trigram similarity) to warn about duplicates while authoring."""
    threshold = float(await params.get(session, "item.duplicate_threshold"))
    plain = d.plain_text(textv)
    if len(plain) < 12:
        return []
    rows = (await session.execute(text(
        "SELECT q.id, q.topic, q.status, v.plain_text, similarity(v.plain_text, :t) AS score "
        "FROM assess.question q JOIN assess.question_version v ON v.id = q.current_version_id "
        "JOIN assess.question_bank b ON b.id = q.bank_id WHERE b.subject_id = :s AND q.status <> 'retired' "
        "AND (CAST(:ex AS uuid) IS NULL OR q.id <> CAST(:ex AS uuid)) AND v.plain_text % :t "
        "ORDER BY score DESC LIMIT 5"), {"t": plain, "s": subject_id, "ex": exclude})).mappings().all()
    return [{"id": str(r["id"]), "topic": r["topic"], "status": r["status"], "excerpt": r["plain_text"][:140],
             "score": round(float(r["score"]), 2), "warning": d.similarity_warning(float(r["score"]), threshold)}
            for r in rows]


async def ai_draft(session: AsyncSession, actor: Principal, body: dict[str, Any]) -> list[str]:
    """FR-AP-QB-08: drafts from an outcome and approved source text; always draft status with provenance."""
    subject_id = uuid.UUID(str(body["subject_id"]))
    await authorize(actor, "item", "ai_draft", "new", await access.subject(session, subject_id))
    drafts, meta = await get_gateway().draft_items(body["outcome_code"], body["source_text"], body["item_type"],
                                                    int(body.get("count", 3)))
    ids = []
    for dr in drafts:
        payload = {
            "subject_id": subject_id, "item_type": dr.item_type, "topic": body.get("topic") or "AI drafts",
            "outcome_code": body["outcome_code"], "cognitive_level": dr.cognitive_level, "stem_html": dr.stem,
            "marks": body.get("marks", 2), "difficulty_est": None, "time_est_sec": None, "language": "en",
            "keywords": [], "key": dr.key or None, "options": dr.options, "explanation": dr.rationale,
        }
        ids.append(str(await create_item(session, actor, payload, provenance="ai_draft",
                                         ai_meta={**meta, "rationale": dr.rationale, "requested_by": str(actor.id)})))
    await audit.record(session, actor, "item.ai_drafted", "item", "batch",
                       detail={"count": len(ids), "prompt": meta.get("prompt"), "model": meta.get("model")})
    return ids
