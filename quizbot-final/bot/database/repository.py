from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

import aiosqlite
from bot.database.connection import execute, fetchall, fetchone, fetchval, insert, get_db


# ── USERS ────────────────────────────────────────────────────────

async def upsert_user(
    telegram_id: int,
    username: str | None,
    first_name: str,
    last_name: str | None,
) -> int:
    db = await get_db()
    cursor = await db.execute(
        """
        INSERT INTO users (telegram_id, username, first_name, last_name)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(telegram_id) DO UPDATE SET
            username = excluded.username,
            first_name = excluded.first_name,
            last_name = excluded.last_name,
            last_active = CURRENT_TIMESTAMP
        RETURNING id
        """,
        (telegram_id, username, first_name, last_name),
    )
    row = await cursor.fetchone()
    await db.commit()
    return row[0] if row else 0


async def get_user_by_telegram_id(telegram_id: int) -> aiosqlite.Row | None:
    return await fetchone(
        "SELECT * FROM users WHERE telegram_id = ?", (telegram_id,)
    )


async def get_user_language(telegram_id: int) -> str | None:
    """None means the user has never picked a language yet."""
    row = await fetchone(
        "SELECT language FROM users WHERE telegram_id = ?", (telegram_id,)
    )
    return row["language"] if row else None


async def set_user_language(telegram_id: int, language: str) -> None:
    await execute(
        "UPDATE users SET language = ? WHERE telegram_id = ?",
        (language, telegram_id),
    )


async def get_user_stats(user_id: int) -> dict[str, Any]:
    total = await fetchval(
        "SELECT COUNT(*) FROM test_attempts WHERE user_id = ? AND status = 'completed'",
        (user_id,),
        default=0,
    )
    avg_pct = await fetchval(
        "SELECT AVG(percentage) FROM test_attempts WHERE user_id = ? AND status = 'completed'",
        (user_id,),
        default=0.0,
    )
    best_pct = await fetchval(
        "SELECT MAX(percentage) FROM test_attempts WHERE user_id = ? AND status = 'completed'",
        (user_id,),
        default=0.0,
    )
    last_attempt = await fetchone(
        """
        SELECT test_type, result_label, result_category, percentage, completed_at
        FROM test_attempts
        WHERE user_id = ? AND status = 'completed'
        ORDER BY completed_at DESC
        LIMIT 1
        """,
        (user_id,),
    )
    fav_test = await fetchone(
        """
        SELECT test_type, COUNT(*) as cnt
        FROM test_attempts
        WHERE user_id = ? AND status = 'completed'
        GROUP BY test_type
        ORDER BY cnt DESC
        LIMIT 1
        """,
        (user_id,),
    )
    return {
        "total_completed": total or 0,
        "avg_percentage": round(avg_pct or 0.0, 1),
        "best_percentage": round(best_pct or 0.0, 1),
        "last_attempt": dict(last_attempt) if last_attempt else None,
        "favorite_test": dict(fav_test) if fav_test else None,
    }


async def get_all_users_count() -> int:
    return await fetchval("SELECT COUNT(*) FROM users", default=0)


async def get_recent_users(limit: int = 10) -> list[aiosqlite.Row]:
    return await fetchall(
        "SELECT * FROM users ORDER BY last_active DESC LIMIT ?", (limit,)
    )


# ── TEST ATTEMPTS ─────────────────────────────────────────────────

async def create_attempt(
    user_id: int,
    test_type: str,
    questions: list[dict],
) -> int:
    attempt_number = await fetchval(
        "SELECT COUNT(*) + 1 FROM test_attempts WHERE user_id = ? AND test_type = ?",
        (user_id, test_type),
        default=1,
    )
    return await insert(
        """
        INSERT INTO test_attempts
            (user_id, test_type, status, questions_json, questions_count, attempt_number)
        VALUES (?, ?, 'in_progress', ?, ?, ?)
        """,
        (user_id, test_type, json.dumps(questions, ensure_ascii=False), len(questions), attempt_number),
    )


async def save_answer(attempt_id: int, question_id: str, answer_index: int) -> None:
    row = await fetchone(
        "SELECT answers_json FROM test_attempts WHERE id = ?", (attempt_id,)
    )
    if not row:
        return
    answers = json.loads(row["answers_json"] or "{}")
    answers[question_id] = answer_index
    await execute(
        "UPDATE test_attempts SET answers_json = ? WHERE id = ?",
        (json.dumps(answers, ensure_ascii=False), attempt_id),
    )


async def complete_attempt(
    attempt_id: int,
    score: float,
    max_score: float,
    percentage: float,
    result_category: str,
    result_label: str,
    duration_seconds: int,
) -> None:
    await execute(
        """
        UPDATE test_attempts SET
            status = 'completed',
            score = ?,
            max_score = ?,
            percentage = ?,
            result_category = ?,
            result_label = ?,
            duration_seconds = ?,
            completed_at = CURRENT_TIMESTAMP
        WHERE id = ?
        """,
        (score, max_score, percentage, result_category, result_label, duration_seconds, attempt_id),
    )


async def get_attempt(attempt_id: int) -> aiosqlite.Row | None:
    return await fetchone(
        "SELECT * FROM test_attempts WHERE id = ?", (attempt_id,)
    )


async def get_user_attempts(user_id: int, limit: int = 20) -> list[aiosqlite.Row]:
    return await fetchall(
        """
        SELECT * FROM test_attempts
        WHERE user_id = ? AND status = 'completed'
        ORDER BY completed_at DESC
        LIMIT ?
        """,
        (user_id, limit),
    )


async def get_in_progress_attempt(user_id: int) -> aiosqlite.Row | None:
    return await fetchone(
        """
        SELECT * FROM test_attempts
        WHERE user_id = ? AND status = 'in_progress'
        ORDER BY started_at DESC
        LIMIT 1
        """,
        (user_id,),
    )


async def abandon_in_progress_attempts(user_id: int) -> None:
    await execute(
        "UPDATE test_attempts SET status = 'abandoned' WHERE user_id = ? AND status = 'in_progress'",
        (user_id,),
    )


# ── ACHIEVEMENTS ──────────────────────────────────────────────────

async def award_achievement(user_id: int, key: str) -> bool:
    """Returns True if the achievement was newly awarded."""
    try:
        await execute(
            "INSERT OR IGNORE INTO user_achievements (user_id, achievement_key) VALUES (?, ?)",
            (user_id, key),
        )
        check = await fetchone(
            "SELECT id FROM user_achievements WHERE user_id = ? AND achievement_key = ?",
            (user_id, key),
        )
        return check is not None
    except Exception:
        return False


async def get_user_achievements(user_id: int) -> list[str]:
    rows = await fetchall(
        "SELECT achievement_key FROM user_achievements WHERE user_id = ? ORDER BY earned_at",
        (user_id,),
    )
    return [r["achievement_key"] for r in rows]


async def has_achievement(user_id: int, key: str) -> bool:
    row = await fetchone(
        "SELECT id FROM user_achievements WHERE user_id = ? AND achievement_key = ?",
        (user_id, key),
    )
    return row is not None


async def get_distinct_completion_dates(user_id: int) -> list[str]:
    rows = await fetchall(
        """
        SELECT DISTINCT DATE(completed_at) as d
        FROM test_attempts
        WHERE user_id = ? AND status = 'completed'
        ORDER BY d
        """,
        (user_id,),
    )
    return [r["d"] for r in rows if r["d"]]


# ── GLOBAL STATS ──────────────────────────────────────────────────

async def get_global_stats() -> dict[str, Any]:
    total_users = await fetchval("SELECT COUNT(*) FROM users", default=0)
    total_attempts = await fetchval(
        "SELECT COUNT(*) FROM test_attempts WHERE status = 'completed'", default=0
    )
    avg_duration = await fetchval(
        "SELECT AVG(duration_seconds) FROM test_attempts WHERE status = 'completed' AND duration_seconds > 0",
        default=0.0,
    )
    popular_test = await fetchone(
        """
        SELECT test_type, COUNT(*) as cnt
        FROM test_attempts WHERE status = 'completed'
        GROUP BY test_type
        ORDER BY cnt DESC
        LIMIT 1
        """,
    )
    common_learning_style = await fetchone(
        """
        SELECT result_category, result_label, COUNT(*) as cnt
        FROM test_attempts
        WHERE status = 'completed' AND test_type = 'learning_style' AND result_category IS NOT NULL
        GROUP BY result_category
        ORDER BY cnt DESC
        LIMIT 1
        """,
    )
    common_personality = await fetchone(
        """
        SELECT result_category, result_label, COUNT(*) as cnt
        FROM test_attempts
        WHERE status = 'completed' AND test_type = 'character_type' AND result_category IS NOT NULL
        GROUP BY result_category
        ORDER BY cnt DESC
        LIMIT 1
        """,
    )
    return {
        "total_users": total_users or 0,
        "total_attempts": total_attempts or 0,
        "avg_duration_seconds": int(avg_duration or 0),
        "popular_test": dict(popular_test) if popular_test else None,
        "common_learning_style": dict(common_learning_style) if common_learning_style else None,
        "common_personality": dict(common_personality) if common_personality else None,
    }


async def get_admin_stats() -> dict[str, Any]:
    base = await get_global_stats()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    new_today = await fetchval(
        "SELECT COUNT(*) FROM users WHERE DATE(created_at) = ?", (today,), default=0
    )
    tests_today = await fetchval(
        "SELECT COUNT(*) FROM test_attempts WHERE status = 'completed' AND DATE(completed_at) = ?",
        (today,),
        default=0,
    )
    base["new_users_today"] = new_today or 0
    base["tests_today"] = tests_today or 0
    return base


async def get_export_rows() -> list[aiosqlite.Row]:
    """All completed attempts joined with basic user info, for CSV export."""
    return await fetchall(
        """
        SELECT
            u.telegram_id,
            u.username,
            u.first_name,
            ta.test_type,
            ta.result_label,
            ta.result_category,
            ta.percentage,
            ta.score,
            ta.max_score,
            ta.duration_seconds,
            ta.attempt_number,
            ta.completed_at
        FROM test_attempts ta
        JOIN users u ON u.id = ta.user_id
        WHERE ta.status = 'completed'
        ORDER BY ta.completed_at DESC
        """
    )
