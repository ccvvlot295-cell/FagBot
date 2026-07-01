from __future__ import annotations

from datetime import date as date_cls
from typing import Any

from bot.database import repository
from bot.services import i18n

ACHIEVEMENTS: dict[str, dict[str, str]] = {
    "first_test": {
        "emoji": "🎉",
        "name": "Перший крок",
        "description": "Завершили перший тест",
    },
    "five_tests": {
        "emoji": "🔥",
        "name": "На хвилі",
        "description": "Завершили 5 тестів",
    },
    "ten_tests": {
        "emoji": "💎",
        "name": "Досвідчений",
        "description": "Завершили 10 тестів",
    },
    "twenty_tests": {
        "emoji": "🏅",
        "name": "Ветеран",
        "description": "Завершили 20 тестів",
    },
    "all_categories": {
        "emoji": "🌟",
        "name": "Всебічний",
        "description": "Пройшли всі три типи тестів",
    },
    "fast_thinker": {
        "emoji": "⚡",
        "name": "Швидкий розум",
        "description": "Завершили тест менш ніж за 3 хвилини",
    },
    "perfectionist": {
        "emoji": "💯",
        "name": "Перфекціоніст",
        "description": "Набрали 90%+ в IQ тесті",
    },
    "explorer": {
        "emoji": "🔭",
        "name": "Дослідник",
        "description": "Пройшли один тест тричі",
    },
    "consistent": {
        "emoji": "📅",
        "name": "Послідовний",
        "description": "Пройшли тест два дні поспіль",
    },
}


def localized_achievement(key: str, lang: str) -> dict[str, str]:
    base = ACHIEVEMENTS[key]
    translated = i18n.get_achievement(key, lang)
    if translated:
        return {"emoji": base["emoji"], "name": translated["name"], "description": translated["description"]}
    return base


def get_all_achievements_localized(lang: str) -> dict[str, dict[str, str]]:
    """Every achievement (earned or not), keyed by code -- used by the
    Mini App to render the full badge grid (locked + unlocked)."""
    return {key: localized_achievement(key, lang) for key in ACHIEVEMENTS}


async def check_and_award(
    user_id: int,
    test_type: str,
    percentage: float,
    duration_seconds: int,
    total_completed: int,
    attempts: list[Any],
    lang: str = "uk",
) -> list[dict[str, str]]:
    """Check achievement conditions and award new ones. Returns list of newly earned achievements."""
    newly_earned: list[dict[str, str]] = []
    existing = set(await repository.get_user_achievements(user_id))

    async def _award(key: str) -> None:
        if key not in existing:
            await repository.award_achievement(user_id, key)
            newly_earned.append(localized_achievement(key, lang))
            existing.add(key)

    # First test
    if total_completed >= 1:
        await _award("first_test")

    # Count-based
    if total_completed >= 5:
        await _award("five_tests")
    if total_completed >= 10:
        await _award("ten_tests")
    if total_completed >= 20:
        await _award("twenty_tests")

    # All categories
    completed_types = {a["test_type"] for a in attempts if a["status"] == "completed"}
    if {"learning_style", "character_type", "iq"}.issubset(completed_types):
        await _award("all_categories")

    # Fast thinker: under 3 minutes
    if 0 < duration_seconds < 180:
        await _award("fast_thinker")

    # Perfectionist: IQ >= 90%
    if test_type == "iq" and percentage >= 90:
        await _award("perfectionist")

    # Explorer: same test 3+ times
    type_count = sum(1 for a in attempts if a["test_type"] == test_type and a["status"] == "completed")
    if type_count >= 3:
        await _award("explorer")

    # Consistent: completed tests on two or more consecutive calendar days
    completion_dates = await repository.get_distinct_completion_dates(user_id)
    if _has_consecutive_days(completion_dates):
        await _award("consistent")

    return newly_earned


def _has_consecutive_days(date_strings: list[str]) -> bool:
    parsed: list[date_cls] = []
    for d in date_strings:
        try:
            parsed.append(date_cls.fromisoformat(d))
        except (ValueError, TypeError):
            continue
    parsed.sort()
    return any((b - a).days == 1 for a, b in zip(parsed, parsed[1:]))


def format_achievements_list(keys: list[str], lang: str = "uk") -> str:
    if not keys:
        return i18n.t(lang, "achievements_page.empty")

    lines = []
    for key in keys:
        if key in ACHIEVEMENTS:
            info = localized_achievement(key, lang)
            lines.append(f"{info['emoji']} <b>{info['name']}</b> — {info['description']}")

    earned = len(keys)
    total = len(ACHIEVEMENTS)
    header = i18n.t(lang, "achievements_page.header", earned=earned, total=total)
    return header + "\n".join(lines)
