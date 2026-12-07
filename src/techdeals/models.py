from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Offer:
    store: str
    product_id: str
    title: str
    url: str
    image_url: str | None
    category: str
    price_cents: int  # preço à vista (PIX)
    regular_price_cents: int  # preço normal (cartão/parcelado)
    discount_pct: int  # % da oferta informado pela loja
    installments: str | None
    stock: int | None
    ends_at: datetime | None

    @property
    def key(self) -> tuple[str, str]:
        return (self.store, self.product_id)
