from techdeals.bot import build_destinations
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
