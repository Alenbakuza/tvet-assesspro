"""Item and test statistics (FR-AP-AN-01, QB-09) and the overview dashboards (FR-AP-AN-02)."""
from __future__ import annotations

import json
import uuid
from collections import Counter, defaultdict
from decimal import Decimal
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from assess.modules.analytics import domain as d
from assess.modules.marking.service import script_scores
from assess.modules.results.domain import percentage
from assess.shared import params


async def assessment_stats(session: AsyncSession, assessment_id: uuid.UUID, persist: bool = False) -> dict[str, Any]:
    a = (await session.execute(text(
        "SELECT a.id, a.name, a.total_marks, a.pass_mark_pct, sj.code, sj.name AS subject FROM assess.assessment a "
        "JOIN core.subject sj ON sj.id = a.subject_id WHERE a.id = :a"), {"a": assessment_id})).mappings().one()
    attempts = list((await session.execute(text(
        "SELECT at.id FROM assess.attempt at JOIN assess.session_candidate sc ON sc.id = at.session_candidate_id "
        "JOIN assess.exam_session es ON es.id = sc.session_id WHERE es.assessment_id = :a AND NOT es.is_practice "
        "AND at.status IN ('submitted', 'marked')"), {"a": assessment_id})).scalars())
    items = (await session.execute(text(
        "SELECT DISTINCT ON (pi.id) pi.id, pi.position, pi.marks, pi.question_version_id, q.id AS question_id, q.item_type, q.topic, "
        "q.cognitive_level, left(v.plain_text, 140) AS stem FROM assess.paper_item pi "
        "JOIN assess.exam_session es ON es.paper_version_id = pi.paper_version_id JOIN assess.question_version v ON v.id = pi.question_version_id "
        "JOIN assess.question q ON q.id = v.question_id WHERE es.assessment_id = :a ORDER BY pi.id"), {"a": assessment_id})).mappings().all()
    items = sorted(items, key=lambda r: r["position"])
    min_n = int(await params.get(session, "reports.min_group_size"))
    threshold = float(await params.get(session, "item.min_discrimination"))
    scores = await script_scores(session, attempts) if attempts else {}
    responses: dict[uuid.UUID, dict[uuid.UUID, Any]] = defaultdict(dict)
    timing: dict[uuid.UUID, list[int]] = defaultdict(list)
    for att, pid, ans, secs in (await session.execute(text(
            "SELECT attempt_id, paper_item_id, answer, time_spent_sec FROM assess.response WHERE attempt_id = ANY(:ids)"),
            {"ids": attempts})).all():
        responses[att][pid] = ans
        if secs:
            timing[pid].append(int(secs))
    totals = {a_: float(s["total"]) for a_, s in scores.items()}
    matrix = [[float(scores[a_]["items"].get(it["id"]) or 0) for it in items] for a_ in attempts]
    out_items = []
    uses = {r[0]: r[1] for r in (await session.execute(text(
        "SELECT q.id, count(DISTINCT es.id) FROM assess.question q JOIN assess.question_version v ON v.question_id = q.id "
        "JOIN assess.paper_item pi ON pi.question_version_id = v.id JOIN assess.exam_session es ON es.paper_version_id = pi.paper_version_id "
        "WHERE es.status = 'closed' AND q.id = ANY(:q) GROUP BY q.id"), {"q": [it["question_id"] for it in items]})).all()}
    for j, it in enumerate(items):
        col = [row[j] for row in matrix]
        rest = [totals[a_] - col[i] for i, a_ in enumerate(attempts)]
        omitted = sum(1 for a_ in attempts if responses[a_].get(it["id"]) in (None, {}, []))
        dist: Counter[str] = Counter()
        if it["item_type"] in ("mcq_single", "mcq_multi", "true_false"):
            for a_ in attempts:
                ans = responses[a_].get(it["id"]) or {}
                for lab in (ans.get("selected") or []) if isinstance(ans, dict) else []:
                    dist[str(lab)] += 1
        fac = d.facility(col, float(it["marks"]))
        disc = d.point_biserial(col, rest)
        stat = {"paper_item_id": str(it["id"]), "position": it["position"], "question_id": str(it["question_id"]), "stem": it["stem"],
                "item_type": it["item_type"], "topic": it["topic"], "cognitive_level": it["cognitive_level"], "marks": it["marks"],
                "n": len(col), "facility": fac, "discrimination": disc,
                "omit_rate": round(omitted / len(attempts), 3) if attempts else None,
                "mean_time_sec": int(sum(timing[it["id"]]) / len(timing[it["id"]])) if timing[it["id"]] else None,
                "distractors": dict(dist) if dist else None,
                "flag": "low_discrimination" if d.needs_review(disc, uses.get(it["question_id"], 0), threshold) else
                        ("too_hard" if fac is not None and fac < 0.2 else ("too_easy" if fac is not None and fac > 0.95 else None))}
        out_items.append(stat)
        if persist and attempts:
            await session.execute(text(
                "INSERT INTO assess.item_stat (question_version_id, assessment_id, n, facility, discrimination, omit_rate, mean_time_sec, distractors) "
                "VALUES (:v, :a, :n, :f, :d, :o, :t, CAST(:x AS jsonb)) ON CONFLICT (question_version_id, assessment_id) DO UPDATE SET "
                "n = EXCLUDED.n, facility = EXCLUDED.facility, discrimination = EXCLUDED.discrimination, omit_rate = EXCLUDED.omit_rate, "
                "mean_time_sec = EXCLUDED.mean_time_sec, distractors = EXCLUDED.distractors, updated_at = now()"),
                {"v": it["question_version_id"], "a": assessment_id, "n": len(col), "f": fac, "d": disc, "o": stat["omit_rate"],
                 "t": stat["mean_time_sec"], "x": json.dumps(stat["distractors"]) if stat["distractors"] else None})
            if stat["flag"] == "low_discrimination":
                await session.execute(text(
                    "UPDATE assess.question SET review_flag = 'low_discrimination' WHERE id = :q AND review_flag IS NULL"),
                    {"q": it["question_id"]})
    total = Decimal(a["total_marks"])
    pcts = [float(percentage(Decimal(str(t)), total)) for t in totals.values()]
    ts = d.test_stats(pcts, matrix, float(a["pass_mark_pct"]))
    bands = d.distribution(pcts)
    if persist and attempts:
        await session.execute(text(
            "INSERT INTO assess.assessment_stat (assessment_id, n, mean, sd, reliability, pass_rate, distribution) "
            "VALUES (:a, :n, :m, :sd, :r, :p, CAST(:d AS jsonb)) ON CONFLICT (assessment_id) DO UPDATE SET n = EXCLUDED.n, "
            "mean = EXCLUDED.mean, sd = EXCLUDED.sd, reliability = EXCLUDED.reliability, pass_rate = EXCLUDED.pass_rate, "
            "distribution = EXCLUDED.distribution, updated_at = now()"),
            {"a": assessment_id, "n": ts.n, "m": ts.mean, "sd": ts.sd, "r": ts.reliability, "p": ts.pass_rate,
             "d": json.dumps(bands)})
    # Campus breakdown with small-group suppression (FR-AP-AN-02).
    campus = (await session.execute(text(
        "SELECT c.name, count(*) AS n, avg(r.percentage) AS mean, avg(CASE WHEN r.percentage >= a.pass_mark_pct THEN 100 ELSE 0 END) AS pass_rate "
        "FROM assess.result r JOIN core.student st ON st.id = r.student_id JOIN core.campus c ON c.id = st.campus_id "
        "JOIN assess.assessment a ON a.id = r.assessment_id WHERE r.assessment_id = :a AND r.percentage IS NOT NULL GROUP BY c.name ORDER BY c.name"),
        {"a": assessment_id})).mappings().all()
    groups = []
    for g in campus:
        shown = d.suppress(g["n"], min_n)
        groups.append({"campus": g["name"], "n": shown, "mean": round(float(g["mean"]), 1) if shown else None,
                       "pass_rate": round(float(g["pass_rate"]), 1) if shown else None, "suppressed": shown is None})
    return {"assessment": {"id": str(a["id"]), "name": a["name"], "subject_code": a["code"], "subject": a["subject"],
                           "total_marks": a["total_marks"], "pass_mark_pct": a["pass_mark_pct"]},
            "test": ts.__dict__, "distribution": bands, "items": out_items, "groups": groups, "min_group_size": min_n,
            "reliability_note": "Cronbach's alpha over item scores" if ts.reliability is not None else "Not enough scripts for reliability"}


async def overview(session: AsyncSession, period_id: uuid.UUID | None) -> dict[str, Any]:
    min_n = int(await params.get(session, "reports.min_group_size"))
    p = {"p": period_id}
    flt = "(CAST(:p AS uuid) IS NULL OR a.period_id = CAST(:p AS uuid))"
    status: dict[Any, Any] = dict((await session.execute(text(f"SELECT a.status, count(*) FROM assess.assessment a WHERE {flt} GROUP BY a.status"), p)).all())
    sessions = (await session.execute(text(
        "SELECT count(*) FILTER (WHERE es.starts_at >= now() AND es.status <> 'cancelled') AS upcoming, "
        "count(*) FILTER (WHERE es.status IN ('started', 'paused')) AS live, count(*) FILTER (WHERE es.status = 'closed') AS closed "
        f"FROM assess.exam_session es JOIN assess.assessment a ON a.id = es.assessment_id WHERE {flt}"), p)).mappings().one()
    marking = (await session.execute(text(
        "SELECT count(*) AS scripts, count(*) FILTER (WHERE ma.status = 'done') AS done FROM assess.marking_assignment ma "
        f"JOIN assess.marking_batch b ON b.id = ma.batch_id JOIN assess.assessment a ON a.id = b.assessment_id WHERE {flt} "
        "AND ma.role = 'first'"), p)).mappings().one()
    subjects = (await session.execute(text(
        "SELECT sj.code, sj.name, count(r.*) AS n, avg(r.percentage) AS mean, "
        "avg(CASE WHEN r.percentage >= a.pass_mark_pct THEN 100.0 ELSE 0 END) AS pass_rate FROM assess.result r "
        "JOIN assess.assessment a ON a.id = r.assessment_id JOIN core.subject sj ON sj.id = a.subject_id "
        f"WHERE {flt} AND r.status IN ('released', 'corrected') AND r.percentage IS NOT NULL GROUP BY sj.code, sj.name ORDER BY sj.code"),
        p)).mappings().all()
    appeals: dict[Any, Any] = dict((await session.execute(text(
        "SELECT ap.status, count(*) FROM assess.appeal ap JOIN assess.result r ON r.id = ap.result_id JOIN assess.assessment a "
        f"ON a.id = r.assessment_id WHERE {flt} GROUP BY ap.status"), p)).all())
    outcomes: dict[Any, Any] = dict((await session.execute(text(
        "SELECT coalesce(ap.outcome, 'pending'), count(*) FROM assess.appeal ap JOIN assess.result r ON r.id = ap.result_id "
        f"JOIN assess.assessment a ON a.id = r.assessment_id WHERE {flt} GROUP BY 1"), p)).all())
    integrity: dict[Any, Any] = dict((await session.execute(text("SELECT status, count(*) FROM assess.integrity_case GROUP BY status"))).all())
    bank: dict[Any, Any] = dict((await session.execute(text("SELECT status, count(*) FROM assess.question GROUP BY status"))).all())
    review_flags = (await session.execute(text("SELECT count(*) FROM assess.question WHERE review_flag IS NOT NULL"))).scalar()
    upcoming = (await session.execute(text(
        "SELECT es.id, es.name, es.starts_at, es.status, v.name AS venue, sj.code AS subject_code, "
        "(SELECT count(*) FROM assess.session_candidate sc WHERE sc.session_id = es.id AND sc.status <> 'withdrawn') AS candidates "
        "FROM assess.exam_session es JOIN assess.assessment a ON a.id = es.assessment_id JOIN core.subject sj ON sj.id = a.subject_id "
        f"JOIN assess.venue v ON v.id = es.venue_id WHERE {flt} AND es.status NOT IN ('closed', 'cancelled') ORDER BY es.starts_at LIMIT 8"),
        p)).mappings().all()
    subj = []
    for r in subjects:
        n = d.suppress(r["n"], min_n)
        subj.append({"code": r["code"], "name": r["name"], "n": n, "mean": round(float(r["mean"]), 1) if n else None,
                     "pass_rate": round(float(r["pass_rate"]), 1) if n else None, "suppressed": n is None})
    return {"assessments": status, "sessions": dict(sessions), "marking": dict(marking), "subjects": subj, "appeals": appeals,
            "appeal_outcomes": outcomes, "integrity": integrity, "item_bank": bank, "items_flagged": review_flags,
            "upcoming": [dict(u) for u in upcoming], "min_group_size": min_n}
