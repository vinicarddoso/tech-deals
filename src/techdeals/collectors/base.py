from typing import Protocol

from techdeals.models import Offer


class CollectorError(Exception):
    """A loja não pôde ser consultada (bloqueio, erro HTTP, rede)."""


class ParseError(CollectorError):
    """A página da loja veio num formato inesperado."""


class Collector(Protocol):
    store: str
    warnings: list[str]  # avisos da última coleta (ex.: leu só parte das páginas)

    async def collect(self) -> list[Offer]: ...
