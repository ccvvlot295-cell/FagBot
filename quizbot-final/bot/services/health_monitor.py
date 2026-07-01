from __future__ import annotations

import time
from typing import Any

from bot.services import i18n

_process_start: float = time.time()
_error_count: int = 0
_last_error: dict[str, str] | None = None


def mark_started() -> None:
    """Reset the uptime clock. Call once, right when the process starts."""
    global _process_start
    _process_start = time.time()


def record_error(message: str) -> None:
    """Called by the global error handler whenever a handler raises."""
    global _error_count, _last_error
    _error_count += 1
    _last_error = {
        "message": message[:300],
        "at": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()),
    }


def get_status() -> dict[str, Any]:
    return {
        "uptime_seconds": int(time.time() - _process_start),
        "error_count": _error_count,
        "last_error": _last_error,
    }


def format_uptime(seconds: int, lang: str = "uk") -> str:
    units = i18n.get_uptime_units(lang)
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, _ = divmod(rem, 60)
    parts = []
    if days:
        parts.append(f"{days} {units.get('days', 'd')}")
    if hours:
        parts.append(f"{hours} {units.get('hours', 'h')}")
    parts.append(f"{minutes} {units.get('minutes', 'm')}")
    return " ".join(parts)
