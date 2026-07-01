from __future__ import annotations

import random
from typing import Any

from bot.data import ALL_TESTS
from bot.services import i18n


def get_session_questions(test_id: str, lang: str = "uk") -> list[dict]:
    """Select and shuffle a subset of questions for one session.

    `lang` only affects the *displayed* text/options (resolved once,
    up front, and snapshotted into the session) -- the canonical
    scoring fields (types / correct / points) always come from
    bot/data/*.py and never change with language.
    """
    test = ALL_TESTS[test_id]
    all_qs = test["questions"][:]
    n = test.get("questions_per_session", 15)
    selected = random.sample(all_qs, min(n, len(all_qs)))

    # Shuffle answer options (with correct index tracking for points-based tests)
    result = []
    for q in selected:
        q_copy = dict(q)
        text, options = i18n.localize_question(test_id, q, lang)
        q_copy["text"] = text
        q_copy["options"] = options
        shuffled = list(enumerate(q_copy["options"]))
        random.shuffle(shuffled)
        shuffled_indices, shuffled_opts = zip(*shuffled) if shuffled else ([], [])
        q_copy["options"] = list(shuffled_opts)
        q_copy["_original_order"] = list(shuffled_indices)
        result.append(q_copy)
    return result


def calculate_result(
    test_id: str, questions: list[dict], answers: dict[str, int], lang: str = "uk"
) -> dict[str, Any]:
    test = ALL_TESTS[test_id]
    scoring = test.get("scoring", "type_count")

    if scoring == "type_count":
        return _calc_type_count(test, questions, answers, lang)
    elif scoring == "points":
        return _calc_points(test, questions, answers, lang)
    return {}


def _calc_type_count(
    test: dict, questions: list[dict], answers: dict[str, int], lang: str = "uk"
) -> dict[str, Any]:
    type_scores: dict[str, float] = {}

    for q in questions:
        qid = q["id"]
        if qid not in answers:
            continue
        answer_idx = answers[qid]
        original_order = q.get("_original_order", list(range(len(q["options"]))))

        if answer_idx >= len(original_order):
            continue
        original_idx = original_order[answer_idx]

        types = q.get("types", [])
        if original_idx >= len(types):
            continue
        t = types[original_idx]

        if t.endswith("_neg"):
            base_t = t[:-4]
            type_scores[base_t] = type_scores.get(base_t, 0) - 1
        else:
            type_scores[t] = type_scores.get(t, 0) + 1

    # Pick dominant type (highest score, break ties by a fixed, deterministic order)
    priority = ["O", "C", "E", "A", "N", "V", "R", "K"]
    winning_type = max(
        type_scores,
        key=lambda t: (type_scores[t], -priority.index(t) if t in priority else 0),
        default="O",
    ) if type_scores else list(test.get("results", {}).keys())[0]

    # `winning_type` is the canonical, language-independent result code
    # (e.g. "V", "O") -- this is what gets persisted as result_category.
    # `display` resolves the human-readable text for the active language
    # (falling back to the live Ukrainian RESULTS dict if a locale file
    # is ever missing an entry).
    canonical_result = test["results"].get(winning_type, {})
    display = i18n.get_result(test["id"], winning_type, lang) or canonical_result

    score = type_scores.get(winning_type, 0)
    max_score = len(answers)
    percentage = round((score / max_score * 100) if max_score else 0, 1)
    percentage = max(0, min(100, percentage))

    return {
        "category": winning_type,
        "label": display.get("label", winning_type),
        "emoji": display.get("emoji", "🎯"),
        "description": display.get("description", ""),
        "strengths": display.get("strengths", []),
        "growth": display.get("growth", []),
        "score": score,
        "max_score": max_score,
        "percentage": percentage,
        "type_scores": type_scores,
    }


def _calc_points(
    test: dict, questions: list[dict], answers: dict[str, int], lang: str = "uk"
) -> dict[str, Any]:
    earned = 0
    max_pts = 0

    for q in questions:
        qid = q["id"]
        pts = q.get("points", 1)
        max_pts += pts
        if qid not in answers:
            continue
        answer_idx = answers[qid]
        original_order = q.get("_original_order", list(range(len(q["options"]))))
        if answer_idx >= len(original_order):
            continue
        original_idx = original_order[answer_idx]
        if original_idx == q.get("correct", -1):
            earned += pts

    percentage = round((earned / max_pts * 100) if max_pts else 0, 1)
    percentage = max(0.0, min(100.0, percentage))

    # Map percentage to result range — percentage-based so the top tier
    # stays fairly reachable regardless of which questions a session draws
    score_ranges = test.get("score_ranges", [])
    canonical_result = score_ranges[-1] if score_ranges else {}
    for r in score_ranges:
        if r["min_pct"] <= percentage <= r["max_pct"]:
            canonical_result = r
            break

    # `category` must be a clean, language-independent tier code (this
    # used to incorrectly store the Ukrainian label text itself, which
    # broke cross-language stats aggregation -- see repository.get_global_stats).
    category = canonical_result.get("key") or canonical_result.get("label", "")
    display = i18n.get_result(test["id"], category, lang) or canonical_result

    return {
        "category": category,
        "label": display.get("label", ""),
        "emoji": display.get("emoji", "🎯"),
        "iq_range": display.get("iq_range", ""),
        "description": display.get("description", ""),
        "strengths": display.get("strengths", []),
        "growth": display.get("growth", []),
        "score": earned,
        "max_score": max_pts,
        "percentage": percentage,
    }
