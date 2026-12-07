from dataclasses import replace
from datetime import UTC, datetime, timedelta

from techdeals.models import Offer
from techdeals.selection import evaluate
from techdeals.storage import PriceStats

NOW = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
NO_HISTORY = PriceStats(first_seen=None, min_price_cents=None)

BASE = Offer(
    store="kabum",
    product_id="1",
    title="Placa de vídeo",
    url="https://www.kabum.com.br/produto/1/x",
    image_url=None,
    category="Hardware/Placas de vídeo",
    price_cents=10000,
    regular_price_cents=13000,
    discount_pct=25,
    installments=None,
    stock=5,
    ends_at=NOW + timedelta(days=1),
)


def run(offer=BASE, *, stats=NO_HISTORY, last=None, min_discount=20):
    return evaluate(offer, stats=stats, last_published_cents=last, min_discount=min_discount, now=NOW)


def mature(min_cents):
    return PriceStats(first_seen=NOW - timedelta(days=10), min_price_cents=min_cents)


def test_rejects_low_discount():
    assert not run(replace(BASE, discount_pct=19)).publish


def test_accepts_discount_equal_to_min():
    assert run(replace(BASE, discount_pct=20)).publish


def test_rejects_out_of_stock():
    assert not run(replace(BASE, stock=0)).publish
    assert run(replace(BASE, stock=None)).publish


def test_rejects_expired():
    assert not run(replace(BASE, ends_at=NOW)).publish
    assert run(replace(BASE, ends_at=None)).publish


def test_skips_already_published_same_price():
    assert not run(last=10000).publish
    assert not run(last=9000).publish


def test_reposts_on_lower_price():
    assert run(last=11000).publish


def test_new_product_without_history():
    d = run()
    assert d.publish and not d.lowest_30d


def test_young_history_does_not_judge():
    d = run(stats=PriceStats(first_seen=NOW - timedelta(days=3), min_price_cents=5000))
    assert d.publish and not d.lowest_30d


def test_mature_history_marks_lowest():
    d = run(stats=mature(10000))
    assert d.publish and d.lowest_30d


def test_mature_history_rejects_inflated():
    assert not run(stats=mature(9000)).publish


def test_mature_history_allows_within_margin():
    d = run(stats=mature(9600))
    assert d.publish and not d.lowest_30d


def test_rejection_has_reason():
    assert run(replace(BASE, discount_pct=5)).reason
