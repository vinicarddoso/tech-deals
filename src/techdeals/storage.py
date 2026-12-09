from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import aiosqlite

Key = tuple[str, str]  # (loja, id do produto)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS price_history (
    store TEXT NOT NULL,
    product_id TEXT NOT NULL,
    price_cents INTEGER NOT NULL,
    seen_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_price_history_key
    ON price_history (store, product_id, seen_at);

CREATE TABLE IF NOT EXISTS published (
    destination TEXT NOT NULL,
    store TEXT NOT NULL,
    product_id TEXT NOT NULL,
    price_cents INTEGER NOT NULL,
    published_at INTEGER NOT NULL,
    PRIMARY KEY (destination, store, product_id)
);

CREATE TABLE IF NOT EXISTS guild_config (
    guild_id INTEGER PRIMARY KEY,
    channel_id INTEGER,
    min_discount INTEGER
);
"""


@dataclass(frozen=True)
class PriceStats:
    first_seen: datetime | None
    min_price_cents: int | None


@dataclass(frozen=True)
class GuildConfig:
    guild_id: int
    channel_id: int | None
    min_discount: int | None


def _ts(moment: datetime) -> int:
    return int(moment.timestamp())


class Database:
    def __init__(self, conn: aiosqlite.Connection) -> None:
        self._conn = conn

    @classmethod
    async def open(cls, path: str | Path) -> "Database":
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        conn = await aiosqlite.connect(str(path))
        await conn.executescript(_SCHEMA)
        await conn.commit()
        return cls(conn)

    async def close(self) -> None:
        await self._conn.close()

    async def _one(self, sql: str, params: tuple) -> tuple | None:
        async with self._conn.execute(sql, params) as cursor:
            return await cursor.fetchone()

    # --- histórico de preços -------------------------------------------------

    async def price_stats(self, key: Key, now: datetime, days: int = 30) -> PriceStats:
        store, product_id = key
        cutoff = _ts(now - timedelta(days=days))
        (first,) = await self._one(
            "SELECT MIN(seen_at) FROM price_history WHERE store=? AND product_id=?", key
        )
        if first is None:
            return PriceStats(first_seen=None, min_price_cents=None)
        (in_window,) = await self._one(
            "SELECT MIN(price_cents) FROM price_history"
            " WHERE store=? AND product_id=? AND seen_at>=?",
            (store, product_id, cutoff),
        )
        at_start = await self._one(
            "SELECT price_cents FROM price_history WHERE store=? AND product_id=? AND seen_at<?"
            " ORDER BY seen_at DESC LIMIT 1",
            (store, product_id, cutoff),
        )
        candidates = [p for p in (in_window, at_start[0] if at_start else None) if p is not None]
        return PriceStats(
            first_seen=datetime.fromtimestamp(first, UTC),
            min_price_cents=min(candidates) if candidates else None,
        )

    async def _insert_price_if_changed(self, key: Key, price_cents: int, now: datetime) -> None:
        latest = await self._one(
            "SELECT price_cents FROM price_history WHERE store=? AND product_id=?"
            " ORDER BY seen_at DESC, rowid DESC LIMIT 1",
            key,
        )
        if latest is not None and latest[0] == price_cents:
            return
        await self._conn.execute(
            "INSERT INTO price_history (store, product_id, price_cents, seen_at) VALUES (?,?,?,?)",
            (*key, price_cents, _ts(now)),
        )

    async def record_price(self, key: Key, price_cents: int, now: datetime) -> None:
        await self.record_prices([(key, price_cents)], now)

    async def record_prices(self, entries: list[tuple[Key, int]], now: datetime) -> None:
        """Grava vários preços numa única transação (só os que mudaram)."""
        for key, price_cents in entries:
            await self._insert_price_if_changed(key, price_cents, now)
        await self._conn.commit()

    # --- publicações ---------------------------------------------------------

    async def last_published_price(self, destination: str, key: Key) -> int | None:
        row = await self._one(
            "SELECT price_cents FROM published WHERE destination=? AND store=? AND product_id=?",
            (destination, *key),
        )
        return row[0] if row else None

    async def published_prices(self, destination: str) -> dict[Key, int]:
        async with self._conn.execute(
            "SELECT store, product_id, price_cents FROM published WHERE destination=?",
            (destination,),
        ) as cursor:
            return {(store, pid): price async for store, pid, price in cursor}

    async def mark_published(
        self, destination: str, key: Key, price_cents: int, now: datetime
    ) -> None:
        await self._conn.execute(
            "INSERT INTO published (destination, store, product_id, price_cents, published_at)"
            " VALUES (?,?,?,?,?)"
            " ON CONFLICT (destination, store, product_id) DO UPDATE SET"
            " price_cents=excluded.price_cents, published_at=excluded.published_at",
            (destination, *key, price_cents, _ts(now)),
        )
        await self._conn.commit()

    # --- configuração por servidor ------------------------------------------

    async def get_guild_config(self, guild_id: int) -> GuildConfig | None:
        row = await self._one(
            "SELECT guild_id, channel_id, min_discount FROM guild_config WHERE guild_id=?",
            (guild_id,),
        )
        return GuildConfig(*row) if row else None

    async def set_channel(self, guild_id: int, channel_id: int) -> None:
        await self._conn.execute(
            "INSERT INTO guild_config (guild_id, channel_id) VALUES (?,?)"
            " ON CONFLICT (guild_id) DO UPDATE SET channel_id=excluded.channel_id",
            (guild_id, channel_id),
        )
        await self._conn.commit()

    async def set_min_discount(self, guild_id: int, pct: int) -> None:
        await self._conn.execute(
            "INSERT INTO guild_config (guild_id, min_discount) VALUES (?,?)"
            " ON CONFLICT (guild_id) DO UPDATE SET min_discount=excluded.min_discount",
            (guild_id, pct),
        )
        await self._conn.commit()

    async def delete_guild_config(self, guild_id: int) -> None:
        await self._conn.execute("DELETE FROM guild_config WHERE guild_id=?", (guild_id,))
        await self._conn.commit()

    async def list_guild_configs(self) -> list[GuildConfig]:
        async with self._conn.execute(
            "SELECT guild_id, channel_id, min_discount FROM guild_config"
            " WHERE channel_id IS NOT NULL ORDER BY guild_id"
        ) as cursor:
            return [GuildConfig(*row) async for row in cursor]
