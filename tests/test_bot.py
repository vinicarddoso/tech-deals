from datetime import UTC, datetime

from techdeals.bot import build_destinations, status_text
from techdeals.pipeline import CycleReport
from techdeals.storage import GuildConfig

from techdeals.models import Offer
from techdeals.pipeline import Deal

GPU_DEAL = Deal(
    offer=Offer(
        store="kabum", product_id="9", title="RTX", url="https://www.kabum.com.br/produto/9/x",
        image_url=None, category="Hardware/Placa de vídeo (VGA)", price_cents=100000,
        regular_price_cents=150000, discount_pct=30, installments=None, stock=1, ends_at=None,
    ),
    url="https://www.kabum.com.br/produto/9/x",
    lowest_30d=False,
)


async def test_build_destinations_uses_default_min_discount():
    async def send(channel_id, deal):
        pass

    ds = build_destinations([GuildConfig(1, 10, None), GuildConfig(2, 20, 35)], 20, send)
    assert [(d.key, d.min_discount) for d in ds] == [("discord:10", 20), ("discord:20", 35)]


async def test_destination_publish_calls_send_with_channel():
    calls = []

    async def send(channel_id, deal, role_id):
        calls.append((channel_id, deal, role_id))

    ds = build_destinations([GuildConfig(1, 10, None), GuildConfig(2, 20, None)], 20, send)
    await ds[0].publish(GPU_DEAL)
    await ds[1].publish(GPU_DEAL)
    assert calls == [(10, GPU_DEAL, None), (20, GPU_DEAL, None)]


async def test_destination_mentions_the_category_role_of_its_guild():
    calls = []

    async def send(channel_id, deal, role_id):
        calls.append((channel_id, role_id))

    roles = {1: {"gpu": 111}, 2: {"cpu": 222}}
    ds = build_destinations([GuildConfig(1, 10, None), GuildConfig(2, 20, None)], 20, send, roles)
    await ds[0].publish(GPU_DEAL)
    await ds[1].publish(GPU_DEAL)
    assert calls == [(10, 111), (20, None)]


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


async def test_run_once_also_publishes_to_extra_destinations():
    from datetime import timedelta
    from types import SimpleNamespace

    from techdeals.bot import TechDealsBot
    from techdeals.config import load_settings
    from techdeals.models import Offer
    from techdeals.pipeline import Destination
    from techdeals.storage import Database

    offer = Offer(
        store="kabum", product_id="1", title="SSD", url="https://www.kabum.com.br/produto/1/x",
        image_url=None, category="Hardware/SSD", price_cents=10000, regular_price_cents=20000,
        discount_pct=30, installments=None, stock=5,
        ends_at=datetime.now(UTC) + timedelta(days=1),
    )

    async def collect():
        return [offer]

    posted = []

    async def publish(deal):
        posted.append(deal)

    db = await Database.open(":memory:")
    try:
        collector = SimpleNamespace(store="kabum", warnings=[], collect=collect)
        telegram = Destination(key="telegram:@promos", min_discount=20, publish=publish)
        bot = TechDealsBot(load_settings({"DISCORD_TOKEN": "x"}), db, [collector], [telegram])
        report = await bot.run_once()
    finally:
        await db.close()
    assert [d.offer.product_id for d in posted] == ["1"]
    assert report.published == 1


def test_status_hides_telegram_errors_from_servers():
    report = CycleReport(
        started_at=datetime(2026, 12, 7, tzinfo=UTC),
        errors=["telegram:@promos: Forbidden"],
    )
    assert "telegram" not in status_text(GuildConfig(1, 10, None), report, 20)


async def test_commands_registered():
    from techdeals.bot import TechDealsBot
    from techdeals.config import load_settings
    from techdeals.storage import Database

    db = await Database.open(":memory:")
    try:
        bot = TechDealsBot(load_settings({"DISCORD_TOKEN": "x"}), db, [])
        commands = {c.name: c for c in bot.tree.get_commands()}
    finally:
        await db.close()
    assert set(commands) == {"canal", "desconto-minimo", "status", "alerta", "seguir", "parar"}
    assert {c.name for c in commands["alerta"].commands} == {"criar", "remover", "lista"}
    seguir_choices = commands["seguir"].parameters[0].choices
    assert [c.value for c in seguir_choices][:2] == ["gpu", "cpu"]
    assert commands["alerta"].default_permissions.manage_roles
    assert commands["seguir"].default_permissions is None
