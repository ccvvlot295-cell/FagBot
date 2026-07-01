from __future__ import annotations

import random

import pytest

from bot.data import ALL_TESTS
from bot.data.learning_style import LEARNING_STYLE_TEST
from bot.data.character_type import CHARACTER_TYPE_TEST
from bot.data.iq_test import IQ_TEST
from bot.services.quiz_engine import calculate_result, get_session_questions

TYPE_COUNT_TESTS = [LEARNING_STYLE_TEST, CHARACTER_TYPE_TEST]


@pytest.mark.parametrize("test", TYPE_COUNT_TESTS, ids=lambda t: t["id"])
def test_question_ids_are_unique(test):
    ids = [q["id"] for q in test["questions"]]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("test", TYPE_COUNT_TESTS, ids=lambda t: t["id"])
def test_options_and_types_same_length(test):
    for q in test["questions"]:
        assert len(q["options"]) == len(q["types"]), q["id"]


@pytest.mark.parametrize("test", TYPE_COUNT_TESTS, ids=lambda t: t["id"])
def test_all_type_codes_map_to_a_known_result(test):
    valid = set(test["results"].keys())
    for q in test["questions"]:
        for t in q["types"]:
            base = t[:-4] if t.endswith("_neg") else t
            assert base in valid, f"{q['id']}: unknown type code {t!r}"


@pytest.mark.parametrize("test", TYPE_COUNT_TESTS, ids=lambda t: t["id"])
def test_pool_has_enough_questions_for_one_session(test):
    assert test["questions_per_session"] <= len(test["questions"])


@pytest.mark.parametrize("test", [LEARNING_STYLE_TEST, CHARACTER_TYPE_TEST, IQ_TEST], ids=lambda t: t["id"])
def test_minimum_pool_size_for_variety(test):
    # Spec requires 60-80+ unique questions per test so repeated attempts feel fresh
    assert len(test["questions"]) >= 60


def test_iq_question_ids_unique():
    ids = [q["id"] for q in IQ_TEST["questions"]]
    assert len(ids) == len(set(ids))


def test_iq_correct_index_within_bounds():
    for q in IQ_TEST["questions"]:
        assert 0 <= q["correct"] < len(q["options"]), q["id"]


def test_iq_points_are_positive():
    for q in IQ_TEST["questions"]:
        assert q.get("points", 1) > 0, q["id"]


def test_iq_score_ranges_cover_0_to_100_contiguously():
    ranges = sorted(IQ_TEST["score_ranges"], key=lambda r: r["min_pct"])
    assert ranges[0]["min_pct"] == 0
    assert ranges[-1]["max_pct"] == 100
    prev_max = ranges[0]["max_pct"]
    for r in ranges[1:]:
        assert r["min_pct"] == prev_max + 1, "gap or overlap in score_ranges"
        prev_max = r["max_pct"]


def test_iq_perfect_score_always_reaches_top_tier():
    """
    Regression test: result tiers must be percentage-based, not absolute
    point thresholds, because a 15-of-75 random draw makes high absolute
    point totals statistically rare. A perfect scorer must always land
    in the top tier regardless of which questions were drawn.
    """
    random.seed(123)
    top_label = max(IQ_TEST["score_ranges"], key=lambda r: r["max_pct"])["label"]

    for _ in range(200):
        session_qs = get_session_questions("iq")
        answers = {}
        for q in session_qs:
            original_order = q["_original_order"]
            displayed_idx = original_order.index(q["correct"])
            answers[q["id"]] = displayed_idx

        result = calculate_result("iq", session_qs, answers)
        assert result["percentage"] == 100.0
        assert result["label"] == top_label


def test_iq_zero_score_lands_in_bottom_tier():
    random.seed(456)
    bottom_label = min(IQ_TEST["score_ranges"], key=lambda r: r["min_pct"])["label"]
    session_qs = get_session_questions("iq")

    answers = {}
    for q in session_qs:
        original_order = q["_original_order"]
        correct_displayed_idx = original_order.index(q["correct"])
        # pick any wrong option
        wrong_idx = next(i for i in range(len(q["options"])) if i != correct_displayed_idx)
        answers[q["id"]] = wrong_idx

    result = calculate_result("iq", session_qs, answers)
    assert result["percentage"] == 0.0
    assert result["label"] == bottom_label


@pytest.mark.parametrize("test_id", list(ALL_TESTS.keys()))
def test_session_sampling_is_randomized_and_sized_correctly(test_id):
    test = ALL_TESTS[test_id]
    session = get_session_questions(test_id)
    assert len(session) == test["questions_per_session"]
    # All sampled questions must come from the original pool
    pool_ids = {q["id"] for q in test["questions"]}
    assert all(q["id"] in pool_ids for q in session)
    # No duplicates within a single session
    session_ids = [q["id"] for q in session]
    assert len(session_ids) == len(set(session_ids))


@pytest.mark.parametrize("test_id", list(ALL_TESTS.keys()))
def test_session_options_are_shuffled_with_recoverable_mapping(test_id):
    session = get_session_questions(test_id)
    for q in session:
        original = q["_original_order"]
        assert len(original) == len(q["options"])
        assert sorted(original) == list(range(len(original)))
