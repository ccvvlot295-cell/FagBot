from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

_OPTION_LABELS = {
    "uk": ["А", "Б", "В", "Г", "Ґ"],
    "ru": ["А", "Б", "В", "Г", "Д"],
}


def question_kb(
    attempt_id: int,
    question_id: str,
    options: list[str],
    current: int,
    total: int,
    lang: str = "uk",
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    labels = _OPTION_LABELS.get(lang, _OPTION_LABELS["uk"])

    # One row of short letter buttons — full answer text is in the message
    buttons = [
        InlineKeyboardButton(
            text=f"  {labels[i] if i < len(labels) else str(i+1)}  ",
            callback_data=f"answer:{attempt_id}:{question_id}:{i}",
        )
        for i in range(len(options))
    ]
    builder.row(*buttons)

    # Progress bar
    progress = _progress_bar(current, total)
    builder.row(
        InlineKeyboardButton(
            text=f"{progress}  {current}/{total}",
            callback_data="noop",
        )
    )
    return builder.as_markup()


def _progress_bar(current: int, total: int, length: int = 10) -> str:
    filled = round((current - 1) / total * length)
    filled = max(0, min(length, filled))
    empty = length - filled
    return "▓" * filled + "░" * empty
