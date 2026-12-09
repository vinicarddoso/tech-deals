from pathlib import Path

import pytest

from techdeals.config import ConfigError, load_settings


def test_defaults():
    s = load_settings({"DISCORD_TOKEN": "abc"})
    assert s.discord_token == "abc"
    assert (s.interval_minutes, s.default_min_discount, s.max_posts_per_cycle) == (15, 20, 10)
    assert s.database_path == Path("data/techdeals.db")
    assert s.log_level == "INFO"


def test_overrides():
    s = load_settings(
        {
            "DISCORD_TOKEN": "abc",
            "DATABASE_PATH": "x/y.db",
            "COLLECT_INTERVAL_MINUTES": "30",
            "DEFAULT_MIN_DISCOUNT": "35",
            "MAX_POSTS_PER_CYCLE": "5",
            "LOG_LEVEL": "debug",
        }
    )
    assert s.database_path == Path("x/y.db")
    assert (s.interval_minutes, s.default_min_discount, s.max_posts_per_cycle) == (30, 35, 5)
    assert s.log_level == "DEBUG"


def test_missing_token():
    with pytest.raises(ConfigError, match="DISCORD_TOKEN"):
        load_settings({})


def test_blank_token():
    with pytest.raises(ConfigError, match="DISCORD_TOKEN"):
        load_settings({"DISCORD_TOKEN": "  "})


def test_invalid_number_names_variable():
    with pytest.raises(ConfigError, match="COLLECT_INTERVAL_MINUTES"):
        load_settings({"DISCORD_TOKEN": "x", "COLLECT_INTERVAL_MINUTES": "abc"})


@pytest.mark.parametrize(
    "var,value",
    [
        ("COLLECT_INTERVAL_MINUTES", "4"),
        ("DEFAULT_MIN_DISCOUNT", "0"),
        ("DEFAULT_MIN_DISCOUNT", "91"),
        ("MAX_POSTS_PER_CYCLE", "0"),
        ("MAX_POSTS_PER_CYCLE", "51"),
    ],
)
def test_out_of_range(var, value):
    with pytest.raises(ConfigError, match=var):
        load_settings({"DISCORD_TOKEN": "x", var: value})


def test_invalid_log_level():
    with pytest.raises(ConfigError, match="LOG_LEVEL"):
        load_settings({"DISCORD_TOKEN": "x", "LOG_LEVEL": "VERBOSE"})


def test_telegram_optional():
    s = load_settings({"DISCORD_TOKEN": "x"})
    assert s.telegram_token is None and s.telegram_chat_id is None


def test_telegram_configured():
    s = load_settings({"DISCORD_TOKEN": "x", "TELEGRAM_BOT_TOKEN": "1:a", "TELEGRAM_CHAT_ID": "@promos"})
    assert (s.telegram_token, s.telegram_chat_id) == ("1:a", "@promos")


@pytest.mark.parametrize("env", [{"TELEGRAM_BOT_TOKEN": "1:a"}, {"TELEGRAM_CHAT_ID": "@promos"}])
def test_telegram_needs_both(env):
    with pytest.raises(ConfigError, match="TELEGRAM"):
        load_settings({"DISCORD_TOKEN": "x", **env})
