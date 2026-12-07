import asyncio
import logging
import os
import sys

import httpx
from dotenv import load_dotenv

from techdeals.bot import TechDealsBot
from techdeals.collectors.kabum import KabumCollector
from techdeals.config import ConfigError, Settings, load_settings
from techdeals.storage import Database

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)


async def run(settings: Settings) -> None:
    db = await Database.open(settings.database_path)
    client = httpx.AsyncClient(
        timeout=20,
        headers={"User-Agent": USER_AGENT, "Accept-Language": "pt-BR,pt;q=0.9"},
        follow_redirects=True,
    )
    try:
        bot = TechDealsBot(settings, db, [KabumCollector(client)])
        async with bot:
            await bot.start(settings.discord_token)
    finally:
        await client.aclose()
        await db.close()


def main() -> None:
    load_dotenv()
    try:
        settings = load_settings(os.environ)
    except ConfigError as exc:
        print(f"Erro de configuração: {exc}", file=sys.stderr)
        sys.exit(1)
    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        asyncio.run(run(settings))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
