import logging

from techdeals.__main__ import configure_logging


def test_httpx_request_logs_are_silenced():
    # httpx logs full URLs at INFO, and Telegram URLs contain the bot token
    configure_logging("DEBUG")
    assert logging.getLogger("httpx").getEffectiveLevel() >= logging.WARNING
    assert logging.getLogger("httpcore").getEffectiveLevel() >= logging.WARNING
