from dataclasses import replace

from kabum_factory import kabum_item, kabum_page
from techdeals.collectors.kabum import parse_offers_page
from techdeals.pipeline import Deal
from techdeals.publishers.discord_embed import build_message

OFFER = parse_offers_page(kabum_page([kabum_item()]))[0][0]


def deal(**offer_changes) -> Deal:
    lowest = offer_changes.pop("lowest_30d", False)
    return Deal(offer=replace(OFFER, **offer_changes), url=OFFER.url, lowest_30d=lowest)


async def test_basic_message():
    embed, view = build_message(deal())
    assert embed.title.startswith("Carregador USB-C")
    assert embed.url == OFFER.url
    assert embed.description.splitlines()[:3] == [
        "**R$ 129,99** no PIX",
        "ou 5x de R$ 28,88",
        "**13% OFF**",
    ]
    assert "Termina <t:1798722000:R>" in embed.description
    assert embed.image.url == OFFER.image_url
    assert embed.footer.text == "KaBuM! · tek-deals"
    assert embed.color.value == 0xF17A28
    [button] = view.children
    assert button.label == "Ver oferta" and button.url == OFFER.url


async def test_lowest_price_badge():
    embed, _ = build_message(deal(lowest_30d=True))
    assert "**13% OFF** · 🔥 Menor preço em 30 dias" in embed.description.splitlines()


async def test_optional_parts_omitted():
    embed, _ = build_message(deal(installments=None, ends_at=None, image_url=None))
    assert embed.description.splitlines() == ["**R$ 129,99** no PIX", "**13% OFF**"]
    assert embed.image.url is None


async def test_long_title_truncated():
    embed, _ = build_message(deal(title="x" * 300))
    assert len(embed.title) == 256 and embed.title.endswith("…")


async def test_button_uses_deal_url_not_offer_url():
    d = Deal(offer=OFFER, url=OFFER.url + "?tag=meu", lowest_30d=False)
    embed, view = build_message(d)
    assert embed.url == d.url and view.children[0].url == d.url
