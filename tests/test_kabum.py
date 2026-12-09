from datetime import UTC, datetime

import httpx
import pytest
import respx

from kabum_factory import kabum_item, kabum_page
from techdeals.collectors.base import CollectorError, ParseError
from techdeals.collectors.kabum import OFFERS_URL, KabumCollector, parse_offers_page


def test_parse_maps_fields():
    offers, total = parse_offers_page(kabum_page([kabum_item()], total=39))
    o = offers[0]
    assert total == 39
    assert o.store == "kabum" and o.product_id == "208371"
    assert o.title == "Carregador USB-C de 20W Apple Branco Original - MUVU3BZ/A"
    assert o.url == (
        "https://www.kabum.com.br/produto/208371/"
        "carregador-usb-c-de-20w-apple-branco-original-muvu3bz-a"
    )
    assert o.image_url == "https://images1.kabum.com.br/produtos/fotos/208371/x_m.jpg"
    assert o.category == "Celular & Smartphone/Acessórios para Smartphones"
    assert (o.price_cents, o.regular_price_cents, o.discount_pct) == (12999, 16656, 13)
    assert o.installments == "5x de R$ 28,88" and o.stock == 120
    assert o.ends_at == datetime.fromtimestamp(1798722000, UTC)


def test_parse_raises_without_next_data():
    with pytest.raises(ParseError):
        parse_offers_page("<html><body>captcha</body></html>")


def test_parse_raises_on_unexpected_structure():
    html = '<script id="__NEXT_DATA__" type="application/json">{"props": {}}</script>'
    with pytest.raises(ParseError):
        parse_offers_page(html)


def test_parse_skips_malformed_items():
    items = [
        kabum_item(code=1),
        kabum_item(code=2, priceWithDiscount=None),
        kabum_item(code=3, priceWithDiscount=0),
        kabum_item(code=4),
    ]
    offers, _ = parse_offers_page(kabum_page(items))
    assert [o.product_id for o in offers] == ["1", "4"]


@pytest.mark.parametrize(
    "bad",
    [
        {"price": "N/D"},
        {"oldPrice": "N/D", "price": 0},
        {"offerDiscount": "treze"},
        {"offerDates": {"endDate": "2026-12-31T23:59:59"}},
        {"offerDates": {"endDate": 10**18}},
        {"offerDates": "amanhã"},
    ],
)
def test_parse_skips_items_with_bad_secondary_fields(bad):
    items = [kabum_item(code=1), kabum_item(code=2, **bad), kabum_item(code=3)]
    offers, _ = parse_offers_page(kabum_page(items))
    assert [o.product_id for o in offers] == ["1", "3"]


def test_parse_accepts_fractional_discount():
    o = parse_offers_page(kabum_page([kabum_item(offerDiscount="13.5")]))[0][0]
    assert o.discount_pct == 13


def test_parse_handles_missing_optional_fields():
    item = kabum_item(image="", maxInstallment="", offerDates=None)
    o = parse_offers_page(kabum_page([item]))[0][0]
    assert o.image_url is None and o.installments is None and o.ends_at is None


def test_parse_regular_price_falls_back():
    o = parse_offers_page(kabum_page([kabum_item(price=0, oldPrice=200.0)]))[0][0]
    assert o.regular_price_cents == 20000
    o = parse_offers_page(kabum_page([kabum_item(price=0, oldPrice=0)]))[0][0]
    assert o.regular_price_cents == 12999


def _route(page: int):
    return respx.get(OFFERS_URL, params={"pagina": str(page)})


def _collector(client, sleeps, **kw):
    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    return KabumCollector(client, sleep=fake_sleep, **kw)


@respx.mock
async def test_collect_walks_pages_and_dedupes():
    _route(1).respond(200, text=kabum_page([kabum_item(code=1), kabum_item(code=2)], total=2))
    _route(2).respond(200, text=kabum_page([kabum_item(code=2), kabum_item(code=3)], page=2, total=2))
    sleeps: list[float] = []
    async with httpx.AsyncClient() as client:
        offers = await _collector(client, sleeps).collect()
    assert [o.product_id for o in offers] == ["1", "2", "3"]
    assert sleeps == [1.5]


@respx.mock
async def test_collect_respects_max_pages():
    r1 = _route(1).respond(200, text=kabum_page([kabum_item(code=1)], total=39))
    r2 = _route(2).respond(200, text=kabum_page([kabum_item(code=2)], page=2, total=39))
    r3 = _route(3).respond(200, text=kabum_page([kabum_item(code=3)], page=3, total=39))
    async with httpx.AsyncClient() as client:
        offers = await _collector(client, [], max_pages=2).collect()
    assert [o.product_id for o in offers] == ["1", "2"]
    assert (r1.call_count, r2.call_count, r3.call_count) == (1, 1, 0)


@respx.mock
async def test_collect_raises_on_http_error():
    _route(1).respond(403, text="blocked")
    async with httpx.AsyncClient() as client:
        with pytest.raises(CollectorError, match="403"):
            await _collector(client, []).collect()


@respx.mock
async def test_collect_raises_on_network_error():
    _route(1).mock(side_effect=httpx.ConnectTimeout("timeout"))
    async with httpx.AsyncClient() as client:
        with pytest.raises(CollectorError):
            await _collector(client, []).collect()


@respx.mock
async def test_collect_keeps_partial_result_on_unexpected_error_in_later_page():
    _route(1).respond(200, text=kabum_page([kabum_item(code=1)], total=3))
    _route(2).mock(side_effect=ValueError("algo inesperado"))
    async with httpx.AsyncClient() as client:
        offers = await _collector(client, []).collect()
    assert [o.product_id for o in offers] == ["1"]


@respx.mock
async def test_collect_keeps_partial_result_when_later_page_fails():
    _route(1).respond(200, text=kabum_page([kabum_item(code=1)], total=3))
    _route(2).respond(500, text="oops")
    async with httpx.AsyncClient() as client:
        offers = await _collector(client, []).collect()
    assert [o.product_id for o in offers] == ["1"]


@respx.mock
async def test_collect_reports_warning_when_stopping_early():
    _route(1).respond(200, text=kabum_page([kabum_item(code=1)], total=3))
    _route(2).respond(500, text="oops")
    async with httpx.AsyncClient() as client:
        collector = _collector(client, [])
        await collector.collect()
    assert collector.warnings == ["leu só 1 de 3 páginas (Kabum respondeu 500)"]


@respx.mock
async def test_collect_clears_warnings_on_full_read():
    _route(1).respond(200, text=kabum_page([kabum_item(code=1)], total=1))
    async with httpx.AsyncClient() as client:
        collector = _collector(client, [])
        collector.warnings = ["antigo"]
        await collector.collect()
    assert collector.warnings == []
