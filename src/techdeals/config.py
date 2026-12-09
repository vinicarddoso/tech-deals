from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


class ConfigError(Exception):
    """Configuração inválida ou ausente."""


@dataclass(frozen=True)
class Settings:
    discord_token: str
    database_path: Path = Path("data/techdeals.db")
    interval_minutes: int = 15
    default_min_discount: int = 20
    max_posts_per_cycle: int = 10
    log_level: str = "INFO"
    telegram_token: str | None = None
    telegram_chat_id: str | None = None


def _int(env: Mapping[str, str], name: str, default: int, low: int, high: int | None) -> int:
    raw = env.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ConfigError(f"{name} precisa ser um número inteiro (recebido: {raw!r}).") from None
    if value < low or (high is not None and value > high):
        limite = f"entre {low} e {high}" if high is not None else f"no mínimo {low}"
        raise ConfigError(f"{name} precisa estar {limite} (recebido: {value}).")
    return value


_LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")


def load_settings(env: Mapping[str, str]) -> Settings:
    token = env.get("DISCORD_TOKEN", "").strip()
    if not token:
        raise ConfigError(
            "DISCORD_TOKEN não foi definido. Copie .env.example para .env e cole o token do bot."
        )
    log_level = (env.get("LOG_LEVEL", "").strip() or "INFO").upper()
    if log_level not in _LOG_LEVELS:
        raise ConfigError(f"LOG_LEVEL precisa ser um de {', '.join(_LOG_LEVELS)} (recebido: {log_level}).")
    telegram_token = env.get("TELEGRAM_BOT_TOKEN", "").strip() or None
    telegram_chat_id = env.get("TELEGRAM_CHAT_ID", "").strip() or None
    if bool(telegram_token) != bool(telegram_chat_id):
        raise ConfigError(
            "Para usar o Telegram, preencha TELEGRAM_BOT_TOKEN e TELEGRAM_CHAT_ID (os dois)."
        )
    db_path = env.get("DATABASE_PATH", "").strip()
    return Settings(
        discord_token=token,
        database_path=Path(db_path) if db_path else Settings.database_path,
        interval_minutes=_int(env, "COLLECT_INTERVAL_MINUTES", 15, 5, None),
        default_min_discount=_int(env, "DEFAULT_MIN_DISCOUNT", 20, 1, 90),
        max_posts_per_cycle=_int(env, "MAX_POSTS_PER_CYCLE", 10, 1, 50),
        log_level=log_level,
        telegram_token=telegram_token,
        telegram_chat_id=telegram_chat_id,
    )
