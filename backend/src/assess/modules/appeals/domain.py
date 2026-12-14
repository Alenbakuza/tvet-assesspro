"""Appeal rules (FR-AP-AA, BR-AP-10, section 4.6 appeal lifecycle). Pure Python."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from assess.shared.clock import add_working_days
from assess.shared.statemachine import StateMachine

APPEAL = StateMachine("appeal", {
    ("submitted", "accept"): "accepted",
    ("submitted", "reject"): "rejected",
    ("accepted", "assign_remark"): "remarking",
    ("remarking", "remark_received"): "decision_pending",
    ("accepted", "review"): "decision_pending",  # a query resolved by review without a re-mark
    ("decision_pending", "decide"): "decided",
    ("decided", "close"): "closed",
})


def window(released_at: datetime, days: int) -> tuple[datetime, datetime]:
    return released_at, add_working_days(released_at, days)


def in_window(now: datetime, released_at: datetime, days: int) -> bool:
    start, end = window(released_at, days)
    return start <= now <= end


def outcome(previous: Decimal, new: Decimal) -> str:
    """The mark may go up or down (BR-AP-10)."""
    if new > previous:
        return "increased"
    if new < previous:
        return "decreased"
    return "unchanged"
