"""Classical test theory statistics (FR-AP-AN-01, section 8.4 item statistics). Pure Python."""
from __future__ import annotations

import math
from dataclasses import dataclass
from statistics import mean, pstdev


def facility(scores: list[float], max_marks: float) -> float | None:
    if not scores or max_marks <= 0:
        return None
    return round(mean(scores) / max_marks, 3)


def point_biserial(item: list[float], rest_total: list[float]) -> float | None:
    """Correlation between the item score and the total score excluding the item (corrected)."""
    n = len(item)
    if n < 3:
        return None
    sx, sy = pstdev(item), pstdev(rest_total)
    if sx == 0 or sy == 0:
        return None
    mx, my = mean(item), mean(rest_total)
    cov = sum((a - mx) * (b - my) for a, b in zip(item, rest_total, strict=True)) / n
    return round(max(-1.0, min(1.0, cov / (sx * sy))), 3)


def cronbach_alpha(matrix: list[list[float]]) -> float | None:
    """matrix[candidate][item]."""
    if len(matrix) < 2 or not matrix[0] or len(matrix[0]) < 2:
        return None
    k = len(matrix[0])
    item_vars = [pstdev([row[j] for row in matrix]) ** 2 for j in range(k)]
    total_var = pstdev([sum(row) for row in matrix]) ** 2
    if total_var == 0:
        return None
    return round((k / (k - 1)) * (1 - sum(item_vars) / total_var), 3)


def distribution(percentages: list[float], width: int = 10) -> list[dict[str, object]]:
    bins: list[dict[str, object]] = []
    for lo in range(0, 100, width):
        hi = lo + width
        n = sum(1 for p in percentages if (lo <= p < hi) or (hi == 100 and p == 100))
        bins.append({"band": f"{lo}-{hi - 1 if hi < 100 else 100}", "from": lo, "to": hi, "count": n})
    return bins


@dataclass
class TestStats:
    n: int
    mean: float | None
    sd: float | None
    reliability: float | None
    pass_rate: float | None


def test_stats(percentages: list[float], matrix: list[list[float]], pass_pct: float) -> TestStats:
    if not percentages:
        return TestStats(0, None, None, None, None)
    return TestStats(len(percentages), round(mean(percentages), 2), round(pstdev(percentages), 2),
                     cronbach_alpha(matrix), round(100 * sum(1 for p in percentages if p >= pass_pct) / len(percentages), 2))


def suppress(count: int, min_group: int) -> int | None:
    """FR-AP-AN-02 / AC-04: groups smaller than the minimum are suppressed."""
    return count if count >= min_group else None


def needs_review(discrimination: float | None, uses: int, threshold: float) -> bool:
    """FR-AP-QB-09: discrimination below the threshold after two uses flags the item."""
    return discrimination is not None and uses >= 2 and discrimination < threshold


def z(values: list[float], v: float) -> float:
    if len(values) < 2:
        return 0.0
    s = pstdev(values)
    return 0.0 if s == 0 or math.isnan(s) else (v - mean(values)) / s
