from __future__ import annotations

import structlog
from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from bot.database.repository import (
    abandon_in_progress_attempts,
    get_global_stats,
    get_user_achievements,
    get_user_attempts,
    get_user_stats,
)
from bot.keyboards.main import back_to_main_kb, history_kb, main_menu_kb, stats_kb, tests_menu_kb
from bot.services import i18n
from bot.utils.formatting import fmt_about, fmt_global_stats, fmt_history, fmt_user_stats

logger = structlog.get_logger(__name__)
router = Router(name="start")


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext, db_user_id: int, user_lang: str | None = None) -> None:
    # By the time this runs, UserMiddleware has already gated any
    # not-yet-onboarded user (user_lang is None) to the language picker
    # and returned early -- so user_lang is always set here in practice.
    # normalize_lang() is just a defensive fallback, not load-bearing.
    lang = i18n.normalize_lang(user_lang)
    await state.clear()
    await abandon_in_progress_attempts(db_user_id)
    await message.answer(i18n.t(lang, "start.welcome"), reply_markup=main_menu_kb(lang), parse_mode="HTML")
    logger.info("user_started", user_id=message.from_user.id, lang=lang)


@router.callback_query(F.data == "menu:main")
async def cb_main_menu(call: CallbackQuery, state: FSMContext, db_user_id: int, user_lang: str | None = None) -> None:
    lang = i18n.normalize_lang(user_lang)
    await state.clear()
    await abandon_in_progress_attempts(db_user_id)
    await call.message.edit_text(i18n.t(lang, "start.main_menu_text"), reply_markup=main_menu_kb(lang), parse_mode="HTML")
    await call.answer()


@router.callback_query(F.data == "menu:tests")
async def cb_tests_menu(call: CallbackQuery, user_lang: str | None = None) -> None:
    lang = i18n.normalize_lang(user_lang)
    await call.message.edit_text(i18n.t(lang, "menu.tests_intro"), reply_markup=tests_menu_kb(lang), parse_mode="HTML")
    await call.answer()


@router.callback_query(F.data == "menu:stats")
async def cb_my_stats(call: CallbackQuery, db_user_id: int, user_lang: str | None = None) -> None:
    lang = i18n.normalize_lang(user_lang)
    stats = await get_user_stats(db_user_id)
    ach_keys = await get_user_achievements(db_user_id)
    first_name = call.from_user.first_name or "Користувач"
    text = fmt_user_stats(stats, first_name, len(ach_keys), lang)
    await call.message.edit_text(text, reply_markup=stats_kb(lang), parse_mode="HTML")
    await call.answer()


@router.callback_query(F.data == "menu:history")
async def cb_history(call: CallbackQuery, db_user_id: int, user_lang: str | None = None) -> None:
    lang = i18n.normalize_lang(user_lang)
    attempts = await get_user_attempts(db_user_id, limit=10)
    text = fmt_history(attempts, lang)
    await call.message.edit_text(text, reply_markup=history_kb(lang), parse_mode="HTML")
    await call.answer()


@router.callback_query(F.data == "menu:global_stats")
async def cb_global_stats(call: CallbackQuery, user_lang: str | None = None) -> None:
    lang = i18n.normalize_lang(user_lang)
    stats = await get_global_stats()
    text = fmt_global_stats(stats, lang)
    await call.message.edit_text(text, reply_markup=back_to_main_kb(lang), parse_mode="HTML")
    await call.answer()


@router.callback_query(F.data == "menu:achievements")
async def cb_achievements(call: CallbackQuery, db_user_id: int, user_lang: str | None = None) -> None:
    from bot.services.achievements import format_achievements_list
    lang = i18n.normalize_lang(user_lang)
    keys = await get_user_achievements(db_user_id)
    text = format_achievements_list(keys, lang)
    await call.message.edit_text(text, reply_markup=back_to_main_kb(lang), parse_mode="HTML")
    await call.answer()


@router.callback_query(F.data == "menu:about")
async def cb_about(call: CallbackQuery, user_lang: str | None = None) -> None:
    lang = i18n.normalize_lang(user_lang)
    await call.message.edit_text(fmt_about(lang), reply_markup=back_to_main_kb(lang), parse_mode="HTML")
    await call.answer()


@router.callback_query(F.data == "noop")
async def cb_noop(call: CallbackQuery) -> None:
    await call.answer()
