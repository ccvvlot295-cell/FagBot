from __future__ import annotations

import asyncio
import aiosqlite
import structlog
from bot.config import settings

logger = structlog.get_logger(__name__)

_db: aiosqlite.Connection | None = None
_lock = asyncio.Lock()


async def get_db() -> aiosqlite.Connection:
    global _db
    async with _lock:
        if _db is None:
            _db = await aiosqlite.connect(settings.DATABASE_PATH, timeout=30)
            _db.row_factory = aiosqlite.Row
            await _db.execute("PRAGMA journal_mode=WAL")
            await _db.execute("PRAGMA synchronous=NORMAL")
            await _db.execute("PRAGMA foreign_keys=ON")
            await _db.execute("PRAGMA cache_size=-32000")
            await _db.execute("PRAGMA temp_store=MEMORY")
            logger.info("database_connected", path=settings.DATABASE_PATH)
    return _db


async def close_db() -> None:
    global _db
    if _db is not None:
        await _db.close()
        _db = None
        logger.info("database_closed")


async def execute(query: str, params: tuple = ()) -> None:
    db = await get_db()
    await db.execute(query, params)
    await db.commit()


async def fetchone(query: str, params: tuple = ()) -> aiosqlite.Row | None:
    db = await get_db()
    async with db.execute(query, params) as cursor:
        return await cursor.fetchone()


async def fetchall(query: str, params: tuple = ()) -> list[aiosqlite.Row]:
    db = await get_db()
    async with db.execute(query, params) as cursor:
        return await cursor.fetchall()


async def fetchval(query: str, params: tuple = (), default=None):
    row = await fetchone(query, params)
    if row is None:
        return default
    return row[0]


async def insert(query: str, params: tuple = ()) -> int:
    db = await get_db()
    cursor = await db.execute(query, params)
    await db.commit()
    return cursor.lastrowid or 0
