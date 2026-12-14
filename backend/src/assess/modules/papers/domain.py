"""Blueprints, assembly, randomisation and the paper lifecycle (FR-AP-BP, section 4.6).

Pure Python.
"""
from __future__ import annotations

import hashlib
import json
import random
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from assess.shared.statemachine import StateMachine

PAPER = StateMachine("paper", {
    ("draft", "submit"): "in_moderation",
    ("in_moderation", "changes_required"): "draft",
    ("in_moderation", "moderators_approve"): "awaiting_hod",
    ("awaiting_hod", "changes_required"): "draft",
    ("awaiting_hod", "hod_approve"): "approved",
    ("approved", "release"): "released",
    ("released", "release"): "released",  # a second session for the same approved version
    ("released", "close"): "used",
    ("used", "archive"): "archived",
    ("approved", "new_version"): "draft",
})

ASSESSMENT = StateMachine("assessment", {
    ("planned", "start_paper"): "paper_in_progress",
    ("paper_in_progress", "schedule"): "scheduled",
    ("planned", "schedule"): "scheduled",
    ("scheduled", "schedule"): "scheduled",
    ("scheduled", "written"): "written",
    ("written", "marking"): "marking",
    ("marking", "approve"): "approved",
    ("written", "approve"): "approved",
    ("approved", "release"): "released",
})

DIMENSIONS = ("topic", "outcome", "cognitive_level", "item_type")


@dataclass
class Candidate:
    """An approved item version available to assembly."""
    version_id: str
    question_id: str
    topic: str
    outcome: str | None
    cognitive_level: str
    item_type: str
    marks: Decimal
    set_id: str | None = None
    set_position: int = 0
    last_used_year: int | None = None


@dataclass
class Rule:
    dimension: str
    value: str
    target: Decimal


@dataclass
class Coverage:
    rows: list[dict[str, Any]]
    total: Decimal
    within_tolerance: bool
    gaps: list[str] = field(default_factory=list)
    over: list[str] = field(default_factory=list)


def _attr(c: Candidate, dimension: str) -> str | None:
    return {"topic": c.topic, "outcome": c.outcome, "cognitive_level": c.cognitive_level, "item_type": c.item_type}[dimension]


def coverage(items: list[Candidate], rules: list[Rule], total_marks: Decimal, tolerance_pct: Decimal) -> Coverage:
    """Blueprint validator (FR-AP-BP-02): target versus actual marks per rule, with tolerance."""
    tol = total_marks * tolerance_pct / Decimal(100)
    rows, gaps, over = [], [], []
    for r in rules:
        actual = sum((i.marks for i in items if _attr(i, r.dimension) == r.value), Decimal(0))
        diff = actual - r.target
        status = "ok" if abs(diff) <= tol else ("under" if diff < 0 else "over")
        if status == "under":
            gaps.append(f"{r.dimension.replace('_', ' ')} {r.value}: {abs(diff).normalize():f} marks short")
        elif status == "over":
            over.append(f"{r.dimension.replace('_', ' ')} {r.value}: {diff.normalize():f} marks over")
        rows.append({"dimension": r.dimension, "value": r.value, "target": float(r.target), "actual": float(actual),
                     "status": status})
    total = sum((i.marks for i in items), Decimal(0))
    ok = not gaps and not over and total == total_marks
    if total != total_marks:
        (gaps if total < total_marks else over).append(f"Paper total {total.normalize():f} of {total_marks.normalize():f} marks")
    return Coverage(rows, total, ok, gaps, over)


def validate_blueprint(rules: list[Rule], total_marks: Decimal) -> list[str]:
    """Per dimension, targets may not exceed the paper total."""
    problems = []
    for dim in DIMENSIONS:
        s = sum((r.target for r in rules if r.dimension == dim), Decimal(0))
        if s > total_marks:
            problems.append(f"The {dim.replace('_', ' ')} targets add up to {s.normalize():f}, more than the {total_marks.normalize():f} marks.")
    return problems


def _groups(pool: list[Candidate]) -> list[list[Candidate]]:
    """Items of a set travel together (FR-AP-QB-10)."""
    sets: dict[str, list[Candidate]] = {}
    singles: list[list[Candidate]] = []
    for c in pool:
        if c.set_id:
            sets.setdefault(c.set_id, []).append(c)
        else:
            singles.append([c])
    return singles + [sorted(v, key=lambda x: x.set_position) for v in sets.values()]


def assemble(pool: list[Candidate], rules: list[Rule], total_marks: Decimal, tolerance_pct: Decimal, exclusion_years: int,
             current_year: int, seed: int, locked: list[Candidate] | None = None) -> tuple[list[Candidate], list[str]]:
    """Greedy, seeded assembly by blueprint (FR-AP-BP-03).

    Excludes items used within the exclusion period. Fills the most under-covered topic rule first and
    prefers groups that do not push any rule over its target. Returns the items and an exception list.
    """
    rng = random.Random(seed)
    exceptions: list[str] = []
    chosen: list[Candidate] = list(locked or [])
    taken = {c.question_id for c in chosen}
    eligible = []
    for c in pool:
        if c.question_id in taken:
            continue
        if c.last_used_year is not None and current_year - c.last_used_year < exclusion_years:
            continue
        eligible.append(c)
    groups = _groups(eligible)
    rng.shuffle(groups)
    tol = total_marks * tolerance_pct / Decimal(100)

    def actual(rule: Rule, items: list[Candidate]) -> Decimal:
        return sum((i.marks for i in items if _attr(i, rule.dimension) == rule.value), Decimal(0))

    def fits(group: list[Candidate]) -> bool:
        trial = chosen + group
        if sum((i.marks for i in trial), Decimal(0)) > total_marks:
            return False
        return all(actual(r, trial) <= r.target + tol for r in rules)

    primary = [r for r in rules if r.dimension == "topic"] or rules
    progress = True
    while progress and sum((i.marks for i in chosen), Decimal(0)) < total_marks:
        progress = False
        need = sorted(primary, key=lambda r: actual(r, chosen) - r.target)
        for r in need:
            if actual(r, chosen) >= r.target:
                continue
            for g in groups:
                if any(_attr(x, r.dimension) == r.value for x in g) and fits(g):
                    chosen.extend(g)
                    groups.remove(g)
                    progress = True
                    break
            if progress:
                break
        if not progress:
            for g in groups:
                if fits(g):
                    chosen.extend(g)
                    groups.remove(g)
                    progress = True
                    break
    cov = coverage(chosen, rules, total_marks, tolerance_pct)
    exceptions.extend(cov.gaps + cov.over)
    excluded = sum(1 for c in pool if c.last_used_year is not None and current_year - c.last_used_year < exclusion_years)
    if excluded:
        exceptions.append(f"{excluded} items were skipped because they were used in the last {exclusion_years} years")
    return chosen, exceptions


def sets_adjacent(items: list[dict[str, Any]]) -> bool:
    """Items from a set must be adjacent in the paper (A-09)."""
    seen: set[str] = set()
    last: str | None = None
    for it in items:
        sid = it.get("set_id")
        if sid and sid != last:
            if sid in seen:
                return False
            seen.add(sid)
        last = sid
    return True


def paper_hash(instructions: str | None, tools: list[str], items: list[dict[str, Any]]) -> bytes:
    """Approvals apply to a specific content hash (section 4.5)."""
    canonical = {"instructions": instructions or "", "tools": sorted(tools),
                 "items": [{"v": str(i["question_version_id"]), "pos": i["position"], "marks": str(i["marks"]),
                            "section": i.get("section") or ""} for i in sorted(items, key=lambda x: x["position"])]}
    return hashlib.sha256(json.dumps(canonical, sort_keys=True).encode()).digest()


def candidate_order(items: list[dict[str, Any]], seed: int) -> tuple[list[str], dict[str, list[str]]]:
    """Per-candidate randomisation (FR-AP-BP-04). Items shuffle within their section and shuffle group;
    sets stay together in their internal order; locked items keep their place. Option order shuffles
    unless an option is fixed (for example "All of the above"). Reproducible from the seed."""
    rng = random.Random(seed)
    sections: dict[str, list[dict[str, Any]]] = {}
    for it in sorted(items, key=lambda x: x["position"]):
        sections.setdefault(it.get("section") or "", []).append(it)
    order: list[str] = []
    for _, sec in sections.items():
        blocks: list[list[dict[str, Any]]] = []
        for it in sec:
            if it.get("set_id") and blocks and blocks[-1][0].get("set_id") == it.get("set_id"):
                blocks[-1].append(it)
            else:
                blocks.append([it])
        movable = [i for i, b in enumerate(blocks) if not b[0].get("locked") and b[0].get("shuffle_group") != "fixed"]
        shuffled = [blocks[i] for i in movable]
        rng.shuffle(shuffled)
        for slot, block in zip(movable, shuffled, strict=True):
            blocks[slot] = block
        for b in blocks:
            order.extend(str(x["id"]) for x in b)
    option_orders: dict[str, list[str]] = {}
    for it in items:
        opts = it.get("options") or []
        if not opts or not it.get("shuffle_options", True) or it.get("item_type") == "ordering":
            if it.get("item_type") == "ordering" and opts:
                labels = [o["label"] for o in opts]
                shuffled_labels = labels[:]
                for _ in range(5):
                    rng.shuffle(shuffled_labels)
                    if shuffled_labels != labels:
                        break
                option_orders[str(it["id"])] = shuffled_labels
            continue
        free = [o["label"] for o in opts if not o.get("fixed_position")]
        rng.shuffle(free)
        result, it_free = [], iter(free)
        for o in sorted(opts, key=lambda o: o["position"]):
            result.append(o["label"] if o.get("fixed_position") else next(it_free))
        option_orders[str(it["id"])] = result
    return order, option_orders
