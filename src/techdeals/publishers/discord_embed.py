import discord

from techdeals.money import format_brl
from techdeals.pipeline import Deal

BRAND = "tek-deals"
STORE_NAMES = {"kabum": "KaBuM!"}
STORE_COLORS = {"kabum": 0xF17A28}
_TITLE_LIMIT = 256


def _title(text: str) -> str:
    return text if len(text) <= _TITLE_LIMIT else text[: _TITLE_LIMIT - 1] + "…"


def build_message(deal: Deal) -> tuple[discord.Embed, discord.ui.View]:
    offer = deal.offer
    lines = [f"**{format_brl(offer.price_cents)}** no PIX"]
    if offer.installments:
        lines.append(f"ou {offer.installments}")
    discount = f"**{offer.discount_pct}% OFF**"
    if deal.lowest_30d:
        discount += " · 🔥 Menor preço em 30 dias"
    lines.append(discount)
    if offer.ends_at:
        lines.append(f"Termina <t:{int(offer.ends_at.timestamp())}:R>")

    store = STORE_NAMES.get(offer.store, offer.store)
    embed = discord.Embed(
        title=_title(offer.title),
        url=deal.url,
        description="\n".join(lines),
        color=STORE_COLORS.get(offer.store, 0x5865F2),
    )
    if offer.image_url:
        embed.set_image(url=offer.image_url)
    embed.set_footer(text=f"{store} · {BRAND}")

    view = discord.ui.View(timeout=None)
    view.add_item(discord.ui.Button(style=discord.ButtonStyle.link, label="Ver oferta", url=deal.url))
    return embed, view
