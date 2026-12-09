from datetime import UTC, datetime, timedelta

import pytest

from techdeals.storage import Database, GuildConfig, PriceStats

NOW = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
KEY = ("kabum", "1")


@pytest.fixture
async def db():
    database = await Database.open(":memory:")
    yield database
    await database.close()


async def test_record_price_only_on_change(db):
    t0, t1, t2 = NOW - timedelta(days=3), NOW - timedelta(days=2), NOW - timedelta(days=1)
    await db.record_price(KEY, 100, t0)
    await db.record_price(KEY, 100, t1)
    await db.record_price(KEY, 90, t2)
    assert await db.price_stats(KEY, NOW) == PriceStats(first_seen=t0, min_price_cents=90)


async def test_repeated_price_does_not_move_first_seen(db):
    t0, t1 = NOW - timedelta(days=2), NOW - timedelta(days=1)
    await db.record_price(KEY, 100, t0)
    await db.record_price(KEY, 100, t1)
    stats = await db.price_stats(KEY, NOW)
    assert stats.first_seen == t0


async def test_price_stats_window_includes_price_at_window_start(db):
    await db.record_price(KEY, 80, NOW - timedelta(days=40))
    await db.record_price(KEY, 120, NOW - timedelta(days=10))
    assert (await db.price_stats(KEY, NOW)).min_price_cents == 80


async def test_price_stats_ignores_prices_replaced_before_window(db):
    await db.record_price(KEY, 50, NOW - timedelta(days=60))
    await db.record_price(KEY, 80, NOW - timedelta(days=40))
    await db.record_price(KEY, 120, NOW - timedelta(days=10))
    assert (await db.price_stats(KEY, NOW)).min_price_cents == 80


async def test_price_stats_empty(db):
    assert await db.price_stats(KEY, NOW) == PriceStats(first_seen=None, min_price_cents=None)


async def test_price_history_is_per_product(db):
    await db.record_price(("kabum", "2"), 10, NOW - timedelta(days=1))
    await db.record_price(KEY, 100, NOW - timedelta(days=1))
    assert (await db.price_stats(KEY, NOW)).min_price_cents == 100


async def test_published_roundtrip_per_destination(db):
    await db.mark_published("discord:1", KEY, 100, NOW)
    assert await db.last_published_price("discord:1", KEY) == 100
    assert await db.last_published_price("discord:2", KEY) is None
    await db.mark_published("discord:1", KEY, 90, NOW + timedelta(hours=1))
    assert await db.last_published_price("discord:1", KEY) == 90


async def test_guild_config(db):
    assert await db.get_guild_config(1) is None
    await db.set_min_discount(1, 30)
    assert await db.get_guild_config(1) == GuildConfig(guild_id=1, channel_id=None, min_discount=30)
    assert await db.list_guild_configs() == []
    await db.set_channel(1, 555)
    assert await db.list_guild_configs() == [GuildConfig(guild_id=1, channel_id=555, min_discount=30)]


async def test_set_channel_keeps_min_discount_and_overwrites_channel(db):
    await db.set_channel(1, 555)
    await db.set_channel(1, 777)
    assert await db.get_guild_config(1) == GuildConfig(guild_id=1, channel_id=777, min_discount=None)


async def test_delete_guild_config(db):
    await db.set_channel(1, 555)
    await db.set_channel(2, 777)
    await db.delete_guild_config(1)
    assert await db.get_guild_config(1) is None
    assert [c.guild_id for c in await db.list_guild_configs()] == [2]


async def test_open_creates_parent_dir(tmp_path):
    path = tmp_path / "a" / "b.db"
    database = await Database.open(path)
    await database.close()
    assert path.exists()


async def test_data_survives_reopen(tmp_path):
    path = tmp_path / "x.db"
    database = await Database.open(path)
    await database.mark_published("discord:1", KEY, 100, NOW)
    await database.close()
    database = await Database.open(path)
    assert await database.last_published_price("discord:1", KEY) == 100
    await database.close()


async def test_record_prices_bulk_only_on_change(db):
    t0, t1 = NOW - timedelta(days=2), NOW - timedelta(days=1)
    await db.record_prices([(KEY, 100), (("kabum", "2"), 50)], t0)
    await db.record_prices([(KEY, 100), (("kabum", "2"), 40)], t1)
    assert await db.price_stats(KEY, NOW) == PriceStats(first_seen=t0, min_price_cents=100)
    assert await db.price_stats(("kabum", "2"), NOW) == PriceStats(first_seen=t0, min_price_cents=40)


async def test_published_prices_for_destination(db):
    await db.mark_published("discord:1", KEY, 100, NOW)
    await db.mark_published("discord:2", ("kabum", "2"), 50, NOW)
    assert await db.published_prices("discord:1") == {KEY: 100}


async def test_category_roles(db):
    await db.set_category_role(1, "gpu", 111)
    await db.set_category_role(1, "cpu", 222)
    await db.set_category_role(2, "gpu", 333)
    await db.set_category_role(1, "gpu", 444)
    assert await db.category_roles(1) == {"gpu": 444, "cpu": 222}
    await db.remove_category_role(1, "cpu")
    assert await db.all_category_roles() == {1: {"gpu": 444}, 2: {"gpu": 333}}


async def test_delete_guild_config_also_removes_roles(db):
    await db.set_channel(1, 10)
    await db.set_category_role(1, "gpu", 111)
    await db.delete_guild_config(1)
    assert await db.category_roles(1) == {}
