import logging
from collections.abc import Awaitable, Callable, Mapping, Sequence
from datetime import UTC, datetime

import discord
from discord import app_commands
from discord.ext import tasks

from techdeals.categories import CATEGORY_GROUPS, GROUP_LABELS, category_group
from techdeals.collectors.base import Collector
from techdeals.config import Settings
from techdeals.pipeline import CycleReport, Deal, Destination, run_cycle
from techdeals.publishers.discord_embed import build_message
from techdeals.storage import Database, GuildConfig

log = logging.getLogger(__name__)

Send = Callable[[int, Deal, int | None], Awaitable[None]]  # canal, oferta, cargo a marcar


def build_destinations(
    configs: Sequence[GuildConfig],
    default_min_discount: int,
    send: Send,
    roles_by_guild: Mapping[int, Mapping[str, int]] | None = None,
) -> list[Destination]:
    destinations = []
    for config in configs:
        if config.channel_id is None:
            continue
        roles = (roles_by_guild or {}).get(config.guild_id, {})

        async def publish(
            deal: Deal, channel_id: int = config.channel_id, roles: Mapping[str, int] = roles
        ) -> None:
            group = category_group(deal.offer.category)
            await send(channel_id, deal, roles.get(group) if group else None)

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

    async def _send(self, channel_id: int, deal: Deal, role_id: int | None) -> None:
        channel = self.get_channel(channel_id) or await self.fetch_channel(channel_id)
        embed, view = build_message(deal)
        if role_id is None:
            await channel.send(embed=embed, view=view)
            return
        await channel.send(
            content=f"<@&{role_id}>",
            embed=embed,
            view=view,
            allowed_mentions=discord.AllowedMentions(
                everyone=False, users=False, roles=[discord.Object(id=role_id)]
            ),
        )

    async def run_once(self) -> CycleReport:
        configs = await self.db.list_guild_configs()
        roles = await self.db.all_category_roles()
        destinations = build_destinations(
            configs, self.settings.default_min_discount, self._send, roles
        )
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

        self._register_alert_commands()

    def _register_alert_commands(self) -> None:
        bot = self
        choices = [app_commands.Choice(name=label, value=key) for key, label in CATEGORY_GROUPS]

        async def reply(interaction: discord.Interaction, text: str) -> None:
            await interaction.response.send_message(text, ephemeral=True)

        async def role_for(interaction: discord.Interaction, key: str) -> discord.Role | None:
            roles = await bot.db.category_roles(interaction.guild_id)
            return interaction.guild.get_role(roles[key]) if key in roles else None

        alerta = app_commands.Group(
            name="alerta",
            description="Cargos marcados quando entra promoção de uma categoria",
            guild_only=True,
            default_permissions=discord.Permissions(manage_roles=True),
        )

        @alerta.command(name="criar", description="Cria o cargo de alerta de uma categoria")
        @app_commands.describe(categoria="Categoria que vai ganhar um cargo de alerta")
        @app_commands.choices(categoria=choices)
        async def criar(interaction: discord.Interaction, categoria: app_commands.Choice[str]) -> None:
            existing = await role_for(interaction, categoria.value)
            if existing:
                await reply(interaction, f"Essa categoria já tem o cargo {existing.mention}.")
                return
            if not interaction.guild.me.guild_permissions.manage_roles:
                await reply(
                    interaction,
                    "Preciso da permissão **Gerenciar cargos** para criar o cargo de alerta.",
                )
                return
            role = await interaction.guild.create_role(
                name=f"🔔 {categoria.name}", mentionable=True, reason="Alerta de promoções"
            )
            await bot.db.set_category_role(interaction.guild_id, categoria.value, role.id)
            await reply(
                interaction,
                f"Pronto! Promoções de **{categoria.name}** vão marcar {role.mention}. "
                f"Os membros entram com `/seguir` e saem com `/parar`.",
            )

        @alerta.command(name="remover", description="Remove o cargo de alerta de uma categoria")
        @app_commands.describe(categoria="Categoria que vai perder o cargo de alerta")
        @app_commands.choices(categoria=choices)
        async def remover(
            interaction: discord.Interaction, categoria: app_commands.Choice[str]
        ) -> None:
            role = await role_for(interaction, categoria.value)
            await bot.db.remove_category_role(interaction.guild_id, categoria.value)
            if role:
                try:
                    await role.delete(reason="Alerta de promoções removido")
                except discord.HTTPException:
                    log.warning("Não consegui apagar o cargo %s", role.id)
            await reply(interaction, f"Alerta de **{categoria.name}** removido.")

        @alerta.command(name="lista", description="Mostra os cargos de alerta deste servidor")
        async def lista(interaction: discord.Interaction) -> None:
            roles = await bot.db.category_roles(interaction.guild_id)
            if not roles:
                await reply(interaction, "Nenhum alerta criado ainda. Use `/alerta criar`.")
                return
            lines = [f"• {GROUP_LABELS.get(key, key)}: <@&{role_id}>" for key, role_id in roles.items()]
            await reply(interaction, "\n".join(lines))

        self.tree.add_command(alerta)

        async def toggle(
            interaction: discord.Interaction, categoria: app_commands.Choice[str], follow: bool
        ) -> None:
            role = await role_for(interaction, categoria.value)
            if role is None:
                await reply(
                    interaction,
                    f"**{categoria.name}** ainda não tem alerta neste servidor. "
                    "Peça a um admin para usar `/alerta criar`.",
                )
                return
            try:
                if follow:
                    await interaction.user.add_roles(role, reason="Seguiu alerta de promoções")
                else:
                    await interaction.user.remove_roles(role, reason="Parou alerta de promoções")
            except discord.Forbidden:
                await reply(
                    interaction,
                    f"Não consegui mexer no cargo {role.mention}: meu cargo precisa estar acima "
                    "dele na lista de cargos do servidor.",
                )
                return
            if follow:
                await reply(interaction, f"Feito! Você será avisado das promoções de **{categoria.name}**.")
            else:
                await reply(interaction, f"Você não será mais avisado de **{categoria.name}**.")

        @self.tree.command(name="seguir", description="Receba um aviso quando entrar promoção de uma categoria")
        @app_commands.guild_only()
        @app_commands.describe(categoria="Categoria que você quer seguir")
        @app_commands.choices(categoria=choices)
        async def seguir(interaction: discord.Interaction, categoria: app_commands.Choice[str]) -> None:
            await toggle(interaction, categoria, follow=True)

        @self.tree.command(name="parar", description="Pare de receber avisos de uma categoria")
        @app_commands.guild_only()
        @app_commands.describe(categoria="Categoria que você quer parar de seguir")
        @app_commands.choices(categoria=choices)
        async def parar(interaction: discord.Interaction, categoria: app_commands.Choice[str]) -> None:
            await toggle(interaction, categoria, follow=False)
