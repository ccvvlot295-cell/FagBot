from __future__ import annotations

import asyncio
import os
import signal
import traceback

import aiohttp
import structlog
from aiohttp import web
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import ErrorEvent

from bot.config import settings
from bot.database.connection import close_db
from bot.database.schema import init_schema
from bot.database.repository import (
    get_user_by_telegram_id,
    get_user_attempts,
    get_user_achievements,
    get_user_stats,
    get_global_stats,
    set_user_language,
)
from bot.handlers import admin, quiz, settings as settings_handlers, start
from bot.middleware.throttle import ThrottleMiddleware
from bot.middleware.user import UserMiddleware
from bot.services import health_monitor, i18n
from bot.services.achievements import ACHIEVEMENTS, get_all_achievements_localized, localized_achievement
from bot.utils.logging import setup_logging

logger = structlog.get_logger(__name__)

WEBAPP_DIR = os.path.join(os.path.dirname(__file__), "..", "webapp")


def create_dispatcher() -> Dispatcher:
    dp = Dispatcher(storage=MemoryStorage())
    dp.update.outer_middleware(ThrottleMiddleware(rate_limit=0.5))
    dp.update.outer_middleware(UserMiddleware())
    dp.include_router(start.router)
    dp.include_router(settings_handlers.router)
    dp.include_router(quiz.router)
    dp.include_router(admin.router)
    dp.errors.register(_global_error_handler)
    return dp


async def _global_error_handler(event: ErrorEvent) -> None:
    """
    Last-resort safety net: if any handler raises (DB hiccup, malformed
    callback, expired message, etc.), log it with full context and give
    the user a clear, friendly response instead of leaving a callback
    button's loading spinner stuck or a message silently unanswered.
    """
    logger.error(
        "unhandled_exception",
        error=str(event.exception),
        error_type=type(event.exception).__name__,
        update_id=event.update.update_id,
        traceback="".join(traceback.format_exception(event.exception)),
    )
    health_monitor.record_error(f"{type(event.exception).__name__}: {event.exception}")

    update = event.update
    lang = i18n.DEFAULT_LANGUAGE
    try:
        tg_user = None
        if update.callback_query:
            tg_user = update.callback_query.from_user
        elif update.message:
            tg_user = update.message.from_user
        if tg_user:
            from bot.database.repository import get_user_language
            lang = i18n.normalize_lang(await get_user_language(tg_user.id))
    except Exception:
        pass  # best-effort only -- never let language lookup mask the real error

    fallback_text = i18n.t(lang, "common.generic_error")
    try:
        if update.callback_query:
            await update.callback_query.answer(fallback_text, show_alert=True)
        elif update.message:
            await update.message.answer(fallback_text)
    except Exception as notify_exc:
        logger.warning("error_handler_notify_failed", error=str(notify_exc))


async def on_startup(bot: Bot) -> None:
    await init_schema()
    me = await bot.get_me()
    logger.info("bot_started", username=me.username, id=me.id)


async def on_shutdown(bot: Bot) -> None:
    await close_db()
    await bot.session.close()
    logger.info("bot_stopped")


async def _self_ping_loop() -> None:
    """
    Render Free Tier spins down web services after ~15 minutes without
    incoming HTTP traffic. Since Telegram long-polling generates only
    outbound traffic, the service can be killed mid-poll without this.
    Periodically hitting our own /ping endpoint keeps the dyno warm.
    """
    if not settings.SELF_PING_ENABLED:
        logger.info("self_ping_disabled")
        return

    webapp_url = settings.webapp_base_url
    if not webapp_url or webapp_url == "https://":
        logger.info("self_ping_skipped_no_url")
        return

    ping_url = f"{webapp_url}/ping"
    interval = max(60, settings.SELF_PING_INTERVAL_SECONDS)

    # Give the web server a moment to bind before the first ping
    await asyncio.sleep(30)

    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as session:
        while True:
            try:
                async with session.get(ping_url) as resp:
                    logger.debug("self_ping", status=resp.status)
            except Exception as exc:
                logger.warning("self_ping_failed", error=str(exc))
            await asyncio.sleep(interval)


# ── Web API for Mini App ─────────────────────────────────────────

async def handle_ping(request: web.Request) -> web.Response:
    return web.Response(text="ok")


async def handle_webapp_user(request: web.Request) -> web.Response:
    """Return user profile data for Mini App, localized in the user's
    stored language (the same `users.language` column the bot itself
    reads/writes -- this is what keeps bot and Mini App in sync)."""
    try:
        telegram_id_str = request.rel_url.query.get("telegram_id", "")
        if not telegram_id_str.isdigit():
            return web.json_response({"error": "invalid"}, status=400)
        telegram_id = int(telegram_id_str)

        user = await get_user_by_telegram_id(telegram_id)
        if not user:
            return web.json_response({"error": "not_found"}, status=404)

        lang = i18n.normalize_lang(user["language"])

        user_id = user["id"]
        stats = await get_user_stats(user_id)
        attempts = await get_user_attempts(user_id, limit=20)
        ach_keys = await get_user_achievements(user_id)

        attempts_list = []
        for a in attempts:
            category = a["result_category"]
            label = i18n.get_result_label(a["test_type"], category, lang) or a["result_label"]
            attempts_list.append({
                "test_type": a["test_type"],
                "result_label": label,
                "result_category": category,
                "percentage": a["percentage"],
                "score": a["score"],
                "max_score": a["max_score"],
                "duration_seconds": a["duration_seconds"],
                "attempt_number": a["attempt_number"],
                "completed_at": a["completed_at"],
            })

        earned_achievements = [
            {"key": key, **localized_achievement(key, lang)}
            for key in ach_keys
            if key in ACHIEVEMENTS
        ]

        return web.json_response({
            "user": {
                "first_name": user["first_name"],
                "last_name": user["last_name"],
                "username": user["username"],
                "telegram_id": user["telegram_id"],
                "created_at": user["created_at"],
                "last_active": user["last_active"],
                "language": lang,
            },
            "stats": {
                "total_completed": stats["total_completed"],
                "avg_percentage": stats["avg_percentage"],
                "best_percentage": stats["best_percentage"],
            },
            "attempts": attempts_list,
            "achievements": earned_achievements,
            "locale": {
                "ui": i18n.get_ui_bundle(lang),
                "tests": i18n.get_all_tests_meta(lang),
                "achievements": get_all_achievements_localized(lang),
            },
        })
    except Exception as exc:
        logger.error("webapp_user_error", error=str(exc))
        return web.json_response({"error": "server_error"}, status=500)


async def handle_webapp_set_language(request: web.Request) -> web.Response:
    """Mini App -> bot sync: persists a language change to the same
    `users.language` column the bot reads, so the next /api/user fetch
    (and the user's next bot message) both reflect it immediately."""
    try:
        body = await request.json()
        telegram_id = int(body.get("telegram_id", 0))
        language = body.get("language", "")
        if not telegram_id or language not in i18n.SUPPORTED_LANGUAGES:
            return web.json_response({"error": "invalid"}, status=400)

        user = await get_user_by_telegram_id(telegram_id)
        if not user:
            return web.json_response({"error": "not_found"}, status=404)

        await set_user_language(telegram_id, language)
        logger.info("webapp_language_set", telegram_id=telegram_id, language=language)
        return web.json_response({"ok": True, "language": language})
    except (TypeError, ValueError):
        return web.json_response({"error": "invalid"}, status=400)
    except Exception as exc:
        logger.error("webapp_set_language_error", error=str(exc))
        return web.json_response({"error": "server_error"}, status=500)


async def handle_webapp_global(request: web.Request) -> web.Response:
    try:
        lang = i18n.DEFAULT_LANGUAGE
        telegram_id_str = request.rel_url.query.get("telegram_id", "")
        if telegram_id_str.isdigit():
            user = await get_user_by_telegram_id(int(telegram_id_str))
            if user:
                lang = i18n.normalize_lang(user["language"])

        stats = await get_global_stats()

        popular = stats.get("popular_test")
        if popular:
            popular = {**popular, "test_name": i18n.get_test_meta(popular["test_type"], lang).get("name", popular["test_type"])}

        def _localize_breakdown(entry: dict | None, test_id: str) -> dict | None:
            if not entry:
                return entry
            label = i18n.get_result_label(test_id, entry.get("result_category"), lang) or entry.get("result_label")
            return {**entry, "result_label": label}

        stats["popular_test"] = popular
        stats["common_learning_style"] = _localize_breakdown(stats.get("common_learning_style"), "learning_style")
        stats["common_personality"] = _localize_breakdown(stats.get("common_personality"), "character_type")

        return web.json_response(stats)
    except Exception as exc:
        logger.error("webapp_global_error", error=str(exc))
        return web.json_response({"error": "server_error"}, status=500)


async def handle_webapp_index(request: web.Request) -> web.Response:
    index_path = os.path.join(WEBAPP_DIR, "index.html")
    lang = i18n.normalize_lang(request.rel_url.query.get("lang"))
    try:
        with open(index_path, encoding="utf-8") as f:
            content = f.read()
        content = content.replace('<html lang="uk">', f'<html lang="{lang}">', 1)
        content = content.replace(
            "window.__LANG__ = 'uk';", f"window.__LANG__ = '{lang}';", 1
        )
        return web.Response(text=content, content_type="text/html", charset="utf-8")
    except FileNotFoundError:
        return web.Response(text="Mini App not found", status=404)


def create_web_app(bot: Bot, dp: Dispatcher) -> web.Application:
    app = web.Application()
    app["bot"] = bot
    app["dp"] = dp

    app.router.add_get("/ping", handle_ping)
    app.router.add_get("/api/user", handle_webapp_user)
    app.router.add_get("/api/global", handle_webapp_global)
    app.router.add_post("/api/set_language", handle_webapp_set_language)
    app.router.add_get("/webapp/", handle_webapp_index)

    # Serve static webapp assets
    if os.path.isdir(WEBAPP_DIR):
        app.router.add_static("/webapp", WEBAPP_DIR, name="webapp_static")

    return app


async def _polling(bot: Bot, dp: Dispatcher) -> None:
    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())


async def _web_server(bot: Bot, dp: Dispatcher, stop_event: asyncio.Event) -> None:
    app = create_web_app(bot, dp)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", settings.PORT)
    await site.start()
    logger.info("web_server_started", port=settings.PORT)
    try:
        await stop_event.wait()
    finally:
        await runner.cleanup()
        logger.info("web_server_stopped")


async def main() -> None:
    setup_logging()
    health_monitor.mark_started()
    logger.info("starting_bot", port=settings.PORT)

    bot = Bot(
        token=settings.BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )

    try:
        dp = create_dispatcher()
        await on_startup(bot)

        stop_event = asyncio.Event()
        loop = asyncio.get_running_loop()

        def _request_shutdown(sig_name: str) -> None:
            logger.info("shutdown_signal_received", signal=sig_name)
            stop_event.set()

        # SIGTERM is what Render (and Docker/Kubernetes generally) sends on
        # redeploy, restart, or scale-down. Unlike SIGINT, Python's default
        # handling for SIGTERM is immediate termination -- it never raises
        # KeyboardInterrupt -- so without this, the process would die before
        # on_shutdown() (clean DB close) ever ran.
        for sig in (signal.SIGTERM, signal.SIGINT):
            try:
                loop.add_signal_handler(sig, _request_shutdown, sig.name)
            except NotImplementedError:
                # Unix-only API (e.g. unavailable on Windows); local Ctrl+C
                # still raises KeyboardInterrupt there as a fallback.
                pass

        polling_task = asyncio.create_task(_polling(bot, dp), name="polling")
        web_task = asyncio.create_task(_web_server(bot, dp, stop_event), name="web_server")
        ping_task = asyncio.create_task(_self_ping_loop(), name="self_ping")
        core_tasks = [polling_task, web_task, ping_task]
        stop_waiter = asyncio.create_task(stop_event.wait(), name="stop_waiter")

        try:
            done, _ = await asyncio.wait(
                [*core_tasks, stop_waiter], return_when=asyncio.FIRST_COMPLETED
            )
            if stop_waiter not in done:
                # A core task ended on its own -- most likely crashed.
                # Log it and trigger a coordinated shutdown of the rest
                # rather than letting them dangle.
                for t in done:
                    exc = t.exception()
                    if exc:
                        logger.error("task_crashed", name=t.get_name(), error=str(exc))
                stop_event.set()
        finally:
            stop_waiter.cancel()
            for t in core_tasks:
                if not t.done():
                    t.cancel()
            await asyncio.gather(*core_tasks, return_exceptions=True)
    finally:
        await on_shutdown(bot)
        logger.info("shutdown_complete")


if __name__ == "__main__":
    asyncio.run(main())
