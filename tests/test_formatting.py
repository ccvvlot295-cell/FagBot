from __future__ import annotations

import sqlite3

from bot.utils.formatting import (
    escape_html,
    fmt_about,
    fmt_global_stats,
    fmt_history,
    fmt_question,
    fmt_result,
    fmt_test_intro,
    fmt_user_stats,
)


def test_escape_html_order_does_not_double_escape():
    # Regression: & must be escaped BEFORE < and >, otherwise the &
    # introduced by escaping < or > gets re-escaped into &amp;lt; etc.
    assert escape_html("<script>") == "&lt;script&gt;"
    assert escape_html("Tom & Jerry") == "Tom &amp; Jerry"
    assert escape_html("<b>&</b>") == "&lt;b&gt;&amp;&lt;/b&gt;"


def test_fmt_test_intro_for_all_tests():
    for test_id in ("learning_style", "character_type", "iq"):
        text = fmt_test_intro(test_id)
        assert "<b>" in text
        assert "Почати" in text


def test_fmt_question_contains_progress_and_text():
    text = fmt_question("📚 Стиль навчання", "Тестове запитання?", options=["Варіант А", "Варіант Б", "Варіант В", "Варіант Г"], current=3, total=15)
    assert "3" in text and "15" in text
    assert "Тестове запитання?" in text


def test_fmt_result_type_count_style():
    result = {
        "category": "V",
        "label": "Візуал",
        "emoji": "👁️",
        "description": "Опис результату",
        "strengths": ["Сила 1", "Сила 2"],
        "growth": ["Зростання 1"],
        "score": 5,
        "max_score": 15,
        "percentage": 73.3,
    }
    text = fmt_result(result, "learning_style", attempt_number=2, duration_seconds=185, newly_earned=[])
    assert "Візуал" in text
    assert "73%" in text or "73" in text
    assert "Спроба №2" in text
    assert "3 хв" in text


def test_fmt_result_iq_style_shows_correct_count_not_percentage_label():
    result = {
        "category": "Високий інтелект",
        "label": "Високий інтелект",
        "emoji": "🏆",
        "iq_range": "125+",
        "description": "Опис",
        "strengths": [],
        "growth": [],
        "score": 12,
        "max_score": 15,
        "percentage": 80.0,
    }
    text = fmt_result(result, "iq", attempt_number=1, duration_seconds=45, newly_earned=[])
    assert "12/15" in text
    assert "125+" in text
    assert "45 с" in text


def test_fmt_result_includes_new_achievements():
    result = {
        "category": "C", "label": "Архітектор", "emoji": "🏛️",
        "description": "д", "strengths": [], "growth": [],
        "score": 1, "max_score": 1, "percentage": 100.0,
    }
    earned = [{"emoji": "🎉", "name": "Перший крок", "description": "..."}]
    text = fmt_result(result, "character_type", 1, 30, earned)
    assert "Перший крок" in text
    assert "Нові досягнення" in text


def test_fmt_user_stats_zero_state():
    stats = {"total_completed": 0, "avg_percentage": 0.0, "best_percentage": 0.0,
             "last_attempt": None, "favorite_test": None}
    text = fmt_user_stats(stats, "Олена", achievements_count=0)
    assert "Олена" in text
    assert "не пройшли жодного тесту" in text


def test_fmt_user_stats_with_history():
    stats = {
        "total_completed": 4,
        "avg_percentage": 65.5,
        "best_percentage": 90.0,
        "last_attempt": {"test_type": "iq", "result_label": "Розвинений інтелект", "percentage": 73.0},
        "favorite_test": {"test_type": "learning_style", "cnt": 3},
    }
    text = fmt_user_stats(stats, "Олена", achievements_count=2)
    assert "4" in text
    assert "65.5" in text or "65" in text
    assert "Розвинений інтелект" in text


def test_fmt_user_stats_escapes_html_in_name():
    stats = {"total_completed": 0, "avg_percentage": 0.0, "best_percentage": 0.0,
             "last_attempt": None, "favorite_test": None}
    text = fmt_user_stats(stats, "<script>", achievements_count=0)
    assert "<script>" not in text
    assert "&lt;script&gt;" in text


def test_fmt_global_stats_with_breakdowns():
    stats = {
        "total_users": 1500,
        "total_attempts": 4200,
        "avg_duration_seconds": 185,
        "popular_test": {"test_type": "iq", "cnt": 2000},
        "common_learning_style": {"result_label": "Візуал", "cnt": 800},
        "common_personality": {"result_label": "Архітектор", "cnt": 600},
    }
    text = fmt_global_stats(stats)
    assert "1,500" in text or "1500" in text
    assert "Візуал" in text
    assert "Архітектор" in text


def test_fmt_global_stats_handles_missing_breakdowns():
    stats = {
        "total_users": 0,
        "total_attempts": 0,
        "avg_duration_seconds": 0,
        "popular_test": None,
        "common_learning_style": None,
        "common_personality": None,
    }
    text = fmt_global_stats(stats)
    assert "0" in text


def test_fmt_history_empty():
    text = fmt_history([])
    assert "порожня" in text


def test_fmt_history_with_real_sqlite_row_objects():
    """
    Regression guard: aiosqlite.Row (== sqlite3.Row) has no .get() method,
    unlike a plain dict. fmt_history must normalize rows internally so it
    never raises AttributeError when fed real DB rows.
    """
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    cur = conn.execute(
        """
        SELECT
            'iq' AS test_type,
            'Розвинений інтелект' AS result_label,
            73.0 AS percentage,
            95 AS duration_seconds,
            2 AS attempt_number
        """
    )
    rows = cur.fetchall()
    conn.close()

    text = fmt_history(rows)
    assert "Розвинений інтелект" in text
    assert "73%" in text
    assert "1:35" in text
    assert "#2" in text


def test_fmt_history_with_plain_dicts():
    attempts = [
        {
            "test_type": "learning_style",
            "result_label": "Візуал",
            "percentage": 86.7,
            "duration_seconds": 210,
            "attempt_number": 1,
        },
    ]
    text = fmt_history(attempts)
    assert "Візуал" in text
    assert "87%" in text
    assert "3:30" in text


def test_fmt_about_mentions_all_three_tests():
    text = fmt_about()
    assert "VARK" in text
    assert "Big Five" in text
    assert "IQ" in text
