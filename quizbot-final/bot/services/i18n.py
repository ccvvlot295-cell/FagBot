from __future__ import annotations

import json
import os
from functools import lru_cache
from typing import Any

import structlog

logger = structlog.get_logger(__name__)

SUPPORTED_LANGUAGES: tuple[str, ...] = ("uk", "ru")
DEFAULT_LANGUAGE = "uk"

# bot/services/i18n.py -> bot/services -> bot -> <project root>/locales
_LOCALES_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "locales",
)


@lru_cache(maxsize=None)
def _load(lang: str) -> dict:
    path = os.path.join(_LOCALES_DIR, f"{lang}.json")
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError) as exc:
        logger.error("locale_load_failed", path=path, error=str(exc))
        return {}


def normalize_lang(lang: str | None) -> str:
    return lang if lang in SUPPORTED_LANGUAGES else DEFAULT_LANGUAGE


def t(lang: str, key: str, **kwargs: Any) -> str:
    """Dot-path lookup into locale["ui"], e.g. t(lang, "menu.take_test").

    Falls back to the default language, then to the raw key, so a
    missing translation never crashes a handler mid-flow.
    """
    lang = normalize_lang(lang)
    node: Any = _load(lang).get("ui", {})
    for part in key.split("."):
        if not isinstance(node, dict) or part not in node:
            node = None
            break
        node = node[part]
    if not isinstance(node, str):
        if lang != DEFAULT_LANGUAGE:
            return t(DEFAULT_LANGUAGE, key, **kwargs)
        logger.warning("missing_ui_key", key=key)
        return key
    if kwargs:
        try:
            return node.format(**kwargs)
        except (KeyError, IndexError):
            return node
    return node


def get_test_meta(test_id: str, lang: str) -> dict:
    lang = normalize_lang(lang)
    data = _load(lang).get("tests", {}).get(test_id)
    if data:
        return data
    return _load(DEFAULT_LANGUAGE).get("tests", {}).get(test_id, {})


def get_test_name(test_id: str, lang: str) -> str:
    return get_test_meta(test_id, lang).get("name", test_id)


def get_question_overlay(test_id: str, question_id: str, lang: str) -> dict | None:
    """Translated {"text", "options"} for a non-default language, or
    None if nothing is translated for it -- callers fall back to the
    canonical (Ukrainian) question dict already in bot/data/*.py."""
    lang = normalize_lang(lang)
    if lang == DEFAULT_LANGUAGE:
        return None
    return (
        _load(lang).get("tests", {}).get(test_id, {}).get("questions", {}).get(question_id)
    )


def localize_question(test_id: str, canonical_question: dict, lang: str) -> tuple[str, list[str]]:
    """Returns (text, options) for `canonical_question` in `lang`,
    falling back to the canonical text if no translation exists."""
    overlay = get_question_overlay(test_id, canonical_question["id"], lang)
    if overlay:
        return overlay["text"], list(overlay["options"])
    return canonical_question["text"], list(canonical_question["options"])


def get_result(test_id: str, category: str, lang: str) -> dict | None:
    """Full {label, emoji, description, strengths, growth[, iq_range]}
    for a canonical result/tier code, in `lang`. Works for every
    supported language (uk included) since locale files mirror the
    canonical Ukrainian result text too."""
    lang = normalize_lang(lang)
    data = _load(lang).get("tests", {}).get(test_id, {}).get("results", {}).get(category)
    if data:
        return data
    if lang != DEFAULT_LANGUAGE:
        return _load(DEFAULT_LANGUAGE).get("tests", {}).get(test_id, {}).get("results", {}).get(category)
    return None


def get_result_label(test_id: str, category: str | None, lang: str) -> str | None:
    """None means `category` isn't a recognized canonical code in any
    language -- callers should fall back to a stored display string
    (covers pre-migration rows where a bug stored translated text as
    the category instead of a clean code)."""
    if not category:
        return None
    result = get_result(test_id, category, lang)
    return result.get("label") if result else None


def get_achievement(key: str, lang: str) -> dict | None:
    """Translated {"name", "description"} for `lang`. uk intentionally
    returns None here -- the bot's default-language path reads the
    live ACHIEVEMENTS dict directly so it never drifts from what's
    already covered by tests; callers fall back to that dict for uk."""
    lang = normalize_lang(lang)
    if lang == DEFAULT_LANGUAGE:
        return None
    return _load(lang).get("achievements", {}).get(key)


def get_uptime_units(lang: str) -> dict[str, str]:
    return _load(normalize_lang(lang)).get("ui", {}).get("uptime_units", {})


def get_ui_bundle(lang: str) -> dict:
    """The full 'ui' namespace for `lang` -- the same dict bot/utils/
    formatting.py and bot/keyboards/* render from via t(), exposed
    wholesale so the Mini App can render its own chrome from the exact
    same source of truth instead of keeping a second, hand-duplicated
    copy of every string in JS."""
    return _load(normalize_lang(lang)).get("ui", {})


def get_all_tests_meta(lang: str) -> dict[str, dict[str, str]]:
    """{test_id: {name, emoji}} for every test -- intentionally excludes
    `results`/`questions` (the Mini App is a stats viewer, not a quiz
    runner, so it never needs those and they'd bloat the payload)."""
    lang = normalize_lang(lang)
    data = _load(lang).get("tests", {})
    return {tid: {"name": v.get("name", tid), "emoji": v.get("emoji", "")} for tid, v in data.items()}
