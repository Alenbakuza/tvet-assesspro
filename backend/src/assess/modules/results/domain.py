"""Result computation (FR-AP-RS-01, RS-06, section 8.4 result computation).

Pure Python. Decimal arithmetic with half-up rounding as per College rules (not banker's rounding).
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from assess.shared.statemachine import StateMachine

RESULT_BATCH = StateMachine("result batch", {
    ("draft", "approve_hod"): "hod_approved",
    ("hod_approved", "approve_exo"): "approved",
    ("approved", "release"): "released",
})

PCT = Decimal("0.01")


def percentage(raw: Decimal, total: Decimal) -> Decimal:
    if total <= 0:
        raise ValueError("total marks must be positive")
    return (Decimal(raw) * Decimal(100) / Decimal(total)).quantize(PCT, rounding=ROUND_HALF_UP)


def symbol_for(pct: Decimal, boundaries: list[dict[str, Any]]) -> str:
    """Boundaries are [{"min": 80, "symbol": "7", ...}], highest first or any order."""
    for b in sorted(boundaries, key=lambda x: Decimal(str(x["min"])), reverse=True):
        if pct >= Decimal(str(b["min"])):
            return str(b["symbol"])
    return str(sorted(boundaries, key=lambda x: Decimal(str(x["min"])))[0]["symbol"]) if boundaries else ""


def apply_cap(pct: Decimal, cap_pct: Decimal | None) -> Decimal:
    """Supplementary and special exams can be capped per programme rules (FR-AP-RS-06)."""
    if cap_pct is None:
        return pct
    return min(pct, Decimal(cap_pct))


@dataclass
class Component:
    assessment_id: str
    weight_pct: Decimal
    percentage: Decimal | None  # None = absent or not yet released


def combine(components: list[Component]) -> tuple[Decimal | None, list[str]]:
    """Weighted final mark (FR-AP-RS-01). Weights must sum to 100; a missing component counts as zero
    and is listed so the exams office can see why."""
    notes = []
    total_w = sum((c.weight_pct for c in components), Decimal(0))
    if total_w != Decimal(100):
        return None, [f"Weights add up to {total_w.normalize():f} percent, not 100."]
    acc = Decimal(0)
    for c in components:
        if c.percentage is None:
            notes.append(f"Component {c.assessment_id} has no mark and counts as zero.")
            continue
        acc += Decimal(c.percentage) * c.weight_pct / Decimal(100)
    return acc.quantize(PCT, rounding=ROUND_HALF_UP), notes


@dataclass
class Reconciliation:
    entries: int
    present: int
    absent: int
    submitted: int
    marked: int
    unmarked: int
    batches_open: int
    discrepancies_open: int
    holds: int

    def blocking(self) -> list[str]:
        """BR-AP-09: release only when all scripts are marked, moderation is complete and discrepancies
        are closed. Held results are excluded and listed rather than blocking."""
        out = []
        if self.unmarked:
            out.append(f"{self.unmarked} scripts are not fully marked")
        if self.batches_open:
            out.append(f"{self.batches_open} marking batches have not completed moderation")
        if self.discrepancies_open:
            out.append(f"{self.discrepancies_open} discrepancies are open")
        if self.present + self.absent != self.entries:
            out.append("Attendance is not recorded for every entered candidate")
        return out
