import asyncio
import json
import logging
import re
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

import httpx

from techdeals.collectors.base import CollectorError, ParseError
from techdeals.models import Offer

log = logging.getLogger(__name__)

STORE = "kabum"
OFFERS_URL = "https://www.kabum.com.br/ofertas/ofertaskabum"
PRODUCT_URL = "https://www.kabum.com.br/produto/{code}/{slug}"

_NEXT_DATA = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.DOTALL)


def _cents(value) -> int:
    return round(float(value) * 100) if value else 0


_BAD_ITEM = (KeyError, TypeError, ValueError, AttributeError, OSError, OverflowError)


def _parse_item(item: dict) -> Offer | None:
    """Converte um item da Kabum em Offer; devolve None se qualquer campo vier inválido."""
    try:
        code = item["code"]
        title = item["name"]
        price_cents = _cents(item.get("priceWithDiscount"))
        if not code or not title or price_cents <= 0:
            return None
        regular = _cents(item.get("price")) or _cents(item.get("oldPrice")) or price_cents
        end = (item.get("offerDates") or {}).get("endDate")
        return Offer(
            store=STORE,
            product_id=str(code),
            title=title,
            url=PRODUCT_URL.format(code=code, slug=item.get("friendlyName") or ""),
            image_url=item.get("image") or None,
            category=item.get("category") or "",
            price_cents=price_cents,
            regular_price_cents=regular,
            discount_pct=int(float(item.get("offerDiscount") or 0)),
            installments=item.get("maxInstallment") or None,
            stock=item.get("quantity"),
            ends_at=datetime.fromtimestamp(end, UTC) if end else None,
        )
    except _BAD_ITEM:
        return None


def parse_offers_page(html: str) -> tuple[list[Offer], int]:
    """Lê as ofertas e o total de páginas do HTML da página de ofertas da Kabum."""
    match = _NEXT_DATA.search(html)
    if not match:
        raise ParseError("Kabum: página sem __NEXT_DATA__ (layout mudou ou acesso bloqueado)")
    try:
        server = json.loads(match.group(1))["props"]["pageProps"]["dataOfferServer"]
        items = server["data"]
        total = int(server["pagination"]["total"])
    except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        raise ParseError(f"Kabum: estrutura de dados inesperada ({exc!r})") from exc

    offers = []
    for item in items:
        offer = _parse_item(item) if isinstance(item, dict) else None
        if offer is None:
            log.warning("Kabum: item ignorado por dados incompletos: %r", str(item)[:200])
            continue
        offers.append(offer)
    return offers, total


class KabumCollector:
    store = STORE

    def __init__(
        self,
        client: httpx.AsyncClient,
        *,
        delay_seconds: float = 1.5,
        max_pages: int = 60,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._client = client
        self._delay = delay_seconds
        self._max_pages = max_pages
        self._sleep = sleep
        self.warnings: list[str] = []

    async def _fetch(self, page: int) -> tuple[list[Offer], int]:
        try:
            response = await self._client.get(OFFERS_URL, params={"pagina": str(page)})
        except httpx.HTTPError as exc:
            raise CollectorError(f"Kabum: falha de rede ({exc.__class__.__name__})") from exc
        if response.status_code != 200:
            raise CollectorError(f"Kabum respondeu {response.status_code}")
        return parse_offers_page(response.text)

    async def collect(self) -> list[Offer]:
        self.warnings = []
        offers, total = await self._fetch(1)
        last_page = min(total, self._max_pages)
        for page in range(2, last_page + 1):
            await self._sleep(self._delay)
            try:
                page_offers, _ = await self._fetch(page)
            except Exception as exc:  # páginas seguintes: fica com o que já leu
                log.warning("Kabum: parando na página %d: %r", page, exc)
                reason = str(exc) or exc.__class__.__name__
                self.warnings.append(f"leu só {page - 1} de {last_page} páginas ({reason})")
                break
            offers.extend(page_offers)

        seen: set[str] = set()
        unique = []
        for offer in offers:
            if offer.product_id not in seen:
                seen.add(offer.product_id)
                unique.append(offer)
        return unique
