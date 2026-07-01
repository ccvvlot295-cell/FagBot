from __future__ import annotations

import bot.services.health_monitor as hm


def setup_function() -> None:
    # Reset module-level state between tests since it's a process-wide singleton
    hm.mark_started()
    hm._error_count = 0
    hm._last_error = None


def test_initial_status_has_no_errors():
    status = hm.get_status()
    assert status["error_count"] == 0
    assert status["last_error"] is None
    assert status["uptime_seconds"] >= 0


def test_record_error_increments_count_and_stores_last():
    hm.record_error("BoomError: something broke")
    status = hm.get_status()
    assert status["error_count"] == 1
    assert "BoomError" in status["last_error"]["message"]
    assert "at" in status["last_error"]


def test_record_error_multiple_times_keeps_latest_message():
    hm.record_error("FirstError")
    hm.record_error("SecondError")
    status = hm.get_status()
    assert status["error_count"] == 2
    assert "SecondError" in status["last_error"]["message"]


def test_record_error_truncates_long_messages():
    hm.record_error("x" * 1000)
    status = hm.get_status()
    assert len(status["last_error"]["message"]) <= 300


def test_format_uptime_minutes_only():
    assert hm.format_uptime(125) == "2 хв"


def test_format_uptime_hours_and_minutes():
    text = hm.format_uptime(3725)  # 1h 2m 5s
    assert "1 год" in text
    assert "2 хв" in text


def test_format_uptime_days_hours_minutes():
    text = hm.format_uptime(90000)  # ~1 day 1 hour
    assert "1 дн" in text
    assert "1 год" in text


def test_format_uptime_zero():
    assert hm.format_uptime(0) == "0 хв"
