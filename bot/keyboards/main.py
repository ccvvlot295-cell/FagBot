from __future__ import annotations

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    WebAppInfo,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder

from bot.config import settings
from bot.services import i18n


def main_menu_kb(lang: str = "uk") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text=i18n.t(lang, "menu.take_test"), callback_data="menu:tests"),
    )
    builder.row(
        InlineKeyboardButton(text=i18n.t(lang, "menu.my_stats"), callback_data="menu:stats"),
        InlineKeyboardButton(text=i18n.t(lang, "menu.achievements"), callback_data="menu:achievements"),
    )
    builder.row(
        InlineKeyboardButton(text=i18n.t(lang, "menu.global_stats"), callback_data="menu:global_stats"),
    )
    builder.row(
        InlineKeyboardButton(text=i18n.t(lang, "menu.about"), callback_data="menu:about"),
        InlineKeyboardButton(text=i18n.t(lang, "settings.menu_button"), callback_data="open_settings"),
    )

    webapp_url = settings.webapp_base_url
    if webapp_url and webapp_url != "https://":
        builder.row(
            InlineKeyboardButton(
                text=i18n.t(lang, "menu.open_profile"),
                web_app=WebAppInfo(url=f"{webapp_url}/webapp/?lang={lang}"),
            )
        )

    return builder.as_markup()


def tests_menu_kb(lang: str = "uk") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for test_id in ("learning_style", "character_type", "iq"):
        meta = i18n.get_test_meta(test_id, lang)
        builder.row(
            InlineKeyboardButton(
                text=f"{meta.get('emoji', '')} {meta.get('name', test_id)}".strip(),
                callback_data=f"test:{test_id}",
            ),
        )
    builder.row(
        InlineKeyboardButton(text=i18n.t(lang, "common.back"), callback_data="menu:main"),
    )
    return builder.as_markup()


def back_to_main_kb(lang: str = "uk") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text=i18n.t(lang, "common.main_menu"), callback_data="menu:main"),
    )
    return builder.as_markup()


def stats_kb(lang: str = "uk") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text=i18n.t(lang, "menu.full_history"), callback_data="menu:history"),
    )
    builder.row(
        InlineKeyboardButton(text=i18n.t(lang, "menu.achievements"), callback_data="menu:achievements"),
        InlineKeyboardButton(text=i18n.t(lang, "common.menu_short"), callback_data="menu:main"),
    )
    return builder.as_markup()


def history_kb(lang: str = "uk") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text=i18n.t(lang, "menu.back_to_stats"), callback_data="menu:stats"),
        InlineKeyboardButton(text=i18n.t(lang, "common.menu_short"), callback_data="menu:main"),
    )
    return builder.as_markup()


def after_result_kb(test_type: str, lang: str = "uk") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text=i18n.t(lang, "menu.try_again"), callback_data=f"test:{test_type}"),
        InlineKeyboardButton(text=i18n.t(lang, "menu.other_test"), callback_data="menu:tests"),
    )
    builder.row(
        InlineKeyboardButton(text=i18n.t(lang, "menu.my_stats"), callback_data="menu:stats"),
        InlineKeyboardButton(text=i18n.t(lang, "common.menu_short"), callback_data="menu:main"),
    )

    webapp_url = settings.webapp_base_url
    if webapp_url and webapp_url != "https://":
        builder.row(
            InlineKeyboardButton(
                text=i18n.t(lang, "menu.view_in_profile"),
                web_app=WebAppInfo(url=f"{webapp_url}/webapp/?lang={lang}"),
            )
        )

    return builder.as_markup()


def confirm_start_test_kb(test_type: str, lang: str = "uk") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text=i18n.t(lang, "menu.confirm_start"), callback_data=f"quiz:start:{test_type}"),
        InlineKeyboardButton(text=i18n.t(lang, "common.back"), callback_data="menu:tests"),
    )
    return builder.as_markup()


def admin_kb(lang: str = "uk") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text=i18n.t(lang, "admin.stats_button"), callback_data="admin:stats"),
        InlineKeyboardButton(text=i18n.t(lang, "admin.users_button"), callback_data="admin:users"),
    )
    builder.row(
        InlineKeyboardButton(text=i18n.t(lang, "admin.broadcast_button"), callback_data="admin:broadcast"),
        InlineKeyboardButton(text=i18n.t(lang, "admin.export_button"), callback_data="admin:export"),
    )
    builder.row(
        InlineKeyboardButton(text=i18n.t(lang, "admin.health_button"), callback_data="admin:health"),
    )
    builder.row(
        InlineKeyboardButton(text=i18n.t(lang, "common.main_menu"), callback_data="menu:main"),
    )
    return builder.as_markup()


def cancel_broadcast_kb(lang: str = "uk") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text=i18n.t(lang, "menu.cancel"), callback_data="admin:cancel_broadcast"),
    )
    return builder.as_markup()


def settings_menu_kb(lang: str = "uk") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text=i18n.t(lang, "settings.language_button"), callback_data="open_language_menu"),
    )
    builder.row(
        InlineKeyboardButton(text=i18n.t(lang, "common.main_menu"), callback_data="menu:main"),
    )
    return builder.as_markup()


def language_picker_kb(origin: str) -> InlineKeyboardMarkup:
    """origin is threaded through the callback so the handler knows
    whether this was the first-ever pick (-> show welcome) or a change
    from Settings (-> show a confirmation + the settings menu again).
    Labels are always each language's own native name/flag, regardless
    of the current UI language -- there's no "current language" yet on
    first launch, and on a Settings-driven change showing both options
    in their own script is clearer than translating one of them.
    """
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="🇺🇦 Українська", callback_data=f"setlang:uk:{origin}"),
    )
    builder.row(
        InlineKeyboardButton(text="🇷🇺 Русский", callback_data=f"setlang:ru:{origin}"),
    )
    if origin == "settings":
        builder.row(
            InlineKeyboardButton(text="◀️", callback_data="open_settings"),
        )
    return builder.as_markup()
