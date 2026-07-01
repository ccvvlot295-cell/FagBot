from __future__ import annotations

from typing import Any, Awaitable, Callable

import structlog
from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject, Update

from bot.database.repository import get_user_language, upsert_user
from bot.keyboards.main import language_picker_kb
from bot.services import i18n

logger = structlog.get_logger(__name__)


class UserMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user = None
        message: Message | None = None
        callback: CallbackQuery | None = None

        if isinstance(event, Update):
            if event.message and event.message.from_user:
                user = event.message.from_user
                message = event.message
            elif event.callback_query and event.callback_query.from_user:
                user = event.callback_query.from_user
                callback = event.callback_query

        if user and not user.is_bot:
            try:
                db_id = await upsert_user(
                    telegram_id=user.id,
                    username=user.username,
                    first_name=user.first_name or "Користувач",
                    last_name=user.last_name,
                )
                data["db_user_id"] = db_id
                data["tg_user"] = user

                lang = await get_user_language(user.id)
                data["user_lang"] = lang

                is_language_pick = bool(callback and callback.data and callback.data.startswith("setlang:"))
                if lang is None and not is_language_pick:
                    # Brand-new, not-yet-onboarded user: no matter what they
                    # tapped or typed, show ONLY the language picker -- never
                    # let an unlocalized screen slip through.
                    prompt = i18n.t(i18n.DEFAULT_LANGUAGE, "language_picker.first_prompt")
                    kb = language_picker_kb(origin="first")
                    if message is not None:
                        await message.answer(prompt, reply_markup=kb)
                    elif callback is not None:
                        await callback.answer()
                        if callback.message:
                            await callback.message.answer(prompt, reply_markup=kb)
                    return None
            except Exception as exc:
                logger.error("user_middleware_error", error=str(exc), user_id=user.id)

        return await handler(event, data)
