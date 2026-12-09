from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from techdeals.collectors.base import CollectorError
from techdeals.models import Offer
from techdeals.pipeline import Deal, Destination, run_cycle
from techdeals.storage import Database

NOW = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)


def offer(pid: str, *, discount=25, price=10000, category="Hardware/SSD") -> Offer:
    return Offer(
        store="kabum",
        product_id=pid,
        title=f"Produto {pid}",
        url=f"https://www.kabum.com.br/produto/{pid}/x",
        image_url=None,
        category=category,
        price_cents=price,
        regular_price_cents=price * 2,
        discount_pct=discount,
        installments=None,
        stock=10,
        ends_at=NOW + timedelta(days=1),
    )


class FakeCollector:
    def __init__(self, offers=None, error=None, store="kabum"):
        self.store = store
        self._offers = offers or []
        self._error = error

    async def collect(self):
        if self._error:
            raise self._error
        return list(self._offers)


class Sink:
    def __init__(self, key="discord:1", min_discount=20, fail=False):
        self.posted: list[Deal] = []
        self.fail = fail
        self.key = key
        self.min_discount = min_discount

    async def publish(self, deal: Deal) -> None:
        if self.fail:
            raise RuntimeError("Missing Permissions")
        self.posted.append(deal)

    def destination(self) -> Destination:
        return Destination(key=self.key, min_discount=self.min_discount, publish=self.publish)


@pytest.fixture
async def db():
    database = await Database.open(":memory:")
    yield database
    await database.close()


async def cycle(db, collectors, sinks, *, now=NOW, cap=10):
    return await run_cycle(
        collectors,
        db,
        [s.destination() for s in sinks],
        now=now,
        max_posts_per_destination=cap,
    )


async def test_publishes_tech_offers_only(db):
    sink = Sink()
    offers = [offer("1"), offer("2", discount=50, category="Eletroportáteis/Air Fryer")]
    report = await cycle(db, [FakeCollector(offers)], [sink])
    assert [d.offer.product_id for d in sink.posted] == ["1"]
    assert (report.collected, report.tech, report.published, report.errors) == (2, 1, 1, [])


async def test_caps_posts_per_destination(db):
    sink = Sink()
    offers = [offer(str(i), discount=20 + i) for i in range(15)]
    report = await cycle(db, [FakeCollector(offers)], [sink])
    assert report.published == 10
    assert [d.offer.discount_pct for d in sink.posted] == list(range(34, 24, -1))


async def test_ties_broken_by_lower_price(db):
    sink = Sink()
    offers = [offer("a", price=5000), offer("b", price=3000)]
    await cycle(db, [FakeCollector(offers)], [sink])
    assert [d.offer.product_id for d in sink.posted] == ["b", "a"]


async def test_drains_remaining_next_cycle(db):
    sink = Sink()
    collector = FakeCollector([offer(str(i), discount=20 + i) for i in range(15)])
    await cycle(db, [collector], [sink])
    await cycle(db, [collector], [sink], now=NOW + timedelta(minutes=15))
    assert len(sink.posted) == 15
    assert {d.offer.product_id for d in sink.posted} == {str(i) for i in range(15)}


async def test_no_repost_on_second_cycle(db):
    sink = Sink()
    collector = FakeCollector([offer("1")])
    await cycle(db, [collector], [sink])
    await cycle(db, [collector], [sink], now=NOW + timedelta(minutes=15))
    assert len(sink.posted) == 1


async def test_reposts_when_price_drops(db):
    sink = Sink()
    await cycle(db, [FakeCollector([offer("1", price=10000)])], [sink])
    await cycle(db, [FakeCollector([offer("1", price=9000)])], [sink], now=NOW + timedelta(hours=1))
    assert [d.offer.price_cents for d in sink.posted] == [10000, 9000]


async def test_collector_failure_is_reported(db):
    sink = Sink()
    report = await cycle(db, [FakeCollector(error=CollectorError("Kabum respondeu 403"))], [sink])
    assert report.errors == ["kabum: Kabum respondeu 403"]
    assert report.published == 0 and sink.posted == []


async def test_one_collector_failing_does_not_stop_others(db):
    sink = Sink()
    collectors = [
        FakeCollector(error=CollectorError("fora do ar"), store="outra"),
        FakeCollector([offer("1")]),
    ]
    report = await cycle(db, collectors, [sink])
    assert len(sink.posted) == 1
    assert report.errors == ["outra: fora do ar"]


async def test_publish_failure_does_not_block_others(db):
    broken, ok = Sink(key="discord:1", fail=True), Sink(key="discord:2")
    collector = FakeCollector([offer("1")])
    report = await cycle(db, [collector], [broken, ok])
    assert len(ok.posted) == 1
    assert report.published == 1
    assert report.errors == ["discord:1: Missing Permissions"]
    assert await db.last_published_price("discord:1", ("kabum", "1")) is None

    broken.fail = False
    await cycle(db, [collector], [broken, ok], now=NOW + timedelta(minutes=15))
    assert len(broken.posted) == 1 and len(ok.posted) == 1


async def test_broken_destination_stops_after_first_failure(db):
    broken = Sink(key="discord:1", fail=True)
    attempts = 0
    original = broken.publish

    async def counting(deal):
        nonlocal attempts
        attempts += 1
        await original(deal)

    broken.publish = counting
    offers = [offer(str(i)) for i in range(5)]
    report = await cycle(db, [FakeCollector(offers)], [broken])
    assert attempts == 1
    assert report.errors == ["discord:1: Missing Permissions"]


async def test_destination_min_discount_respected(db):
    loose, strict = Sink(key="discord:1", min_discount=20), Sink(key="discord:2", min_discount=30)
    await cycle(db, [FakeCollector([offer("1", discount=25)])], [loose, strict])
    assert len(loose.posted) == 1 and strict.posted == []


async def test_records_price_history(db):
    await cycle(db, [FakeCollector([offer("1", price=10000)])], [])
    stats = await db.price_stats(("kabum", "1"), NOW + timedelta(minutes=1))
    assert stats.min_price_cents == 10000


async def test_price_drop_against_mature_history_is_lowest(db):
    sink = Sink()
    await db.record_price(("kabum", "1"), 10000, NOW - timedelta(days=10))
    await cycle(db, [FakeCollector([offer("1", price=9900)])], [sink])
    assert sink.posted[0].lowest_30d is True


async def test_deal_url_goes_through_affiliate(db, monkeypatch):
    monkeypatch.setattr("techdeals.pipeline.affiliate_url", lambda url: url + "?tag=meu")
    sink = Sink()
    await cycle(db, [FakeCollector([offer("1")])], [sink])
    assert sink.posted[0].url == "https://www.kabum.com.br/produto/1/x?tag=meu"
    assert sink.posted[0].offer.url == "https://www.kabum.com.br/produto/1/x"


async def test_inflated_offer_is_not_posted(db):
    sink = Sink()
    await db.record_price(("kabum", "1"), 8000, NOW - timedelta(days=10))
    await cycle(db, [FakeCollector([replace(offer("1"), price_cents=10000)])], [sink])
    assert sink.posted == []


async def test_collector_warnings_are_reported(db):
    collector = FakeCollector([offer("1")])
    collector.warnings = ["leu só 1 de 3 páginas"]
    report = await cycle(db, [collector], [Sink()])
    assert report.errors == ["kabum: leu só 1 de 3 páginas"]
    assert report.published == 1
