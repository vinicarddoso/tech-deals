import html
import logging
from datetime import timedelta, timezone

import httpx

from techdeals.money import format_brl
from techdeals.pipeline import Deal

log = logging.getLogger(__name__)

API_URL = "https://api.telegram.org/bot{token}/{method}"
BRASILIA = timezone(timedelta(hours=-3))  # o Brasil não tem mais horário de verão
STORE_NAMES = {"kabum": "KaBuM!"}
_CAPTION_LIMIT = 1024


class TelegramError(Exception):
    """O Telegram recusou ou não recebeu a mensagem."""


def build_caption(deal: Deal) -> str:
    offer = deal.offer
    details = [f"💰 <b>{format_brl(offer.price_cents)}</b> no PIX"]
    if offer.installments:
        details.append(f"ou {html.escape(offer.installments)}")
    discount = f"🏷️ <b>{offer.discount_pct}% OFF</b>"
    if deal.lowest_30d:
        discount += " · 🔥 Menor preço em 30 dias"
    details.append(discount)
    if offer.ends_at:
        end = offer.ends_at.astimezone(BRASILIA)
        details.append(f"⏰ Termina em {end:%d/%m} às {end:%H:%M}")
    footer = f"🛒 {STORE_NAMES.get(offer.store, offer.store)}"

    rest = "\n\n" + "\n".join(details) + "\n\n" + footer
    room = _CAPTION_LIMIT - len(rest) - len("<b></b>")
    title = offer.title if len(offer.title) <= room else offer.title[: room - 1] + "…"
    title = html.escape(title)
    while len(title) > room:  # escapar (&amp; etc.) pode alongar o título
        title = title[:-2] + "…"
    return f"<b>{title}</b>{rest}"


class TelegramPublisher:
    def __init__(self, client: httpx.AsyncClient, token: str, chat_id: str) -> None:
        self._client = client
        self._token = token
        self.chat_id = chat_id
        self.key = f"telegram:{chat_id}"

    async def _call(self, method: str, payload: dict) -> httpx.Response:
        url = API_URL.format(token=self._token, method=method)
        try:
            return await self._client.post(url, json=payload)
        except httpx.HTTPError as exc:
            # a mensagem original contém a URL com o token: nunca repassar
            raise TelegramError(f"falha de rede ({exc.__class__.__name__})") from None

    @staticmethod
    def _description(response: httpx.Response) -> str:
        try:
            return response.json().get("description") or f"HTTP {response.status_code}"
        except ValueError:
            return f"HTTP {response.status_code}"

    async def publish(self, deal: Deal) -> None:
        caption = build_caption(deal)
        markup = {"inline_keyboard": [[{"text": "Ver oferta", "url": deal.url}]]}
        common = {"chat_id": self.chat_id, "parse_mode": "HTML", "reply_markup": markup}

        if deal.offer.image_url:
            response = await self._call(
                "sendPhoto", {**common, "photo": deal.offer.image_url, "caption": caption}
            )
            if response.status_code == 200:
                return
            if response.status_code != 400:
                raise TelegramError(self._description(response))
            log.info("Telegram recusou a foto (%s); enviando só texto", self._description(response))

        response = await self._call("sendMessage", {**common, "text": caption})
        if response.status_code != 200:
            raise TelegramError(self._description(response))
