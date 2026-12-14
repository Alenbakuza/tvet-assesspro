"""Auto-marking, allocation, second marking and moderation sampling (FR-AP-MK, BR-AP-07/08)."""
from decimal import Decimal as D

from hypothesis import given
from hypothesis import strategies as st

from assess.modules.marking.domain import (
    allocate, auto_mark, find_discrepancies, moderation_sample, parse_number, second_marker_for, second_marking_sample, validate_mark,
)

OPTS = [{"label": "A", "is_correct": False, "position": 1}, {"label": "B", "is_correct": True, "position": 2},
        {"label": "C", "is_correct": True, "position": 3}, {"label": "D", "is_correct": False, "position": 4}]


def test_mcq_single_right_and_wrong():
    opts = [{"label": "A", "is_correct": True}, {"label": "B", "is_correct": False}]
    assert auto_mark("mcq_single", {}, opts, {"selected": ["A"]}, None, D(2)) == D(2)
    assert auto_mark("mcq_single", {}, opts, {"selected": ["B"]}, None, D(2)) == 0
    assert auto_mark("mcq_single", {}, opts, None, None, D(2)) == 0


def test_mcq_multi_all_or_nothing_and_partial():
    assert auto_mark("mcq_multi", {}, OPTS, {"selected": ["B", "C"]}, None, D(4)) == D(4)
    assert auto_mark("mcq_multi", {}, OPTS, {"selected": ["B"]}, None, D(4)) == 0
    partial = {"scoring": "partial"}
    assert auto_mark("mcq_multi", partial, OPTS, {"selected": ["B"]}, None, D(4)) == D("2.00")
    # A wrong choice cancels a right one and the score never goes below zero.
    assert auto_mark("mcq_multi", partial, OPTS, {"selected": ["B", "A"]}, None, D(4)) == D("0.00")
    assert auto_mark("mcq_multi", partial, OPTS, {"selected": ["A", "D"]}, None, D(4)) == D("0.00")


def test_ordering_exact_and_partial():
    assert auto_mark("ordering", {}, OPTS, {"order": ["A", "B", "C", "D"]}, None, D(4)) == D(4)
    assert auto_mark("ordering", {}, OPTS, {"order": ["B", "A", "C", "D"]}, None, D(4)) == 0
    assert auto_mark("ordering", {"scoring": "partial"}, OPTS, {"order": ["B", "A", "C", "D"]}, None, D(4)) == D("2.00")


def test_matching_is_case_and_space_insensitive():
    key = {"pairs": [["Ohm", "Resistance"], ["Volt", "Potential difference"]]}
    ans = {"pairs": {"ohm": "resistance", "Volt": "potential   difference"}}
    assert auto_mark("matching", key, [], ans, None, D(4)) == D("4.00")
    assert auto_mark("matching", key, [], {"pairs": {"Ohm": "Resistance"}}, None, D(4)) == D("2.00")


def test_numeric_tolerance_units_and_decimal_comma():
    key = {"value": 8.19, "tolerance": 0.01, "units": ["cm"], "unit_factors": {"mm": 0.1}}
    assert auto_mark("numeric", key, [], {"value": "8,19", "unit": "cm"}, None, D(5)) == D(5)
    assert auto_mark("numeric", key, [], {"value": "81.9", "unit": "mm"}, None, D(5)) == D(5)
    assert auto_mark("numeric", key, [], {"value": "8.19", "unit": "m"}, None, D(5)) == 0
    assert auto_mark("numeric", key, [], {"value": "8.25", "unit": "cm"}, None, D(5)) == 0
    pct = {"value": 200, "tolerance": 5, "tolerance_kind": "pct"}
    assert auto_mark("numeric", pct, [], {"value": "209"}, None, D(1)) == D(1)
    assert auto_mark("numeric", pct, [], {"value": "abc"}, None, D(1)) == 0


def test_parse_number_handles_south_african_formats():
    assert parse_number("1 234,5") == D("1234.5")
    assert parse_number("0,25") == D("0.25")
    assert parse_number("12.5") == D("12.5")
    assert parse_number("") is None and parse_number(None) is None


def test_fill_blank_and_short_answer():
    key = {"blanks": [["volt", "V"], ["ampere", "A"]]}
    assert auto_mark("fill_blank", key, [], {"blanks": ["Volt", "amp"]}, None, D(2)) == D("1.00")
    short = {"accepted": ["Nelson Mandela"]}
    assert auto_mark("short", short, [], None, "nelson  mandela", D(1)) == D(1)
    assert auto_mark("short", {"accepted": ["x"], "manual": True}, [], None, "x", D(1)) is None
    assert auto_mark("long", {}, [], {"html": "<p>essay</p>"}, None, D(10)) is None


@given(st.lists(st.uuids().map(str), min_size=1, max_size=60, unique=True), st.integers(1, 6), st.integers(0, 10_000))
def test_allocation_is_balanced_and_reproducible(scripts, n_markers, seed):
    markers = [f"m{i}" for i in range(n_markers)]
    a = allocate(scripts, markers, seed)
    assert a == allocate(list(reversed(scripts)), markers, seed)
    counts = [list(a.values()).count(m) for m in markers]
    assert set(a) == set(scripts) and max(counts) - min(counts) <= 1


def test_second_marker_is_never_the_first():
    for seed in range(50):
        assert second_marker_for("m1", ["m1", "m2", "m3"], seed) in {"m2", "m3"}
    assert second_marker_for("m1", ["m1"], 1) is None


def test_second_marking_sample_rounds_up():
    ids = [str(i) for i in range(21)]
    assert len(second_marking_sample(ids, 10, 3)) == 3
    assert second_marking_sample(ids, 0, 3) == []


def test_discrepancies_by_item_and_by_script():
    mx = {"q1": D(10), "q2": D(10)}
    out = find_discrepancies({"q1": D(8), "q2": D(5)}, {"q1": D(5), "q2": D(5)}, mx, D(20), D(5))
    assert [(d.paper_item_id, d.first, d.second) for d in out] == [("q1", D(8), D(5))]
    # Small per-item differences that add up past the script limit are caught on the total.
    out = find_discrepancies({"q1": D(7), "q2": D(7)}, {"q1": D(5), "q2": D(5)}, mx, D(25), D(3))
    assert len(out) == 1 and out[0].paper_item_id is None


def test_moderation_sample_includes_extremes_borderline_and_fail():
    scores = {f"s{i:02}": D(i * 2) for i in range(30)}  # 0..58 out of 60
    sample = dict(moderation_sample(scores, D(60), D(50), 10, 5, D(5), seed=7))
    assert sample["s29"] == "highest" and sample["s00"] == "lowest"
    assert "borderline" in sample.values() and "fail" in sample.values()
    assert len(sample) == 5
    assert sample == dict(moderation_sample(scores, D(60), D(50), 10, 5, D(5), seed=7))


def test_validate_mark_range_and_rubric():
    crit = {"c1": {"criterion": "Method", "levels": [{"label": "Good", "marks": 3}, {"label": "Weak", "marks": 1}]}}
    assert validate_mark(D(3), D(5), [{"criterion_id": "c1", "level": "Good"}], crit) == []
    assert validate_mark(D(6), D(5), None, None)
    assert validate_mark(D(1), D(5), [{"criterion_id": "c1", "level": "Excellent"}], crit)
