from __future__ import annotations

import asyncio
import csv
import io
import os
from datetime import datetime, timezone

import structlog
from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery, Message

from bot.config import settings
from bot.database.connection import fetchall
from bot.database.repository import (
    get_admin_stats,
    get_all_users_count,
    get_export_rows,
    get_recent_users,
)
from bot.keyboards.main import admin_kb, cancel_broadcast_kb, back_to_main_kb
from bot.services import health_monitor, i18n
from bot.states.quiz import AdminStates
from bot.utils.formatting import escape_html, fmt_duration, get_test_display_name

logger = structlog.get_logger(__name__)
router = Router(name="admin")


def _is_admin(user_id: int) -> bool:
    return user_id in settings.ADMIN_IDS


@router.message(Command("admin"))
async def cmd_admin(message: Message, user_lang: str | None = None) -> None:
    lang = i18n.normalize_lang(user_lang)
    if not _is_admin(message.from_user.id):
        await message.answer(i18n.t(lang, "common.access_denied"))
        return
    await message.answer(
        i18n.t(lang, "admin.panel_title"),
        reply_markup=admin_kb(lang),
        parse_mode="HTML",
    )


@router.callback_query(F.data == "admin:stats")
async def cb_admin_stats(call: CallbackQuery, user_lang: str | None = None) -> None:
    lang = i18n.normalize_lang(user_lang)
    if not _is_admin(call.from_user.id):
        await call.answer(i18n.t(lang, "common.access_denied"), show_alert=True)
        return

    stats = await get_admin_stats()
    popular = stats.get("popular_test")
    pop_name = get_test_display_name(popular["test_type"], lang) if popular else i18n.t(lang, "common.dash")

    dur_str = fmt_duration(int(stats.get("avg_duration_seconds", 0)), lang)

    lines = [
        i18n.t(lang, "admin.stats_title"),
        "═" * 32,
        "",
        i18n.t(lang, "admin.total_users", n=f"{stats['total_users']:,}"),
        i18n.t(lang, "admin.new_today", n=stats["new_users_today"]),
        i18n.t(lang, "admin.total_tests", n=f"{stats['total_attempts']:,}"),
        i18n.t(lang, "admin.tests_today", n=stats["tests_today"]),
        i18n.t(lang, "admin.avg_time", time=dur_str),
        i18n.t(lang, "admin.popular_test", name=pop_name),
    ]
    await call.message.edit_text("\n".join(lines), reply_markup=admin_kb(lang), parse_mode="HTML")
    await call.answer()
    logger.info("admin_viewed_stats", admin_id=call.from_user.id)


@router.callback_query(F.data == "admin:users")
async def cb_admin_users(call: CallbackQuery, user_lang: str | None = None) -> None:
    lang = i18n.normalize_lang(user_lang)
    if not _is_admin(call.from_user.id):
        await call.answer(i18n.t(lang, "common.access_denied"), show_alert=True)
        return

    users = await get_recent_users(10)
    total = await get_all_users_count()

    lines = [i18n.t(lang, "admin.users_title", n=f"{total:,}")]
    no_username = i18n.t(lang, "admin.no_username")
    dash = i18n.t(lang, "common.dash")
    for u in users:
        name = escape_html(u["first_name"] or dash)
        username = f"@{escape_html(u['username'])}" if u["username"] else no_username
        tid = u["telegram_id"]
        lines.append(f"• <b>{name}</b> ({username}) <code>{tid}</code>")

    await call.message.edit_text(
        "\n".join(lines),
        reply_markup=admin_kb(lang),
        parse_mode="HTML",
    )
    await call.answer()


@router.callback_query(F.data == "admin:export")
async def cb_admin_export(call: CallbackQuery, bot: Bot, user_lang: str | None = None) -> None:
    lang = i18n.normalize_lang(user_lang)
    if not _is_admin(call.from_user.id):
        await call.answer(i18n.t(lang, "common.access_denied"), show_alert=True)
        return

    rows = await get_export_rows()
    if not rows:
        await call.answer(i18n.t(lang, "admin.export_empty"), show_alert=True)
        return

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow([
        "telegram_id", "username", "first_name", "test_type",
        "result_label", "result_category", "percentage", "score", "max_score",
        "duration_seconds", "attempt_number", "completed_at",
    ])
    for r in rows:
        writer.writerow([
            r["telegram_id"], r["username"] or "", r["first_name"] or "",
            r["test_type"], r["result_label"] or "", r["result_category"] or "",
            r["percentage"], r["score"], r["max_score"], r["duration_seconds"],
            r["attempt_number"], r["completed_at"],
        ])

    # utf-8-sig adds a BOM so Excel opens Cyrillic text correctly
    file_bytes = buffer.getvalue().encode("utf-8-sig")
    filename = f"quizbot_export_{datetime.now(timezone.utc):%Y%m%d_%H%M%S}.csv"

    await bot.send_document(
        call.message.chat.id,
        BufferedInputFile(file_bytes, filename=filename),
        caption=i18n.t(lang, "admin.export_caption", n=len(rows)),
    )
    await call.answer()
    logger.info("admin_exported_stats", admin_id=call.from_user.id, rows=len(rows))


@router.callback_query(F.data == "admin:health")
async def cb_admin_health(call: CallbackQuery, user_lang: str | None = None) -> None:
    lang = i18n.normalize_lang(user_lang)
    if not _is_admin(call.from_user.id):
        await call.answer(i18n.t(lang, "common.access_denied"), show_alert=True)
        return

    status = health_monitor.get_status()
    uptime_str = health_monitor.format_uptime(status["uptime_seconds"], lang)

    db_size_str = i18n.t(lang, "common.dash")
    try:
        size_bytes = os.path.getsize(settings.DATABASE_PATH)
        db_size_str = (
            f"{size_bytes / 1024:.1f} КБ"
            if size_bytes < 1024 * 1024
            else f"{size_bytes / 1024 / 1024:.1f} МБ"
        )
    except OSError:
        pass

    lines = [
        i18n.t(lang, "admin.health_title"),
        "═" * 32,
        "",
        i18n.t(lang, "admin.uptime", time=uptime_str),
        i18n.t(lang, "admin.db_size", size=db_size_str),
        i18n.t(lang, "admin.error_count", n=status["error_count"]),
    ]

    if status["last_error"]:
        err = status["last_error"]
        lines += [
            "",
            i18n.t(lang, "admin.last_error_title"),
            f"   {escape_html(err['message'])}",
            f"   <i>{err['at']}</i>",
        ]
    else:
        lines.append(i18n.t(lang, "admin.no_errors"))

    await call.message.edit_text(
        "\n".join(lines), reply_markup=admin_kb(lang), parse_mode="HTML"
    )
    await call.answer()


@router.callback_query(F.data == "admin:broadcast")
async def cb_admin_broadcast(call: CallbackQuery, state: FSMContext, user_lang: str | None = None) -> None:
    lang = i18n.normalize_lang(user_lang)
    if not _is_admin(call.from_user.id):
        await call.answer(i18n.t(lang, "common.access_denied"), show_alert=True)
        return

    await state.set_state(AdminStates.broadcast_input)
    await call.message.edit_text(
        i18n.t(lang, "admin.broadcast_prompt"),
        reply_markup=cancel_broadcast_kb(lang),
        parse_mode="HTML",
    )
    await call.answer()


@router.callback_query(F.data == "admin:cancel_broadcast")
async def cb_cancel_broadcast(call: CallbackQuery, state: FSMContext, user_lang: str | None = None) -> None:
    lang = i18n.normalize_lang(user_lang)
    if not _is_admin(call.from_user.id):
        await call.answer(i18n.t(lang, "common.access_denied"), show_alert=True)
        return
    await state.clear()
    await call.message.edit_text(
        i18n.t(lang, "admin.broadcast_cancelled"),
        reply_markup=admin_kb(lang),
        parse_mode="HTML",
    )
    await call.answer()


@router.message(AdminStates.broadcast_input)
async def handle_broadcast_text(message: Message, state: FSMContext, bot: Bot, user_lang: str | None = None) -> None:
    lang = i18n.normalize_lang(user_lang)
    if not _is_admin(message.from_user.id):
        return

    broadcast_text = message.html_text or message.text or ""
    if not broadcast_text.strip():
        if message.content_type != "text":
            await message.answer(i18n.t(lang, "admin.broadcast_unsupported_content"))
        else:
            await message.answer(i18n.t(lang, "admin.broadcast_empty"))
        return

    await state.clear()

    rows = await fetchall("SELECT telegram_id FROM users")
    total = len(rows)
    sent = 0
    failed = 0

    status_msg = await message.answer(
        i18n.t(lang, "admin.broadcast_starting", n=total),
        parse_mode="HTML",
    )

    for i, row in enumerate(rows, 1):
        tid = row["telegram_id"]
        try:
            await bot.send_message(tid, broadcast_text, parse_mode="HTML")
            sent += 1
        except Exception:
            failed += 1
        if i % 30 == 0:
            await asyncio.sleep(1)

    await status_msg.edit_text(
        i18n.t(lang, "admin.broadcast_done", sent=sent, failed=failed),
        parse_mode="HTML",
    )
    logger.info("broadcast_completed", admin_id=message.from_user.id, sent=sent, failed=failed)
