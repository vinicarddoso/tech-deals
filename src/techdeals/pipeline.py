import logging
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime

from techdeals.affiliate import affiliate_url
from techdeals.categories import is_tech
from techdeals.collectors.base import Collector
from techdeals.models import Offer
from techdeals.selection import evaluate
from techdeals.storage import Database, PriceStats

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Deal:
    offer: Offer
    url: str  # link final (já passou pelo afiliador)
    lowest_30d: bool


@dataclass(frozen=True)
class Destination:
    key: str  # ex.: "discord:123456"
    min_discount: int
    publish: Callable[[Deal], Awaitable[None]]


@dataclass
class CycleReport:
    started_at: datetime
    collected: int = 0
    tech: int = 0
    published: int = 0
    errors: list[str] = field(default_factory=list)


async def _collect_all(collectors: Sequence[Collector], report: CycleReport) -> list[Offer]:
    offers: list[Offer] = []
    for collector in collectors:
        try:
            found = await collector.collect()
        except Exception as exc:  # uma loja com problema não derruba as outras
            log.warning("Coleta falhou em %s: %s", collector.store, exc)
            report.errors.append(f"{collector.store}: {exc}")
            continue
        offers.extend(found)
        report.errors.extend(f"{collector.store}: {w}" for w in getattr(collector, "warnings", []))
    report.collected = len(offers)
    return offers


async def _publish_to(
    destination: Destination,
    observed: list[tuple[Offer, PriceStats]],
    db: Database,
    now: datetime,
    cap: int,
    report: CycleReport,
) -> None:
    published = await db.published_prices(destination.key)
    candidates = []
    for offer, stats in observed:
        decision = evaluate(
            offer,
            stats=stats,
            last_published_cents=published.get(offer.key),
            min_discount=destination.min_discount,
            now=now,
        )
        if decision.publish:
            candidates.append((offer, decision.lowest_30d))

    candidates.sort(key=lambda c: (-c[0].discount_pct, c[0].price_cents))
    for offer, lowest in candidates[:cap]:
        deal = Deal(offer=offer, url=affiliate_url(offer.url), lowest_30d=lowest)
        try:
            await destination.publish(deal)
        except Exception as exc:  # um canal com problema não bloqueia os outros
            log.warning("Falha ao publicar em %s: %s", destination.key, exc)
            report.errors.append(f"{destination.key}: {exc}")
            return  # desiste deste destino nesta rodada; as ofertas ficam para a próxima
        await db.mark_published(destination.key, offer.key, offer.price_cents, now)
        report.published += 1


async def run_cycle(
    collectors: Sequence[Collector],
    db: Database,
    destinations: Sequence[Destination],
    *,
    now: datetime,
    max_posts_per_destination: int,
) -> CycleReport:
    report = CycleReport(started_at=now)
    offers = [o for o in await _collect_all(collectors, report) if is_tech(o.category)]
    report.tech = len(offers)

    observed: list[tuple[Offer, PriceStats]] = []
    for offer in offers:
        observed.append((offer, await db.price_stats(offer.key, now)))
    await db.record_prices([(o.key, o.price_cents) for o in offers], now)

    for destination in destinations:
        await _publish_to(destination, observed, db, now, max_posts_per_destination, report)
    return report
