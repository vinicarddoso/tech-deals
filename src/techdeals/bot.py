import logging
from collections.abc import Awaitable, Callable, Sequence
from datetime import UTC, datetime

import discord
from discord import app_commands
from discord.ext import tasks

from techdeals.collectors.base import Collector
from techdeals.config import Settings
from techdeals.pipeline import CycleReport, Deal, Destination, run_cycle
from techdeals.publishers.discord_embed import build_message
from techdeals.storage import Database, GuildConfig

log = logging.getLogger(__name__)

Send = Callable[[int, Deal], Awaitable[None]]


def build_destinations(
    configs: Sequence[GuildConfig], default_min_discount: int, send: Send
) -> list[Destination]:
    destinations = []
    for config in configs:
        if config.channel_id is None:
            continue

        async def publish(deal: Deal, channel_id: int = config.channel_id) -> None:
            await send(channel_id, deal)

        destinations.append(
            Destination(
                key=f"discord:{config.channel_id}",
                min_discount=config.min_discount or default_min_discount,
                publish=publish,
            )
        )
    return destinations


_DESTINATION_PREFIXES = ("discord:", "telegram:")


def status_text(
    config: GuildConfig | None, report: CycleReport | None, default_min_discount: int
) -> str:
    """Texto do /status. Mostra só os erros de coleta e os do canal deste servidor."""
    channel_id = config.channel_id if config else None
    min_discount = config.min_discount if config else None
    lines = [
        f"**Canal:** {f'<#{channel_id}>' if channel_id else 'não configurado — use /canal'}",
        "**Desconto mínimo:** "
        + (f"{min_discount}%" if min_discount else f"{default_min_discount}% (padrão)"),
    ]
    if report is None:
        lines.append("**Última rodada:** ainda não rodou")
        return "\n".join(lines)

    lines.append(f"**Última rodada:** <t:{int(report.started_at.timestamp())}:R>")
    lines.append(
        f"{report.collected} coletadas / {report.tech} de tecnologia"
        f" / {report.published} publicadas"
    )
    own = f"discord:{channel_id}:"
    relevant = [
        e for e in report.errors if not e.startswith(_DESTINATION_PREFIXES) or e.startswith(own)
    ]
    lines.extend(f"⚠️ {error}" for error in relevant[:10])
    return "\n".join(lines)


class TechDealsBot(discord.Client):
    def __init__(
        self,
        settings: Settings,
        db: Database,
        collectors: Sequence[Collector],
        extra_destinations: Sequence[Destination] = (),
    ) -> None:
        intents = discord.Intents.none()
        intents.guilds = True
        super().__init__(intents=intents)
        self.settings = settings
        self.db = db
        self.collectors = list(collectors)
        self.extra_destinations = list(extra_destinations)  # ex.: canal do Telegram
        self.tree = app_commands.CommandTree(self)
        self.last_report: CycleReport | None = None
        self._loop = tasks.loop(minutes=settings.interval_minutes)(self._tick)
        self._loop.before_loop(self._wait_ready)
        self._register_commands()

    async def setup_hook(self) -> None:
        await self.tree.sync()
        self._loop.start()

    async def close(self) -> None:
        self._loop.cancel()
        await super().close()

    async def _wait_ready(self) -> None:
        await self.wait_until_ready()

    async def _tick(self) -> None:
        try:
            await self.run_once()
        except Exception:
            log.exception("Rodada de coleta falhou")

    async def _send(self, channel_id: int, deal: Deal) -> None:
        channel = self.get_channel(channel_id) or await self.fetch_channel(channel_id)
        embed, view = build_message(deal)
        await channel.send(embed=embed, view=view)

    async def run_once(self) -> CycleReport:
        configs = await self.db.list_guild_configs()
        destinations = build_destinations(configs, self.settings.default_min_discount, self._send)
        destinations += self.extra_destinations
        report = await run_cycle(
            self.collectors,
            self.db,
            destinations,
            now=datetime.now(UTC),
            max_posts_per_destination=self.settings.max_posts_per_cycle,
        )
        self.last_report = report
        log.info(
            "Rodada: %d coletadas, %d de tecnologia, %d publicadas, %d erros",
            report.collected,
            report.tech,
            report.published,
            len(report.errors),
        )
        return report

    async def on_guild_remove(self, guild: discord.Guild) -> None:
        await self.db.delete_guild_config(guild.id)
        log.info("Removido do servidor %s; configuração apagada", guild.id)

    def _register_commands(self) -> None:
        bot = self

        @self.tree.command(name="canal", description="Define o canal onde as promoções serão postadas")
        @app_commands.guild_only()
        @app_commands.default_permissions(manage_guild=True)
        @app_commands.describe(canal="Canal de texto que vai receber as promoções")
        async def canal(interaction: discord.Interaction, canal: discord.TextChannel) -> None:
            perms = canal.permissions_for(interaction.guild.me)
            if not (perms.view_channel and perms.send_messages and perms.embed_links):
                await interaction.response.send_message(
                    f"Não tenho permissão para enviar mensagens com embed em {canal.mention}.",
                    ephemeral=True,
                )
                return
            await bot.db.set_channel(interaction.guild_id, canal.id)
            await interaction.response.send_message(
                f"Pronto! As promoções serão postadas em {canal.mention}.", ephemeral=True
            )

        @self.tree.command(
            name="desconto-minimo", description="Define o desconto mínimo para publicar uma promoção"
        )
        @app_commands.guild_only()
        @app_commands.default_permissions(manage_guild=True)
        @app_commands.describe(porcentagem="Desconto mínimo, de 1 a 90")
        async def desconto_minimo(
            interaction: discord.Interaction, porcentagem: app_commands.Range[int, 1, 90]
        ) -> None:
            await bot.db.set_min_discount(interaction.guild_id, porcentagem)
            await interaction.response.send_message(
                f"Desconto mínimo definido em {porcentagem}%.", ephemeral=True
            )

        @self.tree.command(name="status", description="Mostra a configuração e a última rodada do bot")
        @app_commands.guild_only()
        @app_commands.default_permissions(manage_guild=True)
        async def status(interaction: discord.Interaction) -> None:
            config = await bot.db.get_guild_config(interaction.guild_id)
            text = status_text(config, bot.last_report, bot.settings.default_min_discount)
            await interaction.response.send_message(text, ephemeral=True)
