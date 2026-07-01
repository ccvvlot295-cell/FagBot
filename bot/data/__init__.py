from __future__ import annotations

from bot.data.learning_style import LEARNING_STYLE_TEST
from bot.data.character_type import CHARACTER_TYPE_TEST
from bot.data.iq_test import IQ_TEST

ALL_TESTS: dict[str, dict] = {
    "learning_style": LEARNING_STYLE_TEST,
    "character_type": CHARACTER_TYPE_TEST,
    "iq": IQ_TEST,
}

__all__ = ["ALL_TESTS", "LEARNING_STYLE_TEST", "CHARACTER_TYPE_TEST", "IQ_TEST"]
