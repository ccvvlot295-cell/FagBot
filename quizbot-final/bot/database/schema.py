from __future__ import annotations

import structlog
from bot.database.connection import get_db

logger = structlog.get_logger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    telegram_id INTEGER UNIQUE NOT NULL,
    username TEXT,
    first_name TEXT NOT NULL,
    last_name TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_active TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    language TEXT
);

CREATE INDEX IF NOT EXISTS idx_users_telegram_id ON users(telegram_id);

CREATE TABLE IF NOT EXISTS test_attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    test_type TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'in_progress',
    score REAL DEFAULT 0,
    max_score REAL DEFAULT 0,
    percentage REAL DEFAULT 0,
    result_category TEXT,
    result_label TEXT,
    questions_json TEXT,
    answers_json TEXT DEFAULT '{}',
    questions_count INTEGER DEFAULT 0,
    started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP,
    duration_seconds INTEGER,
    attempt_number INTEGER DEFAULT 1
);

CREATE INDEX IF NOT EXISTS idx_attempts_user_id ON test_attempts(user_id);
CREATE INDEX IF NOT EXISTS idx_attempts_type ON test_attempts(test_type);
CREATE INDEX IF NOT EXISTS idx_attempts_status ON test_attempts(status);

CREATE TABLE IF NOT EXISTS user_achievements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    achievement_key TEXT NOT NULL,
    earned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, achievement_key)
);

CREATE INDEX IF NOT EXISTS idx_achievements_user ON user_achievements(user_id);

CREATE TABLE IF NOT EXISTS schema_version (
    version INTEGER PRIMARY KEY,
    applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
"""


async def init_schema() -> None:
    db = await get_db()
    await db.executescript(SCHEMA)
    await db.commit()

    version = await _get_schema_version()
    if version < 1:
        await _apply_version_1()
    if version < 2:
        await _apply_version_2()

    logger.info("schema_initialized", version=await _get_schema_version())


async def _get_schema_version() -> int:
    db = await get_db()
    try:
        async with db.execute("SELECT MAX(version) FROM schema_version") as cur:
            row = await cur.fetchone()
            return row[0] if row and row[0] else 0
    except Exception:
        return 0


async def _apply_version_1() -> None:
    db = await get_db()
    await db.execute("INSERT OR IGNORE INTO schema_version (version) VALUES (1)")
    await db.commit()
    logger.info("schema_migration_applied", version=1)


async def _apply_version_2() -> None:
    """Bilingual (uk/ru) support: add `users.language`.

    NULL means "not chosen yet" -- that's what makes a brand-new user
    see the first-launch language picker. Pre-existing users (who only
    ever knew the Ukrainian-only bot) are backfilled to "uk" so nothing
    changes under them unannounced; they can switch anytime via
    Settings. No rows are deleted or rewritten otherwise -- zero data
    loss for old installs.
    """
    db = await get_db()
    try:
        await db.execute("ALTER TABLE users ADD COLUMN language TEXT")
    except Exception:
        pass  # column already present (fresh DB created via CREATE TABLE above)
    await db.execute("UPDATE users SET language = 'uk' WHERE language IS NULL")
    await db.execute("INSERT OR IGNORE INTO schema_version (version) VALUES (2)")
    await db.commit()
    logger.info("schema_migration_applied", version=2)
