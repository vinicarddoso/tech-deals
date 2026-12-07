from datetime import UTC, datetime

from techdeals.bot import build_destinations, status_text
from techdeals.pipeline import CycleReport
from techdeals.storage import GuildConfig


async def test_build_destinations_uses_default_min_discount():
    async def send(channel_id, deal):
        pass

    ds = build_destinations([GuildConfig(1, 10, None), GuildConfig(2, 20, 35)], 20, send)
    assert [(d.key, d.min_discount) for d in ds] == [("discord:10", 20), ("discord:20", 35)]


async def test_destination_publish_calls_send_with_channel():
    calls = []

    async def send(channel_id, deal):
        calls.append((channel_id, deal))

    ds = build_destinations([GuildConfig(1, 10, None), GuildConfig(2, 20, None)], 20, send)
    await ds[0].publish("deal-a")
    await ds[1].publish("deal-b")
    assert calls == [(10, "deal-a"), (20, "deal-b")]


async def test_configs_without_channel_are_skipped():
    async def send(channel_id, deal):
        pass

    assert build_destinations([GuildConfig(1, None, 30)], 20, send) == []


def test_status_before_first_cycle():
    text = status_text(None, None, 20)
    assert "não configurado — use /canal" in text
    assert "20% (padrão)" in text
    assert "ainda não rodou" in text


def test_status_shows_only_this_servers_errors():
    report = CycleReport(
        started_at=datetime(2026, 12, 7, tzinfo=UTC),
        collected=100,
        tech=90,
        published=7,
        errors=["kabum: Kabum respondeu 403", "discord:10: Missing Access", "discord:20: Unknown Channel"],
    )
    text = status_text(GuildConfig(1, 10, 30), report, 20)
    assert "<#10>" in text and "30%" in text
    assert "100 coletadas / 90 de tecnologia / 7 publicadas" in text
    assert "⚠️ kabum: Kabum respondeu 403" in text
    assert "⚠️ discord:10: Missing Access" in text
    assert "discord:20" not in text


async def test_leaving_a_guild_deletes_its_config():
    from types import SimpleNamespace

    from techdeals.bot import TechDealsBot
    from techdeals.config import load_settings
    from techdeals.storage import Database

    db = await Database.open(":memory:")
    try:
        await db.set_channel(1, 10)
        bot = TechDealsBot(load_settings({"DISCORD_TOKEN": "x"}), db, [])
        await bot.on_guild_remove(SimpleNamespace(id=1))
        assert await db.get_guild_config(1) is None
    finally:
        await db.close()
