from __future__ import annotations

from bot.services.achievements import ACHIEVEMENTS, _has_consecutive_days, format_achievements_list


def test_every_achievement_has_required_fields():
    for key, info in ACHIEVEMENTS.items():
        assert "emoji" in info and info["emoji"]
        assert "name" in info and info["name"]
        assert "description" in info and info["description"]


def test_has_consecutive_days_true_case():
    assert _has_consecutive_days(["2026-06-15", "2026-06-16"]) is True


def test_has_consecutive_days_false_for_gap():
    assert _has_consecutive_days(["2026-06-10", "2026-06-15"]) is False


def test_has_consecutive_days_handles_unsorted_input():
    assert _has_consecutive_days(["2026-06-16", "2026-06-01", "2026-06-15"]) is True


def test_has_consecutive_days_empty_or_single():
    assert _has_consecutive_days([]) is False
    assert _has_consecutive_days(["2026-06-15"]) is False


def test_has_consecutive_days_ignores_malformed_entries():
    assert _has_consecutive_days(["not-a-date", "2026-06-15", "2026-06-16"]) is True


def test_format_achievements_list_empty():
    text = format_achievements_list([])
    assert "немає досягнень" in text


def test_format_achievements_list_known_keys():
    text = format_achievements_list(["first_test", "five_tests"])
    assert ACHIEVEMENTS["first_test"]["name"] in text
    assert ACHIEVEMENTS["five_tests"]["name"] in text


def test_format_achievements_list_ignores_unknown_key():
    # Should not raise even if a stale/unknown key sneaks in
    text = format_achievements_list(["first_test", "totally_made_up_key"])
    assert ACHIEVEMENTS["first_test"]["name"] in text
