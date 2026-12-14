"""Exam delivery rules (FR-AP-EX, ADR-AP-02/03, section 4.6 attempt lifecycle, section 8.4).

Pure Python.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timedelta

from assess.shared.statemachine import StateMachine

ATTEMPT = StateMachine("attempt", {
    ("not_started", "start"): "in_progress",
    ("in_progress", "connection_lost"): "offline",
    ("offline", "reconnect"): "in_progress",
    ("in_progress", "lock"): "locked",
    ("offline", "lock"): "locked",
    ("locked", "unlock"): "in_progress",
    ("in_progress", "submit"): "submitted",
    ("offline", "submit"): "submitted",
    ("locked", "submit"): "submitted",  # time ends while locked: auto-submitted (BR-AP-12)
    ("submitted", "marked"): "marked",
    ("not_started", "absent"): "absent",
})

SESSION = StateMachine("session", {
    ("scheduled", "release"): "released",
    ("released", "release"): "released",
    ("released", "open"): "open",
    ("released", "start"): "started",
    ("open", "start"): "started",
    ("started", "pause"): "paused",
    ("paused", "resume"): "started",
    ("started", "close"): "closed",
    ("paused", "close"): "closed",
    ("scheduled", "cancel"): "cancelled",
    ("released", "cancel"): "cancelled",
})

WRITABLE = {"in_progress", "offline"}


@dataclass
class Timing:
    started_at: datetime
    duration_min: int
    accommodation_min: int = 0
    session_extension_min: int = 0
    individual_min: int = 0
    paused_sec: int = 0

    @property
    def ends_at(self) -> datetime:
        """Server-computed end time (section 8.4): start + duration + accommodations + extensions + pauses."""
        return self.started_at + timedelta(
            minutes=self.duration_min + self.accommodation_min + self.session_extension_min + self.individual_min,
            seconds=self.paused_sec)


def accommodation_minutes(duration_min: int, extra_time_pct: int | float) -> int:
    """Extra time as a percentage of the paper duration, rounded up to a whole minute (FR-AP-EX-10)."""
    if not extra_time_pct:
        return 0
    return int(-(-duration_min * float(extra_time_pct) // 100))


def receipt_ref(attempt_id: str, submitted_at: datetime) -> str:
    """Stable receipt reference: the same attempt always gets the same reference (FR-AP-EX-13)."""
    digest = hashlib.sha256(f"{attempt_id}".encode()).hexdigest().upper()
    return f"AP-{submitted_at:%y%m%d}-{digest[:4]}-{digest[4:8]}"


def accept_revision(stored: int | None, incoming: int) -> bool:
    """Only strictly increasing revisions are stored; replays and out-of-order batches are harmless."""
    return stored is None or incoming > stored


def extension_needs_exam_officer(total_minutes: int, limit: int) -> bool:
    """BR-AP-04: an invigilator may extend by up to the limit; more needs the exam officer."""
    return total_minutes > limit


def seb_request_hash(url: str, key_hex: str) -> str:
    """Safe Exam Browser hash: SHA-256 of the request URL followed by the key (section 8.4)."""
    return hashlib.sha256((url + key_hex).encode()).hexdigest()
