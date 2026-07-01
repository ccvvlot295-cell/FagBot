from __future__ import annotations

import structlog
from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, User

from bot.database.repository import abandon_in_progress_attempts, set_user_language
from bot.keyboards.main import language_picker_kb, main_menu_kb, settings_menu_kb
from bot.services import i18n

logger = structlog.get_logger(__name__)
router = Router(name="settings")


@router.callback_query(F.data == "open_settings")
async def cb_open_settings(call: CallbackQuery, user_lang: str | None = None) -> None:
    lang = i18n.normalize_lang(user_lang)
    await call.message.edit_text(
        i18n.t(lang, "settings.title"),
        reply_markup=settings_menu_kb(lang),
        parse_mode="HTML",
    )
    await call.answer()


@router.callback_query(F.data == "open_language_menu")
async def cb_open_language_menu(call: CallbackQuery, user_lang: str | None = None) -> None:
    lang = i18n.normalize_lang(user_lang)
    await call.message.edit_text(
        i18n.t(lang, "settings.language_title"),
        reply_markup=language_picker_kb(origin="settings"),
        parse_mode="HTML",
    )
    await call.answer()


@router.callback_query(F.data.startswith("setlang:"))
async def cb_set_language(
    call: CallbackQuery,
    state: FSMContext,
    tg_user: User,
    db_user_id: int,
) -> None:
    parts = call.data.split(":")
    if len(parts) != 3:
        await call.answer()
        return
    _, code, origin = parts
    if code not in i18n.SUPPORTED_LANGUAGES:
        await call.answer()
        return

    await set_user_language(tg_user.id, code)
    logger.info("language_set", user_id=tg_user.id, language=code, origin=origin)

    if origin == "first":
        # First-ever pick: this message *was* the language picker itself
        # (sent either inline by start.cmd_start, or as a standalone
        # message by UserMiddleware's onboarding gate) -- replace it with
        # the normal welcome + main menu, now correctly localized.
        await state.clear()
        await abandon_in_progress_attempts(db_user_id)
        await call.message.edit_text(
            i18n.t(code, "start.welcome"),
            reply_markup=main_menu_kb(code),
            parse_mode="HTML",
        )
    else:
        await call.message.edit_text(
            i18n.t(code, "settings.title"),
            reply_markup=settings_menu_kb(code),
            parse_mode="HTML",
        )
        await call.answer(i18n.t(code, "language_picker.changed"))
        return

    await call.answer()
