"""Hits the real Kabum site. Run with: python -m pytest -m live -v"""

import httpx
import pytest

from techdeals.__main__ import USER_AGENT
from techdeals.categories import is_tech
from techdeals.collectors.kabum import KabumCollector


@pytest.mark.live
async def test_kabum_live():
    headers = {"User-Agent": USER_AGENT, "Accept-Language": "pt-BR,pt;q=0.9"}
    async with httpx.AsyncClient(timeout=20, headers=headers, follow_redirects=True) as client:
        offers = await KabumCollector(client, max_pages=2).collect()
    assert len(offers) >= 10
    assert all(o.url.startswith("https://www.kabum.com.br/produto/") for o in offers)
    assert all(o.price_cents > 0 for o in offers)
    assert any(is_tech(o.category) for o in offers)
