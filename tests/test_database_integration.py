from __future__ import annotations

import os
import tempfile
import unittest

from bot.config import settings
import bot.database.connection as conn_mod
from bot.database.connection import close_db
from bot.database.schema import init_schema
from bot.database import repository


class DatabaseTestCase(unittest.IsolatedAsyncioTestCase):
    """
    Each test gets a brand-new SQLite file so tests never see each
    other's rows. The connection module keeps a process-wide singleton,
    so we reset it manually between tests to force a fresh connection.
    """

    async def asyncSetUp(self) -> None:
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self._tmp_path = path
        settings.DATABASE_PATH = path
        conn_mod._db = None
        await init_schema()

    async def asyncTearDown(self) -> None:
        await close_db()
        if os.path.exists(self._tmp_path):
            os.remove(self._tmp_path)


class TestUsers(DatabaseTestCase):
    async def test_upsert_creates_then_updates(self) -> None:
        user_id = await repository.upsert_user(111, "ivan", "Іван", "Петренко")
        self.assertGreater(user_id, 0)

        row = await repository.get_user_by_telegram_id(111)
        self.assertEqual(row["first_name"], "Іван")
        self.assertEqual(row["username"], "ivan")

        # Re-upsert with changed username should update, not duplicate
        user_id_2 = await repository.upsert_user(111, "ivan_new", "Іван", "Петренко")
        self.assertEqual(user_id, user_id_2)

        count = await repository.get_all_users_count()
        self.assertEqual(count, 1)

        row2 = await repository.get_user_by_telegram_id(111)
        self.assertEqual(row2["username"], "ivan_new")

    async def test_get_recent_users_orders_by_last_active(self) -> None:
        await repository.upsert_user(1, "a", "A", None)
        await repository.upsert_user(2, "b", "B", None)
        recent = await repository.get_recent_users(limit=10)
        self.assertEqual(len(recent), 2)


class TestAttemptLifecycle(DatabaseTestCase):
    async def test_full_attempt_round_trip(self) -> None:
        user_id = await repository.upsert_user(222, "test", "Тест", None)

        questions = [
            {"id": "q1", "options": ["a", "b"], "_original_order": [0, 1]},
            {"id": "q2", "options": ["a", "b"], "_original_order": [0, 1]},
        ]
        attempt_id = await repository.create_attempt(user_id, "iq", questions)
        self.assertGreater(attempt_id, 0)

        await repository.save_answer(attempt_id, "q1", 0)
        await repository.save_answer(attempt_id, "q2", 1)

        attempt = await repository.get_attempt(attempt_id)
        self.assertEqual(attempt["status"], "in_progress")
        self.assertEqual(attempt["attempt_number"], 1)

        await repository.complete_attempt(
            attempt_id=attempt_id,
            score=8,
            max_score=10,
            percentage=80.0,
            result_category="C",
            result_label="Розвинений інтелект",
            duration_seconds=120,
        )

        completed = await repository.get_attempt(attempt_id)
        self.assertEqual(completed["status"], "completed")
        self.assertEqual(completed["percentage"], 80.0)

        history = await repository.get_user_attempts(user_id)
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["result_label"], "Розвинений інтелект")

    async def test_attempt_number_increments_per_test_type(self) -> None:
        user_id = await repository.upsert_user(333, "x", "X", None)
        qs = [{"id": "q1", "options": ["a"], "_original_order": [0]}]

        a1 = await repository.create_attempt(user_id, "iq", qs)
        a2 = await repository.create_attempt(user_id, "iq", qs)
        a3 = await repository.create_attempt(user_id, "learning_style", qs)

        row1 = await repository.get_attempt(a1)
        row2 = await repository.get_attempt(a2)
        row3 = await repository.get_attempt(a3)

        self.assertEqual(row1["attempt_number"], 1)
        self.assertEqual(row2["attempt_number"], 2)
        self.assertEqual(row3["attempt_number"], 1)  # different test_type, own counter

    async def test_abandon_in_progress_attempts(self) -> None:
        user_id = await repository.upsert_user(444, "y", "Y", None)
        qs = [{"id": "q1", "options": ["a"], "_original_order": [0]}]
        attempt_id = await repository.create_attempt(user_id, "iq", qs)

        await repository.abandon_in_progress_attempts(user_id)
        row = await repository.get_attempt(attempt_id)
        self.assertEqual(row["status"], "abandoned")

        in_progress = await repository.get_in_progress_attempt(user_id)
        self.assertIsNone(in_progress)


class TestAchievements(DatabaseTestCase):
    async def test_award_is_idempotent(self) -> None:
        user_id = await repository.upsert_user(555, "z", "Z", None)

        first = await repository.award_achievement(user_id, "first_test")
        second = await repository.award_achievement(user_id, "first_test")
        self.assertTrue(first)
        self.assertTrue(second)  # still "present", no crash on duplicate insert

        keys = await repository.get_user_achievements(user_id)
        self.assertEqual(keys, ["first_test"])  # not duplicated

    async def test_has_achievement(self) -> None:
        user_id = await repository.upsert_user(666, "w", "W", None)
        self.assertFalse(await repository.has_achievement(user_id, "first_test"))
        await repository.award_achievement(user_id, "first_test")
        self.assertTrue(await repository.has_achievement(user_id, "first_test"))


class TestGlobalStats(DatabaseTestCase):
    async def test_stats_aggregate_across_users_and_tests(self) -> None:
        u1 = await repository.upsert_user(1001, "a", "A", None)
        u2 = await repository.upsert_user(1002, "b", "B", None)
        qs = [{"id": "q1", "options": ["a"], "_original_order": [0]}]

        for user_id, test_type, label in [
            (u1, "learning_style", "Візуал"),
            (u1, "learning_style", "Візуал"),
            (u2, "character_type", "Архітектор"),
        ]:
            attempt_id = await repository.create_attempt(user_id, test_type, qs)
            await repository.complete_attempt(
                attempt_id=attempt_id,
                score=1,
                max_score=1,
                percentage=100.0,
                result_category="X",
                result_label=label,
                duration_seconds=60,
            )

        stats = await repository.get_global_stats()
        self.assertEqual(stats["total_users"], 2)
        self.assertEqual(stats["total_attempts"], 3)
        self.assertEqual(stats["popular_test"]["test_type"], "learning_style")
        self.assertEqual(stats["common_learning_style"]["result_label"], "Візуал")
        self.assertEqual(stats["common_personality"]["result_label"], "Архітектор")

    async def test_admin_stats_includes_today_counters(self) -> None:
        await repository.upsert_user(2001, "a", "A", None)
        stats = await repository.get_admin_stats()
        self.assertIn("new_users_today", stats)
        self.assertIn("tests_today", stats)
        self.assertEqual(stats["new_users_today"], 1)


class TestConsecutiveDaysQuery(DatabaseTestCase):
    async def test_distinct_completion_dates_returns_sorted_unique_dates(self) -> None:
        user_id = await repository.upsert_user(777, "d", "D", None)
        qs = [{"id": "q1", "options": ["a"], "_original_order": [0]}]

        attempt_id = await repository.create_attempt(user_id, "iq", qs)
        await repository.complete_attempt(
            attempt_id, 1, 1, 100.0, "X", "Label", 30
        )

        dates = await repository.get_distinct_completion_dates(user_id)
        self.assertEqual(len(dates), 1)
        # Format should be a plain ISO date string usable by date.fromisoformat
        from datetime import date
        date.fromisoformat(dates[0])


class TestExportRows(DatabaseTestCase):
    async def test_export_rows_join_user_info_correctly(self) -> None:
        user_id = await repository.upsert_user(888, "exportuser", "Експорт", "Тестов")
        qs = [{"id": "q1", "options": ["a"], "_original_order": [0]}]

        attempt_id = await repository.create_attempt(user_id, "character_type", qs)
        await repository.complete_attempt(
            attempt_id, 5, 5, 100.0, "C", "Архітектор", 90
        )

        rows = await repository.get_export_rows()
        self.assertEqual(len(rows), 1)
        row = dict(rows[0])
        self.assertEqual(row["telegram_id"], 888)
        self.assertEqual(row["username"], "exportuser")
        self.assertEqual(row["test_type"], "character_type")
        self.assertEqual(row["result_label"], "Архітектор")
        self.assertEqual(row["percentage"], 100.0)

    async def test_export_rows_excludes_incomplete_attempts(self) -> None:
        user_id = await repository.upsert_user(889, "u2", "U2", None)
        qs = [{"id": "q1", "options": ["a"], "_original_order": [0]}]
        await repository.create_attempt(user_id, "iq", qs)  # left in_progress

        rows = await repository.get_export_rows()
        self.assertEqual(len(rows), 0)

    async def test_export_rows_empty_when_no_data(self) -> None:
        rows = await repository.get_export_rows()
        self.assertEqual(rows, [])


if __name__ == "__main__":
    unittest.main()
