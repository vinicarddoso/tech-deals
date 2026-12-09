import asyncio
import logging
import os
import sys

import httpx
from dotenv import load_dotenv

from techdeals.bot import TechDealsBot
from techdeals.collectors.kabum import KabumCollector
from techdeals.config import ConfigError, Settings, load_settings
from techdeals.pipeline import Destination
from techdeals.publishers.telegram import TelegramPublisher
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
        extra = []
        if settings.telegram_token and settings.telegram_chat_id:
            telegram = TelegramPublisher(client, settings.telegram_token, settings.telegram_chat_id)
            extra.append(
                Destination(
                    key=telegram.key,
                    min_discount=settings.default_min_discount,
                    publish=telegram.publish,
                )
            )
        bot = TechDealsBot(settings, db, [KabumCollector(client)], extra)
        async with bot:
            await bot.start(settings.discord_token)
    finally:
        await client.aclose()
        await db.close()


def configure_logging(level: str) -> None:
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    # httpx registra a URL de cada requisição; a do Telegram contém o token do bot
    for noisy in ("httpx", "httpcore"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def main() -> None:
    load_dotenv()
    try:
        settings = load_settings(os.environ)
    except ConfigError as exc:
        print(f"Erro de configuração: {exc}", file=sys.stderr)
        sys.exit(1)
    configure_logging(settings.log_level)
    try:
        asyncio.run(run(settings))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
