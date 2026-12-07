from dataclasses import dataclass
from datetime import datetime, timedelta

from techdeals.models import Offer
from techdeals.storage import PriceStats

MIN_HISTORY_DAYS = 7
SUSPICIOUS_MARGIN = 0.05


@dataclass(frozen=True)
class Decision:
    publish: bool
    lowest_30d: bool
    reason: str


def _no(reason: str) -> Decision:
    return Decision(publish=False, lowest_30d=False, reason=reason)


def evaluate(
    offer: Offer,
    *,
    stats: PriceStats,
    last_published_cents: int | None,
    min_discount: int,
    now: datetime,
) -> Decision:
    """Decide se uma oferta deve ser publicada. `stats` não deve incluir a observação atual."""
    if offer.discount_pct < min_discount:
        return _no(f"desconto baixo ({offer.discount_pct}% < {min_discount}%)")
    if offer.stock == 0:
        return _no("sem estoque")
    if offer.ends_at is not None and offer.ends_at <= now:
        return _no("oferta encerrada")
    if last_published_cents is not None and offer.price_cents >= last_published_cents:
        return _no("já publicada por este preço ou menos")

    mature = (
        stats.first_seen is not None
        and stats.min_price_cents is not None
        and stats.first_seen <= now - timedelta(days=MIN_HISTORY_DAYS)
    )
    if mature:
        if offer.price_cents > stats.min_price_cents * (1 + SUSPICIOUS_MARGIN):
            return _no("acima do menor preço recente")
        return Decision(
            publish=True,
            lowest_30d=offer.price_cents <= stats.min_price_cents,
            reason="ok",
        )
    return Decision(publish=True, lowest_30d=False, reason="ok")
