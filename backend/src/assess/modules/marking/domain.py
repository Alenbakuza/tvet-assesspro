"""Marking domain rules (FR-AP-MK, FR-AP-MD-03/04, BR-AP-05..08, section 4.6 marking batch lifecycle).

Pure Python. Auto-marking is deterministic from the item key (ADR-AP-05: no AI).
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from assess.shared.statemachine import StateMachine

BATCH = StateMachine("marking batch", {
    ("created", "allocate"): "in_marking",
    ("in_marking", "all_marked"): "marked",
    ("marked", "compare"): "compared",
    ("compared", "draw_sample"): "moderation",
    ("moderation", "sign_off"): "moderated",
    ("moderation", "remark"): "in_marking",
    ("moderated", "close"): "closed",
})

# Which role's mark counts for an item, highest first (ADR-AP-04; see docs/decisions.md D-12).
# Second marks are for comparison; a discrepancy is settled by a third mark.
PRECEDENCE = ["adjustment", "remark", "third", "first", "auto"]

TWO = Decimal("0.01")


def q2(v: Decimal | float | int | str) -> Decimal:
    return Decimal(str(v)).quantize(TWO, rounding=ROUND_HALF_UP)


# ---------------------------------------------------------------------------------------------
# Auto-marking (FR-AP-MK-01)
# ---------------------------------------------------------------------------------------------

def _norm(s: Any, case_sensitive: bool = False) -> str:
    v = " ".join(str(s).split())
    return v if case_sensitive else v.lower()


def parse_number(raw: Any) -> Decimal | None:
    """Accepts a decimal comma or point and spaces as thousands separators (section 9.8, X-03)."""
    if raw is None:
        return None
    s = str(raw).strip().replace(" ", "").replace(" ", "")
    if s.count(",") == 1 and "." not in s:
        s = s.replace(",", ".")
    try:
        return Decimal(s)
    except InvalidOperation:
        return None


def auto_mark(item_type: str, key: dict[str, Any] | None, options: list[dict[str, Any]], answer: dict[str, Any] | None,
              answer_text: str | None, max_marks: Decimal) -> Decimal | None:
    """Score one response. Returns None when the item needs a human marker."""
    key = key or {}
    answer = answer or {}
    max_marks = Decimal(max_marks)
    if item_type in ("mcq_single", "true_false"):
        correct = {o["label"] for o in options if o.get("is_correct")}
        sel = set(answer.get("selected") or [])
        return max_marks if sel and sel == correct else Decimal(0)
    if item_type == "mcq_multi":
        correct = {o["label"] for o in options if o.get("is_correct")}
        sel = set(answer.get("selected") or [])
        if key.get("scoring", "all_or_nothing") == "partial":
            # +1 per correct choice, -1 per wrong choice, floored at zero, scaled to the item's marks.
            raw = len(sel & correct) - len(sel - correct)
            return q2(max(Decimal(0), max_marks * Decimal(raw) / Decimal(len(correct))))
        return max_marks if sel == correct else Decimal(0)
    if item_type == "ordering":
        order = [o["label"] for o in sorted(options, key=lambda o: o["position"])]
        given = list(answer.get("order") or [])
        if key.get("scoring") == "partial" and given:
            hits = sum(1 for a, b in zip(order, given, strict=False) if a == b)
            return q2(max_marks * Decimal(hits) / Decimal(len(order)))
        return max_marks if given == order else Decimal(0)
    if item_type == "matching":
        key_pairs = {_norm(a): _norm(b) for a, b in key.get("pairs", [])}
        given_pairs = {_norm(k): _norm(v) for k, v in (answer.get("pairs") or {}).items()}
        hits = sum(1 for k, v in key_pairs.items() if given_pairs.get(k) == v)
        return q2(max_marks * Decimal(hits) / Decimal(len(key_pairs))) if key_pairs else Decimal(0)
    if item_type == "numeric":
        value = parse_number(answer.get("value") if answer else None)
        if value is None:
            return Decimal(0)
        target = Decimal(str(key["value"]))
        unit = answer.get("unit")
        units = key.get("units") or ([key["unit"]] if key.get("unit") else [])
        factors = {u: Decimal(str(f)) for u, f in (key.get("unit_factors") or {}).items()}
        if units and unit and unit not in units and unit not in factors:
            return Decimal(0)
        if unit in factors:
            value = value * factors[unit]
        tol = Decimal(str(key.get("tolerance", 0)))
        if key.get("tolerance_kind") == "pct":
            tol = abs(target) * tol / Decimal(100)
        return max_marks if abs(value - target) <= tol else Decimal(0)
    if item_type == "fill_blank":
        blanks = key.get("blanks") or []
        cs = bool(key.get("case_sensitive"))
        given = list(answer.get("blanks") or [])
        hits = 0
        for i, accepted in enumerate(blanks):
            if i < len(given) and _norm(given[i], cs) in {_norm(a, cs) for a in accepted}:
                hits += 1
        return q2(max_marks * Decimal(hits) / Decimal(len(blanks))) if blanks else Decimal(0)
    if item_type == "short" and key.get("accepted") and not key.get("manual"):
        cs = bool(key.get("case_sensitive"))
        return max_marks if _norm(answer_text or "", cs) in {_norm(a, cs) for a in key["accepted"]} else Decimal(0)
    return None


# ---------------------------------------------------------------------------------------------
# Allocation and second marking (FR-AP-MK-02, MK-04)
# ---------------------------------------------------------------------------------------------

def allocate(attempt_ids: list[str], markers: list[str], seed: int) -> dict[str, str]:
    """Balanced, seeded allocation of scripts to markers: counts differ by at most one."""
    if not markers:
        return {}
    rng = random.Random(seed)
    scripts = sorted(attempt_ids)
    rng.shuffle(scripts)
    order = list(markers)
    rng.shuffle(order)
    return {a: order[i % len(order)] for i, a in enumerate(scripts)}


def second_marking_sample(attempt_ids: list[str], pct: int, seed: int) -> list[str]:
    if pct <= 0 or not attempt_ids:
        return []
    n = max(1, -(-len(attempt_ids) * pct // 100))
    rng = random.Random(seed ^ 0x5EC0)
    return sorted(rng.sample(sorted(attempt_ids), min(n, len(attempt_ids))))


def second_marker_for(first: str, markers: list[str], seed: int) -> str | None:
    """A second marker is always a different person from the first (MK-04)."""
    others = sorted(m for m in markers if m != first)
    if not others:
        return None
    return random.Random(f"{seed}:{first}").choice(others)


# ---------------------------------------------------------------------------------------------
# Discrepancies (FR-AP-MK-05, BR-AP-08)
# ---------------------------------------------------------------------------------------------

@dataclass
class Discrepancy:
    paper_item_id: str | None  # None means the whole script
    first: Decimal
    second: Decimal


def find_discrepancies(first: dict[str, Decimal], second: dict[str, Decimal], max_marks: dict[str, Decimal],
                       item_pct: Decimal, script_marks: Decimal) -> list[Discrepancy]:
    """An item differs by more than item_pct of its marks, or the script totals by more than script_marks."""
    out: list[Discrepancy] = []
    for item, a in first.items():
        if item not in second:
            continue
        b = second[item]
        if abs(a - b) > max_marks[item] * item_pct / Decimal(100):
            out.append(Discrepancy(item, a, b))
    ta = sum((first[i] for i in first if i in second), Decimal(0))
    tb = sum((second[i] for i in first if i in second), Decimal(0))
    if not out and abs(ta - tb) > script_marks:
        out.append(Discrepancy(None, ta, tb))
    return out


# ---------------------------------------------------------------------------------------------
# Moderation sample (FR-AP-MD-03, BR-AP-07)
# ---------------------------------------------------------------------------------------------

def moderation_sample(scores: dict[str, Decimal], total: Decimal, pass_pct: Decimal, pct: int, minimum: int,
                      band_pct: Decimal, seed: int) -> list[tuple[str, str]]:
    """The greater of pct and minimum scripts, always including the highest, lowest, borderline and
    failing scripts. Reproducible from the seed. Returns (attempt_id, reason) pairs."""
    if not scores:
        return []
    size = min(len(scores), max(minimum, -(-len(scores) * pct // 100)))
    by_score = sorted(scores.items(), key=lambda kv: (kv[1], kv[0]))
    chosen: dict[str, str] = {}
    chosen[by_score[-1][0]] = "highest"
    chosen.setdefault(by_score[0][0], "lowest")
    pass_mark = total * pass_pct / Decimal(100)
    band = total * band_pct / Decimal(100)
    borderline = [a for a, s in by_score if abs(s - pass_mark) <= band and a not in chosen]
    fails = [a for a, s in by_score if s < pass_mark and a not in chosen]
    rng = random.Random(seed)
    for a in borderline[:max(1, size // 4)]:
        if len(chosen) < size:
            chosen.setdefault(a, "borderline")
    if fails and len(chosen) < size:
        chosen.setdefault(rng.choice(fails), "fail")
    rest = [a for a, _ in by_score if a not in chosen]
    rng.shuffle(rest)
    for a in rest:
        if len(chosen) >= size:
            break
        chosen[a] = "random"
    return sorted(chosen.items())


def effective_marks(current: dict[str, Decimal]) -> Decimal | None:
    """Pick the counting mark for one item from its current mark per role."""
    for role in PRECEDENCE:
        if role in current:
            return current[role]
    return None


def validate_mark(marks: Decimal, max_marks: Decimal, rubric_levels: list[dict[str, Any]] | None,
                  criteria: dict[str, dict[str, Any]] | None) -> list[str]:
    """FR-AP-MK-03: marks within 0..max and rubric levels within their criterion's range."""
    problems = []
    if marks < 0 or marks > max_marks:
        problems.append(f"Enter a mark between 0 and {max_marks.normalize():f}.")
    if rubric_levels and criteria is not None:
        total = Decimal(0)
        for lv in rubric_levels:
            c = criteria.get(str(lv.get("criterion_id")))
            if c is None:
                problems.append("A rubric criterion does not belong to this item.")
                continue
            allowed = {str(x["label"]): Decimal(str(x["marks"])) for x in c["levels"]}
            if str(lv.get("level")) not in allowed:
                problems.append(f"Choose a level for {c['criterion']}.")
                continue
            m = Decimal(str(lv.get("marks", allowed[str(lv["level"])])))
            if m < 0 or m > max(allowed.values()):
                problems.append(f"The mark for {c['criterion']} is out of range.")
            total += m
        if not problems and total != marks:
            problems.append("The item mark must equal the sum of the rubric levels.")
    return problems
