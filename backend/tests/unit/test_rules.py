"""Exam timing, results, appeals, analytics, integrity and per-candidate ordering rules."""
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D

import pytest

from assess.modules.analytics.domain import cronbach_alpha, distribution, facility, needs_review, point_biserial, suppress
from assess.modules.appeals.domain import outcome
from assess.modules.exam.domain import (
    ATTEMPT, SESSION, Timing, accept_revision, accommodation_minutes, extension_needs_exam_officer, receipt_ref,
)
from assess.modules.integrity.domain import AttemptFeatures, score_attempt
from assess.modules.papers.domain import candidate_order
from assess.modules.results.domain import Component, apply_cap, combine, percentage, symbol_for

T0 = datetime(2026, 11, 10, 7, 0, tzinfo=UTC)


def test_end_time_adds_every_allowance():
    t = Timing(T0, 120, accommodation_min=30, session_extension_min=10, individual_min=5, paused_sec=90)
    assert t.ends_at == T0 + timedelta(minutes=165, seconds=90)


def test_extra_time_rounds_up_to_whole_minutes():
    assert accommodation_minutes(90, 25) == 23
    assert accommodation_minutes(120, 33) == 40
    assert accommodation_minutes(60, 0) == 0


def test_revisions_only_go_up():
    assert accept_revision(None, 1)
    assert accept_revision(3, 4)
    assert not accept_revision(4, 4)
    assert not accept_revision(5, 4)


def test_receipt_is_stable_for_an_attempt():
    a = receipt_ref("attempt-1", T0)
    assert a == receipt_ref("attempt-1", T0) and a.startswith("AP-261110-")
    assert a != receipt_ref("attempt-2", T0)


def test_attempt_and_session_state_machines():
    assert ATTEMPT.next("not_started", "start") == "in_progress"
    assert ATTEMPT.next("locked", "submit") == "submitted"
    assert SESSION.next("paused", "resume") == "started"
    with pytest.raises(Exception):
        ATTEMPT.next("submitted", "start")
    with pytest.raises(Exception):
        SESSION.next("closed", "start")


def test_extension_limit():
    assert not extension_needs_exam_officer(15, 15)
    assert extension_needs_exam_officer(16, 15)


BOUNDS = [{"min": 0, "symbol": "1"}, {"min": 40, "symbol": "3"}, {"min": 50, "symbol": "4"}, {"min": 80, "symbol": "7"}]


def test_percentage_symbol_and_cap():
    assert percentage(D(26), D(50)) == D("52.00")
    assert percentage(D(1), D(3)) == D("33.33")
    assert symbol_for(D("52.00"), BOUNDS) == "4"
    assert symbol_for(D("80"), BOUNDS) == "7"
    assert symbol_for(D("39.99"), BOUNDS) == "1"
    assert apply_cap(D(75), D(50)) == D(50) and apply_cap(D(45), D(50)) == D(45) and apply_cap(D(75), None) == D(75)
    with pytest.raises(ValueError):
        percentage(D(1), D(0))


def test_combine_weights():
    final, notes = combine([Component("ica", D(40), D(70)), Component("exam", D(60), D(50))])
    assert final == D("58.00") and notes == []
    final, notes = combine([Component("ica", D(40), D(70)), Component("exam", D(60), None)])
    assert final == D("28.00") and len(notes) == 1
    final, notes = combine([Component("ica", D(40), D(70))])
    assert final is None and "40" in notes[0]


def test_appeal_outcome_can_go_down():
    assert outcome(D(26), D(30)) == "increased"
    assert outcome(D(26), D(22)) == "decreased"
    assert outcome(D(26), D(26)) == "unchanged"


def test_item_statistics():
    assert facility([1, 1, 0, 0], 1) == 0.5
    assert facility([], 1) is None
    assert point_biserial([1, 1, 0, 0, 1], [40, 35, 10, 12, 30]) > 0.8
    assert point_biserial([1, 1, 1], [1, 2, 3]) is None
    m = [[1, 1, 1], [1, 1, 0], [0, 1, 0], [0, 0, 0]]
    assert 0 < cronbach_alpha(m) <= 1
    bins = distribution([0, 9.9, 10, 55, 100])
    assert bins[0]["count"] == 2 and bins[5]["count"] == 1 and bins[-1]["count"] == 1 and len(bins) == 10


def test_small_groups_are_suppressed_and_weak_items_flagged():
    assert suppress(4, 5) is None and suppress(5, 5) == 5
    assert needs_review(0.1, 2, 0.2) and not needs_review(0.1, 1, 0.2) and not needs_review(None, 3, 0.2)


def test_anomaly_rules():
    f = AttemptFeatures("a", 120, 20, focus_losses=4, disconnects=0, paste_events=0, paste_chars=600, answered=10,
                        per_item_seconds=[30, 31, 32, 30, 33, 31])
    rules = {x.rule for x in score_attempt(f, [90, 100, 110])}
    assert rules == {"left_fullscreen", "paste_burst", "rapid_completion", "uniform_timing"}
    calm = AttemptFeatures("b", 120, 100, 0, 1, 0, 0, 10, [30, 200, 90, 45, 300, 60])
    assert score_attempt(calm, [100]) == []


def _items():
    out = []
    for i in range(1, 9):
        out.append({"id": f"q{i}", "position": i, "section": "A" if i <= 5 else "B", "locked": i == 1,
                    "set_id": "s1" if i in (3, 4) else None, "shuffle_options": True,
                    "options": [{"label": x, "position": n, "fixed_position": x == "D"} for n, x in enumerate("ABCD", 1)]})
    return out


def test_candidate_order_keeps_rules():
    items = _items()
    orders = {tuple(candidate_order(items, seed)[0]) for seed in range(40)}
    assert len(orders) > 5, "different candidates should see different orders"
    for seed in range(40):
        order, opts = candidate_order(items, seed)
        assert order[0] == "q1"                                       # locked item stays first
        assert set(order[:5]) == {f"q{i}" for i in range(1, 6)}       # items stay in their section
        assert order.index("q4") == order.index("q3") + 1             # sets stay together, in order
        assert all(o[-1] == "D" for o in opts.values())               # fixed options keep their place
    assert candidate_order(items, 11) == candidate_order(items, 11)
