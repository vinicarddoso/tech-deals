import json
from dataclasses import replace

import httpx
import pytest
import respx

from kabum_factory import kabum_item, kabum_page
from techdeals.collectors.kabum import parse_offers_page
from techdeals.pipeline import Deal
from techdeals.publishers.telegram import TelegramError, TelegramPublisher, build_caption

TOKEN = "123456:SEGREDO-abc"
API = f"https://api.telegram.org/bot{TOKEN}"
OFFER = parse_offers_page(kabum_page([kabum_item()]))[0][0]


def deal(**changes) -> Deal:
    lowest = changes.pop("lowest_30d", False)
    return Deal(offer=replace(OFFER, **changes), url=OFFER.url, lowest_30d=lowest)


def test_caption():
    lines = build_caption(deal(lowest_30d=True)).splitlines()
    assert lines == [
        "<b>Carregador USB-C de 20W Apple Branco Original - MUVU3BZ/A</b>",
        "",
        "💰 <b>R$ 129,99</b> no PIX",
        "ou 5x de R$ 28,88",
        "🏷️ <b>13% OFF</b> · 🔥 Menor preço em 30 dias",
        "⏰ Termina em 31/12 às 10:00",
        "",
        "🛒 KaBuM!",
    ]


def test_caption_escapes_html_and_skips_missing_parts():
    text = build_caption(deal(title="SSD <1TB> & cia", installments=None, ends_at=None))
    assert "<b>SSD &lt;1TB&gt; &amp; cia</b>" in text
    assert "ou " not in text and "Termina" not in text


def test_caption_fits_telegram_limit():
    assert len(build_caption(deal(title="x" * 2000))) <= 1024


def test_key():
    assert TelegramPublisher(httpx.AsyncClient(), TOKEN, "@promos").key == "telegram:@promos"


@respx.mock
async def test_publish_sends_photo_with_button():
    route = respx.post(f"{API}/sendPhoto").respond(200, json={"ok": True, "result": {}})
    async with httpx.AsyncClient() as client:
        await TelegramPublisher(client, TOKEN, "@promos").publish(deal())
    body = json.loads(route.calls[0].request.content)
    assert body["chat_id"] == "@promos"
    assert body["photo"] == OFFER.image_url
    assert body["parse_mode"] == "HTML"
    assert body["caption"] == build_caption(deal())
    assert body["reply_markup"] == {"inline_keyboard": [[{"text": "Ver oferta", "url": OFFER.url}]]}


@respx.mock
async def test_publish_without_image_sends_message():
    route = respx.post(f"{API}/sendMessage").respond(200, json={"ok": True, "result": {}})
    async with httpx.AsyncClient() as client:
        await TelegramPublisher(client, TOKEN, "@promos").publish(deal(image_url=None))
    body = json.loads(route.calls[0].request.content)
    assert body["text"] == build_caption(deal(image_url=None))


@respx.mock
async def test_photo_rejected_falls_back_to_message():
    respx.post(f"{API}/sendPhoto").respond(
        400, json={"ok": False, "description": "Bad Request: wrong file identifier/HTTP URL specified"}
    )
    message = respx.post(f"{API}/sendMessage").respond(200, json={"ok": True, "result": {}})
    async with httpx.AsyncClient() as client:
        await TelegramPublisher(client, TOKEN, "@promos").publish(deal())
    assert message.call_count == 1


@respx.mock
async def test_api_error_raises_without_leaking_token():
    respx.post(f"{API}/sendPhoto").respond(
        403, json={"ok": False, "description": "Forbidden: bot is not a member of the channel chat"}
    )
    async with httpx.AsyncClient() as client:
        with pytest.raises(TelegramError) as info:
            await TelegramPublisher(client, TOKEN, "@promos").publish(deal())
    assert "not a member" in str(info.value)
    assert TOKEN not in str(info.value)


@respx.mock
async def test_network_error_raises_without_leaking_token():
    respx.post(f"{API}/sendPhoto").mock(side_effect=httpx.ConnectError(f"falhou {API}/sendPhoto"))
    async with httpx.AsyncClient() as client:
        with pytest.raises(TelegramError) as info:
            await TelegramPublisher(client, TOKEN, "@promos").publish(deal())
    assert TOKEN not in str(info.value)
    assert info.value.__cause__ is None
