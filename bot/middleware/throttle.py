from __future__ import annotations

import time
from collections import defaultdict
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject, Update


class ThrottleMiddleware(BaseMiddleware):
    def __init__(self, rate_limit: float = 0.5) -> None:
        self._rate = rate_limit
        self._last_call: dict[int, float] = defaultdict(float)

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user_id: int | None = None

        if isinstance(event, Update):
            if event.message and event.message.from_user:
                user_id = event.message.from_user.id
            elif event.callback_query and event.callback_query.from_user:
                user_id = event.callback_query.from_user.id

        if user_id is not None:
            now = time.monotonic()
            last = self._last_call[user_id]
            if now - last < self._rate:
                # Silently answer callback to remove spinner
                if isinstance(event, Update) and event.callback_query:
                    try:
                        await event.callback_query.answer()
                    except Exception:
                        pass
                return
            self._last_call[user_id] = now

        return await handler(event, data)
