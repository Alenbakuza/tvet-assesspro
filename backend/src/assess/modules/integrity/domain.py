"""Exam behaviour anomaly rules (FR-AP-IV-04, section 4.8). Pure Python.

Anomalies are hints for the invigilator and integrity officer; they never block a candidate or change a
mark. Each rule returns a score in 0..1 and its evidence.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class AttemptFeatures:
    attempt_id: str
    duration_min: int
    minutes_used: float
    focus_losses: int
    disconnects: int
    paste_events: int
    paste_chars: int
    answered: int
    per_item_seconds: list[int]


@dataclass
class Flag:
    rule: str
    score: float
    reasons: dict[str, Any]


def score_attempt(f: AttemptFeatures, cohort_minutes: list[float]) -> list[Flag]:
    flags: list[Flag] = []
    if f.focus_losses >= 3:
        flags.append(Flag("left_fullscreen", min(1.0, f.focus_losses / 10), {"times": f.focus_losses}))
    if f.disconnects >= 4:
        flags.append(Flag("many_disconnects", min(1.0, f.disconnects / 10), {"disconnects": f.disconnects}))
    if f.paste_events >= 3 or f.paste_chars >= 400:
        flags.append(Flag("paste_burst", min(1.0, max(f.paste_events / 8, f.paste_chars / 1500)),
                          {"paste_events": f.paste_events, "characters": f.paste_chars}))
    if f.answered >= 5 and f.minutes_used < 0.25 * f.duration_min:
        median = sorted(cohort_minutes)[len(cohort_minutes) // 2] if cohort_minutes else None
        flags.append(Flag("rapid_completion", round(1 - f.minutes_used / (0.25 * f.duration_min), 3),
                          {"minutes_used": round(f.minutes_used, 1), "cohort_median": median}))
    secs = [s for s in f.per_item_seconds if s > 0]
    if len(secs) >= 6:
        spread = max(secs) - min(secs)
        if spread <= 10:
            flags.append(Flag("uniform_timing", 0.6, {"seconds_range": spread, "items": len(secs)}))
    return flags
