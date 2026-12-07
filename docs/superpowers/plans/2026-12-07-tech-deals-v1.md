# tech-deals v1 (Kabum → Discord) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Discord bot that collects Kabum offers every 15 minutes, keeps only real tech deals, and posts them to the channel each server configured.

**Architecture:** Collectors → `Offer` → SQLite (price history + what was published) → selection rules → affiliate step (passthrough) → destinations. Discord is just one destination type; the pipeline knows nothing about Discord, so Telegram/WhatsApp later are new destinations only.

**Tech Stack:** Python ≥ 3.12, discord.py ≥ 2.5, httpx, aiosqlite, python-dotenv; pytest, pytest-asyncio, respx.

**Spec:** `docs/superpowers/specs/2026-12-06-bot-promocoes-tech-design.md` (read the "Resultado do teste das lojas" section — it pins the Kabum data source and price semantics).

## Global Constraints

- Python `>=3.12`; Docker image `python:3.13-slim`. Package name `techdeals`, `src/` layout.
- Store: **Kabum only**. Source page: `https://www.kabum.com.br/ofertas/ofertaskabum?pagina=N`, data in `<script id="__NEXT_DATA__">` → `props.pageProps.dataOfferServer` (`data`: items, `pagination.total`: page count).
- Product link: `https://www.kabum.com.br/produto/{code}/{friendlyName}`.
- Price semantics: `priceWithDiscount` = PIX price (shown as main price); `price` = regular card price; `offerDiscount` = store-reported % (used for the minimum-discount filter). Never compute the discount from the PIX price — that inflates it.
- Defaults: collection every **15** min; minimum discount **20**%; history window **30** days; "mature history" = **7** days; max **10** posts per destination per cycle.
- Polite collection: ≥ **1.5 s** between Kabum requests, browser-like `User-Agent`, `Accept-Language: pt-BR`, 20 s timeout.
- Money is stored and passed as **integer cents**; timestamps as timezone-aware UTC (`datetime.now(UTC)`), stored as epoch seconds.
- All user-visible text (Discord messages, command replies, README) in **Portuguese (pt-BR)**. Code identifiers in English.
- `.env` (token) is never committed; ship `.env.example`.
- Commands below are for Windows PowerShell inside the project's `.venv`.

## Review Focus

1. **First run floods the channel** — on day one hundreds of offers qualify; expect at most 10 posts per destination per cycle, highest discount first, the rest drained in later cycles. (Test: Task 5 `test_caps_posts_per_destination`.)
2. **Kabum blocks or changes its page** (non-200, no `__NEXT_DATA__`) — expect the cycle to record an error, post nothing, and the bot keep running; `/status` shows the error. (Tests: Task 2 `test_collect_raises_on_http_error`, `test_parse_raises_without_next_data`; Task 5 `test_collector_failure_is_reported`.)
3. **Same product seen again** — same or higher price must not repost; a lower price reposts. (Tests: Task 4 `test_skips_already_published_same_price`, `test_reposts_on_lower_price`.)
4. **One channel broken** (deleted, missing permission) — other destinations still get posts and the failed offer is not marked published, so it is retried. (Test: Task 5 `test_publish_failure_does_not_block_others`.)
5. **Malformed item inside a good page** (missing price, zero price) — skip that item, keep the rest. (Test: Task 2 `test_parse_skips_malformed_items`.)

---

## File Structure

```
pyproject.toml              deps, pytest config (asyncio_mode=auto, "live" marker skipped by default)
.env.example                every setting with its default
Dockerfile, .dockerignore
README.md                   setup in pt-BR
src/techdeals/
  __init__.py
  __main__.py               entry point: load .env, wire everything, run bot
  config.py                 Settings, load_settings, ConfigError
  models.py                 Offer
  money.py                  format_brl
  categories.py             is_tech
  affiliate.py              affiliate_url (passthrough)
  storage.py                Database, PriceStats, GuildConfig
  selection.py              evaluate, Decision
  pipeline.py               run_cycle, Deal, Destination, CycleReport
  collectors/__init__.py
  collectors/base.py        Collector protocol, CollectorError, ParseError
  collectors/kabum.py       parse_offers_page, KabumCollector
  publishers/__init__.py
  publishers/discord_embed.py  build_message
  bot.py                    TechDealsBot, build_destinations, slash commands
tests/
  kabum_factory.py          kabum_item(), kabum_page() builders
  test_config.py test_money.py test_kabum.py test_categories.py
  test_storage.py test_selection.py test_pipeline.py test_discord_embed.py test_bot.py
  test_kabum_live.py        @pytest.mark.live
```

---

### Task 1: Project skeleton, settings, Offer model, money formatting

**Files:**
- Create: `pyproject.toml`, `.env.example`, `src/techdeals/__init__.py`, `src/techdeals/config.py`, `src/techdeals/models.py`, `src/techdeals/money.py`
- Test: `tests/test_config.py`, `tests/test_money.py`

**Interfaces:**
- Produces:
  - `Settings` (frozen dataclass): `discord_token: str`, `database_path: Path = Path("data/techdeals.db")`, `interval_minutes: int = 15`, `default_min_discount: int = 20`, `max_posts_per_cycle: int = 10`, `log_level: str = "INFO"`.
  - `load_settings(env: Mapping[str, str]) -> Settings`; env vars `DISCORD_TOKEN`, `DATABASE_PATH`, `COLLECT_INTERVAL_MINUTES`, `DEFAULT_MIN_DISCOUNT`, `MAX_POSTS_PER_CYCLE`, `LOG_LEVEL`. Raises `ConfigError(Exception)` with a pt-BR message naming the variable.
  - `Offer` (frozen dataclass): `store: str`, `product_id: str`, `title: str`, `url: str`, `image_url: str | None`, `category: str`, `price_cents: int` (PIX), `regular_price_cents: int`, `discount_pct: int`, `installments: str | None`, `stock: int | None`, `ends_at: datetime | None`; property `key -> tuple[str, str]` = `(store, product_id)`.
  - `format_brl(cents: int) -> str`.

- [ ] **Step 1: Create `pyproject.toml`** — hatchling build, `src/techdeals` package, `requires-python = ">=3.12"`, deps `discord.py>=2.5`, `httpx>=0.27`, `aiosqlite>=0.20`, `python-dotenv>=1.0`; extra `dev` = `pytest>=8`, `pytest-asyncio>=0.24`, `respx>=0.21`. `[tool.pytest.ini_options]`: `asyncio_mode = "auto"`, `testpaths = ["tests"]`, `markers = ["live: hits the real Kabum site"]`, `addopts = "-m 'not live'"`.

- [ ] **Step 2: Create venv and install**

Run: `python -m venv .venv; .\.venv\Scripts\Activate.ps1; pip install -e ".[dev]"`
Expected: ends with `Successfully installed ... techdeals ...`

- [ ] **Step 3: Write failing tests**

```python
# tests/test_money.py
from techdeals.money import format_brl
def test_format_brl():
    assert format_brl(12999) == "R$ 129,99"
    assert format_brl(1149999) == "R$ 11.499,99"
    assert format_brl(5) == "R$ 0,05"
    assert format_brl(100000000) == "R$ 1.000.000,00"

# tests/test_config.py
import pytest
from pathlib import Path
from techdeals.config import load_settings, ConfigError
def test_defaults():
    s = load_settings({"DISCORD_TOKEN": "abc"})
    assert (s.interval_minutes, s.default_min_discount, s.max_posts_per_cycle) == (15, 20, 10)
    assert s.database_path == Path("data/techdeals.db")
def test_missing_token():
    with pytest.raises(ConfigError, match="DISCORD_TOKEN"):
        load_settings({})
def test_blank_token():
    with pytest.raises(ConfigError, match="DISCORD_TOKEN"):
        load_settings({"DISCORD_TOKEN": "  "})
def test_invalid_number_names_variable():
    with pytest.raises(ConfigError, match="COLLECT_INTERVAL_MINUTES"):
        load_settings({"DISCORD_TOKEN": "x", "COLLECT_INTERVAL_MINUTES": "abc"})
@pytest.mark.parametrize("var,value", [("COLLECT_INTERVAL_MINUTES", "4"), ("DEFAULT_MIN_DISCOUNT", "0"),
    ("DEFAULT_MIN_DISCOUNT", "91"), ("MAX_POSTS_PER_CYCLE", "0"), ("MAX_POSTS_PER_CYCLE", "51")])
def test_out_of_range(var, value):
    with pytest.raises(ConfigError, match=var):
        load_settings({"DISCORD_TOKEN": "x", var: value})
```

- [ ] **Step 4: Run** `python -m pytest tests/test_money.py tests/test_config.py -v` — Expected: FAIL (`ModuleNotFoundError`).

- [ ] **Step 5: Implement** `config.py`, `models.py`, `money.py` per the Interfaces block. Ranges: interval ≥ 5, min discount 1–90, max posts 1–50.

- [ ] **Step 6: Create `.env.example`** with every variable from `load_settings` and its default; `DISCORD_TOKEN=` empty with a pt-BR comment "cole aqui o token do bot (nunca faça commit deste valor)".

- [ ] **Step 7: Run** `python -m pytest -v` — Expected: all PASS.

- [ ] **Step 8: Commit** — `git add pyproject.toml .env.example src tests; git commit -m "feat: estrutura do projeto, configuracao e modelo de oferta"`

---

### Task 2: Kabum collector

**Files:**
- Create: `src/techdeals/collectors/__init__.py`, `src/techdeals/collectors/base.py`, `src/techdeals/collectors/kabum.py`, `tests/kabum_factory.py`
- Test: `tests/test_kabum.py`

**Interfaces:**
- Consumes: `Offer` (Task 1).
- Produces:
  - `class Collector(Protocol)`: `store: str`; `async def collect(self) -> list[Offer]`.
  - `class CollectorError(Exception)`; `class ParseError(CollectorError)`.
  - `parse_offers_page(html: str) -> tuple[list[Offer], int]` — offers and `pagination.total`.
  - `KabumCollector(client: httpx.AsyncClient, *, delay_seconds: float = 1.5, max_pages: int = 60, sleep: Callable[[float], Awaitable[None]] = asyncio.sleep)`; `store = "kabum"`; `async collect() -> list[Offer]`.
  - Test helpers: `kabum_item(**overrides) -> dict`, `kabum_page(items: list[dict], *, page: int = 1, total: int = 1) -> str`.

Field mapping (item → `Offer`): `code`→`product_id` (as str); `name`→`title`; url from `code` + `friendlyName`; `image`→`image_url` (`None` if empty); `category`; `priceWithDiscount`→`price_cents`; `price` (fallback `oldPrice`, then PIX price) → `regular_price_cents`; `offerDiscount`→`discount_pct`; `maxInstallment`→`installments` (`None` if empty); `quantity`→`stock`; `offerDates.endDate` (epoch s) → `ends_at` UTC. Use `round(value * 100)` for cents.

- [ ] **Step 1: Write `tests/kabum_factory.py`.** `kabum_item()` defaults copy the real sample: `code=208371`, `name="Carregador USB-C de 20W Apple Branco Original - MUVU3BZ/A"`, `friendlyName="carregador-usb-c-de-20w-apple-branco-original-muvu3bz-a"`, `category="Celular & Smartphone/Acessórios para Smartphones"`, `image="https://images1.kabum.com.br/produtos/fotos/208371/x_m.jpg"`, `oldPrice=166.56`, `price=166.56`, `priceWithDiscount=129.99`, `offerDiscount=13`, `maxInstallment="5x de R$ 28,88"`, `quantity=120`, `offerDates={"startDate": 1796317920, "endDate": 1798722000}`. `kabum_page()` wraps items in `<html><body><script id="__NEXT_DATA__" type="application/json">{json}</script></body></html>` with the `props.pageProps.dataOfferServer` path and `pagination={"prev":…, "current": page, "next":…, "total": total}`.

- [ ] **Step 2: Write failing tests**

```python
# tests/test_kabum.py — names and assertions
def test_parse_maps_fields():
    offers, total = parse_offers_page(kabum_page([kabum_item()], total=39))
    o = offers[0]
    assert total == 39
    assert o.store == "kabum" and o.product_id == "208371"
    assert o.url == "https://www.kabum.com.br/produto/208371/carregador-usb-c-de-20w-apple-branco-original-muvu3bz-a"
    assert (o.price_cents, o.regular_price_cents, o.discount_pct) == (12999, 16656, 13)
    assert o.installments == "5x de R$ 28,88" and o.stock == 120
    assert o.ends_at == datetime.fromtimestamp(1798722000, UTC)

def test_parse_raises_without_next_data():
    with pytest.raises(ParseError):
        parse_offers_page("<html><body>captcha</body></html>")

def test_parse_skips_malformed_items():
    items = [kabum_item(code=1), kabum_item(code=2, priceWithDiscount=None),
             kabum_item(code=3, priceWithDiscount=0), kabum_item(code=4)]
    offers, _ = parse_offers_page(kabum_page(items))
    assert [o.product_id for o in offers] == ["1", "4"]

def test_parse_handles_missing_optional_fields():
    o = parse_offers_page(kabum_page([kabum_item(image="", maxInstallment="", offerDates=None)]))[0][0]
    assert o.image_url is None and o.installments is None and o.ends_at is None

@respx.mock
async def test_collect_walks_pages_and_dedupes():
    # page 1: items 1,2 total=2 ; page 2: items 2,3  → product ids 1,2,3; sleep called once with 1.5
    ...
    assert [o.product_id for o in offers] == ["1", "2", "3"]
    assert sleeps == [1.5]

@respx.mock
async def test_collect_respects_max_pages():   # total=39, max_pages=2 → only 2 requests

@respx.mock
async def test_collect_raises_on_http_error():  # page 1 → 403 → CollectorError whose message contains "403"

@respx.mock
async def test_collect_keeps_partial_result_when_later_page_fails():  # page 1 ok, page 2 → 500 → returns page-1 offers
```

Mock URLs with `respx.get("https://www.kabum.com.br/ofertas/ofertaskabum", params={"pagina": "N"})`. Inject `sleep` as a fake that appends to a list.

- [ ] **Step 3: Run** `python -m pytest tests/test_kabum.py -v` — Expected: FAIL (import error).

- [ ] **Step 4: Implement** `base.py` and `kabum.py`. Extract the JSON with a regex on `<script id="__NEXT_DATA__"[^>]*>(.*?)</script>` (DOTALL); `json.JSONDecodeError`/`KeyError` → `ParseError`. A malformed item logs a warning and is skipped. `collect()` sends `pagina=N`, raises `CollectorError(f"Kabum respondeu {status}")` on page 1 non-200 or `httpx.HTTPError`, logs and stops on later-page failure, sleeps `delay_seconds` between requests (not before the first), dedupes by `product_id` keeping the first.

- [ ] **Step 5: Run** `python -m pytest tests/test_kabum.py -v` — Expected: all PASS.

- [ ] **Step 6: Commit** — `git commit -m "feat: coletor de ofertas da Kabum"` (add the new files).

---

### Task 3: Tech filter and affiliate passthrough

**Files:**
- Create: `src/techdeals/categories.py`, `src/techdeals/affiliate.py`
- Test: `tests/test_categories.py`

**Interfaces:**
- Produces: `TECH_DEPARTMENTS: frozenset[str]`; `is_tech(category: str) -> bool`; `affiliate_url(url: str) -> str`.

Allowlisted departments (first segment of `category`, before `/`): `Hardware`, `Periféricos`, `Computadores`, `Celular & Smartphone`, `Espaço Gamer`, `Games`, `Áudio`, `TV`, `Tablets, iPads e E-readers`, `Conectividade`, `Câmeras e Drones`, `Projetores`, `Casa Inteligente`. Compare after normalizing both sides: NFKD, drop combining marks, casefold, strip.

- [ ] **Step 1: Write failing tests**

```python
@pytest.mark.parametrize("cat", ["Hardware/Placas-mãe", "Periféricos/Mouse", "Computadores/Notebooks",
    "Celular & Smartphone/Smartphones", "Áudio/Fones", "Games/Playstation", "PERIFERICOS/Teclado"])
def test_tech(cat): assert is_tech(cat)

@pytest.mark.parametrize("cat", ["Eletroportáteis/Air Fryer", "Ar e Ventilação/Ventiladores",
    "Roupas e Acessórios/Camisetas", "Gift Card/Steam", "", "Hardwarezinho/X"])
def test_not_tech(cat): assert not is_tech(cat)

def test_affiliate_is_passthrough_in_v1():
    assert affiliate_url("https://www.kabum.com.br/produto/1/x") == "https://www.kabum.com.br/produto/1/x"
```

- [ ] **Step 2: Run** `python -m pytest tests/test_categories.py -v` — Expected: FAIL.
- [ ] **Step 3: Implement** both modules.
- [ ] **Step 4: Run** — Expected: PASS.
- [ ] **Step 5: Commit** — `git commit -m "feat: filtro de categorias de tecnologia e passo de afiliado"`

---

### Task 4: Storage and selection rules

**Files:**
- Create: `src/techdeals/storage.py`, `src/techdeals/selection.py`
- Test: `tests/test_storage.py`, `tests/test_selection.py`

**Interfaces:**
- Consumes: `Offer` (Task 1).
- Produces:
  - `PriceStats` (frozen): `first_seen: datetime | None`, `min_price_cents: int | None`.
  - `GuildConfig` (frozen): `guild_id: int`, `channel_id: int | None`, `min_discount: int | None`.
  - `Database`: `@classmethod async open(path: str | Path) -> Database` (`":memory:"` allowed; creates parent dir and schema), `async close()`, `async price_stats(key: tuple[str,str], now: datetime, days: int = 30) -> PriceStats`, `async record_price(key, price_cents: int, now: datetime) -> None`, `async last_published_price(destination: str, key) -> int | None`, `async mark_published(destination: str, key, price_cents: int, now: datetime) -> None`, `async get_guild_config(guild_id: int) -> GuildConfig | None`, `async set_channel(guild_id: int, channel_id: int) -> None`, `async set_min_discount(guild_id: int, pct: int) -> None`, `async list_guild_configs() -> list[GuildConfig]` (only rows with a channel).
  - `Decision` (frozen): `publish: bool`, `lowest_30d: bool`, `reason: str`.
  - `evaluate(offer: Offer, *, stats: PriceStats, last_published_cents: int | None, min_discount: int, now: datetime) -> Decision`. Constants `MIN_HISTORY_DAYS = 7`, `SUSPICIOUS_MARGIN = 0.05`.

Tables: `price_history(store, product_id, price_cents, seen_at)`; `published(destination, store, product_id, price_cents, published_at, PRIMARY KEY(destination, store, product_id))`; `guild_config(guild_id PRIMARY KEY, channel_id, min_discount)`.

`record_price` inserts only when the price differs from the latest row for that key. `price_stats`: `first_seen` = earliest `seen_at`; `min_price_cents` = min over rows with `seen_at >= now - days` **plus** the latest row before that window (the price in effect when the window opened); both `None` with no history.

`evaluate` rules, in order (first match decides; `reason` in pt-BR):
1. `discount_pct < min_discount` → no.
2. `stock == 0` → no.
3. `ends_at` not None and `<= now` → no.
4. `last_published_cents` not None and `price_cents >= last_published_cents` → no.
5. History mature (`first_seen <= now - 7 days` and `min_price_cents` not None): `price_cents > min_price_cents * 1.05` → no ("acima do menor preço recente"); otherwise publish with `lowest_30d = price_cents <= min_price_cents`.
6. Otherwise publish, `lowest_30d=False`.

`stats` must be read **before** recording the current observation (the pipeline does this; Task 5).

- [ ] **Step 1: Write failing storage tests** (`db = await Database.open(":memory:")` fixture)

```python
async def test_record_price_only_on_change(db):   # record 100 @t0, 100 @t1, 90 @t2 → stats min 90, first_seen t0
async def test_repeated_price_does_not_move_first_seen(db):  # 100 @t0, 100 @t1 → first_seen t0
async def test_price_stats_window_includes_price_at_window_start(db):
    # 80 @ now-40d, 120 @ now-10d → min_price_cents == 80 (80 was still in effect when the 30-day window opened)
async def test_price_stats_ignores_prices_replaced_before_window(db):
    # 50 @ now-60d, 80 @ now-40d, 120 @ now-10d → min_price_cents == 80
async def test_price_stats_empty(db):              # → PriceStats(None, None)
async def test_published_roundtrip_per_destination(db):
    # mark "discord:1" 100 → last_published_price("discord:1") == 100, ("discord:2") is None; mark again 90 → 90
async def test_guild_config(db):
    # set_min_discount(1, 30) only → get_guild_config(1) == GuildConfig(1, None, 30); list_guild_configs() == []
    # set_channel(1, 555) → list_guild_configs() == [GuildConfig(1, 555, 30)]
async def test_open_creates_parent_dir(tmp_path):  # open(tmp_path/"a"/"b.db") works and file exists
```

- [ ] **Step 2: Write failing selection tests** (offer builder with `discount_pct=25`, `price_cents=10000`, `stock=5`, `ends_at=now+1d`)

```python
def test_rejects_low_discount():          # discount 19, min 20 → publish False
def test_accepts_discount_equal_to_min(): # 20, min 20 → True
def test_rejects_out_of_stock():          # stock 0 → False ; stock None → True
def test_rejects_expired():               # ends_at == now → False
def test_skips_already_published_same_price():  # last_published 10000 → False ; 9000 (price went up) → False
def test_reposts_on_lower_price():        # last_published 11000 → True
def test_new_product_without_history():   # stats (None, None) → True, lowest_30d False
def test_young_history_does_not_judge():  # first_seen now-3d, min 5000 → True, lowest_30d False
def test_mature_history_marks_lowest():   # first_seen now-10d, min 10000 → True, lowest_30d True
def test_mature_history_rejects_inflated():  # first_seen now-10d, min 9000, price 10000 (>9450) → False
def test_mature_history_allows_within_margin():  # min 9600, price 10000 (<=10080) → True, lowest_30d False
```

- [ ] **Step 3: Run** `python -m pytest tests/test_storage.py tests/test_selection.py -v` — Expected: FAIL.
- [ ] **Step 4: Implement** `storage.py` (aiosqlite; timestamps as epoch ints) and `selection.py`.
- [ ] **Step 5: Run** — Expected: all PASS.
- [ ] **Step 6: Commit** — `git commit -m "feat: banco de dados, historico de precos e regras de selecao"`

---

### Task 5: Pipeline

**Files:**
- Create: `src/techdeals/pipeline.py`
- Test: `tests/test_pipeline.py`

**Interfaces:**
- Consumes: `Collector` (Task 2), `is_tech`, `affiliate_url` (Task 3), `Database`, `evaluate` (Task 4).
- Produces:
  - `Deal` (frozen): `offer: Offer`, `url: str`, `lowest_30d: bool`.
  - `Destination` (frozen): `key: str`, `min_discount: int`, `publish: Callable[[Deal], Awaitable[None]]`.
  - `CycleReport` (mutable dataclass): `started_at: datetime`, `collected: int = 0`, `tech: int = 0`, `published: int = 0`, `errors: list[str]`.
  - `async run_cycle(collectors: Sequence[Collector], db: Database, destinations: Sequence[Destination], *, now: datetime, max_posts_per_destination: int) -> CycleReport`.

Algorithm: run each collector, catching any exception into `errors` as `"{store}: {message}"`; `collected` = total offers; keep `is_tech` ones (`tech` count); for each, read `price_stats` then `record_price`. Then per destination: `evaluate` each, keep publishable, sort by `discount_pct` desc then `price_cents` asc, take the first `max_posts_per_destination`, publish `Deal(offer, affiliate_url(offer.url), decision.lowest_30d)`; on success `mark_published` and `published += 1`; on exception append `"{destination.key}: {message}"` and continue.

- [ ] **Step 1: Write failing tests** (fake collectors returning fixed offers or raising; destinations whose `publish` appends to a list or raises; real `Database.open(":memory:")`)

```python
async def test_publishes_tech_offers_only():        # one Hardware 25%, one Eletroportáteis 50% → 1 post
async def test_caps_posts_per_destination():        # 15 qualifying, cap 10 → 10 posts, the 10 highest discounts
async def test_drains_remaining_next_cycle():       # same 15 offers, second cycle → the other 5
async def test_no_repost_on_second_cycle():         # 1 offer, two cycles → 1 post total
async def test_collector_failure_is_reported():     # collector raises CollectorError("Kabum respondeu 403")
                                                    # → errors == ["kabum: Kabum respondeu 403"], published 0, no raise
async def test_one_collector_failing_does_not_stop_others():
async def test_publish_failure_does_not_block_others():
    # dest A raises, dest B ok → B gets post; A's offer not marked published; next cycle with A fixed → A gets it
async def test_destination_min_discount_respected():  # offer 25%: dest min 20 gets it, dest min 30 doesn't
async def test_deal_url_goes_through_affiliate(monkeypatch):  # patch techdeals.pipeline.affiliate_url → posted Deal.url is the patched value
```

- [ ] **Step 2: Run** `python -m pytest tests/test_pipeline.py -v` — Expected: FAIL.
- [ ] **Step 3: Implement** `pipeline.py`.
- [ ] **Step 4: Run** `python -m pytest -v` — Expected: all PASS.
- [ ] **Step 5: Commit** — `git commit -m "feat: pipeline de coleta, selecao e publicacao"`

---

### Task 6: Discord message

**Files:**
- Create: `src/techdeals/publishers/__init__.py`, `src/techdeals/publishers/discord_embed.py`
- Test: `tests/test_discord_embed.py`

**Interfaces:**
- Consumes: `Deal` (Task 5), `format_brl` (Task 1).
- Produces: `build_message(deal: Deal) -> tuple[discord.Embed, discord.ui.View]`; `STORE_NAMES = {"kabum": "KaBuM!"}`; `STORE_COLORS = {"kabum": 0xF17A28}`.

Message content (exact copy):
- Title: `offer.title`, cut to 256 chars ending in `…` when longer; `url = deal.url`; color from `STORE_COLORS`.
- Description lines, in order, skipping missing parts:
  - `**{format_brl(price_cents)}** no PIX`
  - `ou {installments}`
  - `**{discount_pct}% OFF**` + ` · 🔥 Menor preço em 30 dias` when `lowest_30d`
  - `Termina <t:{epoch}:R>` when `ends_at`
- Image: `image_url` if present. Footer: `{store name} · tech-deals`.
- View (`timeout=None`) with one link button, label `Ver oferta`, url `deal.url`.

`discord.ui.View()` needs a running event loop — make these tests `async def`.

- [ ] **Step 1: Write failing tests**

```python
async def test_basic_message():
    embed, view = build_message(deal())   # Offer from kabum_item defaults: 12999 PIX, 13%, "5x de R$ 28,88"
    assert embed.title.startswith("Carregador USB-C")
    assert embed.url == deal().url
    assert embed.description.splitlines()[:3] == ["**R$ 129,99** no PIX", "ou 5x de R$ 28,88", "**13% OFF**"]
    assert "Termina <t:1798722000:R>" in embed.description
    assert embed.footer.text == "KaBuM! · tech-deals"
    [button] = view.children
    assert button.label == "Ver oferta" and button.url == deal().url
async def test_lowest_price_badge():       # lowest_30d=True → "**13% OFF** · 🔥 Menor preço em 30 dias"
async def test_optional_parts_omitted():   # installments None, ends_at None, image None → 2 lines, no image
async def test_long_title_truncated():     # 300-char title → len 256, ends with "…"
```

- [ ] **Step 2: Run** `python -m pytest tests/test_discord_embed.py -v` — Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** — Expected: PASS.
- [ ] **Step 5: Commit** — `git commit -m "feat: mensagem de promocao para o Discord"`

---

### Task 7: Bot, slash commands, scheduler, entry point

**Files:**
- Create: `src/techdeals/bot.py`, `src/techdeals/__main__.py`
- Test: `tests/test_bot.py`

**Interfaces:**
- Consumes: everything above.
- Produces:
  - `build_destinations(configs: Sequence[GuildConfig], default_min_discount: int, send: Callable[[int, Deal], Awaitable[None]]) -> list[Destination]` — key `discord:{channel_id}`, `min_discount` = config value or default, `publish` calls `send(channel_id, deal)`.
  - `class TechDealsBot(discord.Client)`: `__init__(settings: Settings, db: Database, collectors: Sequence[Collector])`; attributes `tree: app_commands.CommandTree`, `last_report: CycleReport | None`; `async run_once() -> CycleReport`.

Behavior:
- Intents: `discord.Intents.none()` with `guilds=True`.
- `setup_hook`: register commands, `await self.tree.sync()`, start a `discord.ext.tasks.loop` with `minutes=settings.interval_minutes` that calls `run_once()`; `before_loop` waits for `wait_until_ready()`. An exception inside one cycle is logged and the loop continues.
- `run_once`: destinations from `db.list_guild_configs()` via `build_destinations`; `send` resolves the channel with `get_channel` falling back to `fetch_channel`, then `channel.send(embed=..., view=...)` from `build_message`; calls `run_cycle(..., now=datetime.now(UTC), max_posts_per_destination=settings.max_posts_per_cycle)`; stores `last_report`; logs a one-line summary.
- Slash commands — all `guild_only`, `default_permissions(manage_guild=True)`, replies `ephemeral=True`, pt-BR:
  - `/canal canal:<TextChannel>` — if the bot lacks `send_messages` or `embed_links` there: `Não tenho permissão para enviar mensagens com embed em {canal.mention}.`; else save and reply `Pronto! As promoções serão postadas em {canal.mention}.`
  - `/desconto-minimo porcentagem:<int 1–90>` — save, reply `Desconto mínimo definido em {n}%.`
  - `/status` — lines: channel (`{mention}` or `não configurado — use /canal`), minimum discount (`{n}%`, marked `(padrão)` when unset), last cycle (`<t:{epoch}:R>` or `ainda não rodou`), `{collected}` coletadas / `{tech}` de tecnologia / `{published}` publicadas, and each error prefixed `⚠️ `.
- `__main__.py`: `load_dotenv()`; `load_settings(os.environ)` — on `ConfigError` print the message and exit 1; configure logging at `settings.log_level`; open `Database(settings.database_path)`; one `httpx.AsyncClient(timeout=20, headers={"User-Agent": <desktop Chrome UA>, "Accept-Language": "pt-BR,pt;q=0.9"}, follow_redirects=True)`; `KabumCollector(client)`; `async with bot: await bot.start(settings.discord_token)`; close client and db on exit. Run as `python -m techdeals`.

- [ ] **Step 1: Write failing tests**

```python
async def test_build_destinations_uses_default_min_discount():
    ds = build_destinations([GuildConfig(1, 10, None), GuildConfig(2, 20, 35)], 20, send)
    assert [(d.key, d.min_discount) for d in ds] == [("discord:10", 20), ("discord:20", 35)]
async def test_destination_publish_calls_send_with_channel():
    # await ds[0].publish(deal) → send called with (10, deal)
```

- [ ] **Step 2: Run** `python -m pytest tests/test_bot.py -v` — Expected: FAIL.
- [ ] **Step 3: Implement** `bot.py` and `__main__.py`.
- [ ] **Step 4: Run** `python -m pytest -v` — Expected: all PASS.
- [ ] **Step 5: Check the missing-token path** — Run: `$env:DISCORD_TOKEN=""; python -m techdeals` with no `.env`. Expected: pt-BR message naming `DISCORD_TOKEN`, exit code 1, no traceback.
- [ ] **Step 6: Commit** — `git commit -m "feat: bot do Discord com comandos e coleta agendada"`

---

### Task 8: Docker, README, live check, end-to-end on Discord

**Files:**
- Create: `Dockerfile`, `.dockerignore`, `README.md`, `tests/test_kabum_live.py`

- [ ] **Step 1: Live test** — `@pytest.mark.live async def test_kabum_live()`: real `KabumCollector(client, max_pages=2)`; assert ≥ 10 offers, every `url` starts with `https://www.kabum.com.br/produto/`, every `price_cents > 0`, and ≥ 1 offer passes `is_tech`.

Run: `python -m pytest -m live -v` — Expected: PASS. (If it fails, Kabum changed or blocked the page: stop and report, do not patch around it silently.)

- [ ] **Step 2: Dockerfile** — `python:3.13-slim`, copy `pyproject.toml` + `src`, `pip install --no-cache-dir .`, `ENV DATABASE_PATH=/app/data/techdeals.db`, `VOLUME /app/data`, non-root user, `CMD ["python", "-m", "techdeals"]`. `.dockerignore` excludes `.venv`, `.git`, `data`, `.env`, `tests`, caches.

Run: `docker build -t tech-deals .` — Expected: builds successfully.

- [ ] **Step 3: README.md (pt-BR)** — what the bot does; creating the bot in the Discord Developer Portal; invite URL scopes `bot applications.commands` with permissions View Channels, Send Messages, Embed Links; `.env` from `.env.example`; run locally (`python -m venv .venv`, `pip install -e .`, `python -m techdeals`); run with Docker (`docker run --env-file .env -v ${PWD}/data:/app/data tech-deals`); the three commands; how "menor preço em 30 dias" works and that it needs ~7 days of history.

- [ ] **Step 4: Commit and push** — `git commit -m "chore: Docker, README e teste ao vivo da Kabum"; git push`

- [ ] **Step 5: End-to-end on Discord (needs the owner's bot token in `.env`)** — run `python -m techdeals`; in a test server: `/canal #promocoes`, `/status` shows "ainda não rodou" then, after the first cycle, counts; at most 10 posts appear with image, PIX price, `% OFF`, end time and a working "Ver oferta" button; restart the bot and confirm no duplicates are posted. Report what was seen.
