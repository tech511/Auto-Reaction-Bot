from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Optional

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    bot_token: str
    mongo_url: str
    db_name: str = "auto_reaction_bot"
    owner_id: Optional[int] = None
    port: int = 10000
    log_level: str = "INFO"
    default_emojis: tuple[str, ...] = field(
        default_factory=lambda: ("👍", "❤️", "🔥", "🎉", "👏")
    )
    default_mode: str = "random"
    default_probability: int = 100
    default_reactions_per_post: int = 1


def load_settings() -> Settings:
    """Load and validate application settings from environment variables."""
    load_dotenv()

    bot_token = os.getenv("BOT_TOKEN", "").strip()
    if not bot_token:
        raise ValueError("Missing required environment variable: BOT_TOKEN")

    mongo_url = os.getenv("MONGO_URL", "").strip()
    if not mongo_url:
        raise ValueError("Missing required environment variable: MONGO_URL")

    db_name = os.getenv("DB_NAME", "auto_reaction_bot").strip() or "auto_reaction_bot"

    raw_owner = os.getenv("OWNER_ID", "").strip()
    owner_id: Optional[int] = None
    if raw_owner:
        try:
            owner_id = int(raw_owner)
        except ValueError as exc:
            raise ValueError("OWNER_ID must be a valid integer") from exc

    raw_port = os.getenv("PORT", "10000").strip()
    try:
        port = int(raw_port)
    except ValueError as exc:
        raise ValueError("PORT must be a valid integer") from exc

    log_level = os.getenv("LOG_LEVEL", "INFO").strip().upper() or "INFO"

    return Settings(
        bot_token=bot_token,
        mongo_url=mongo_url,
        db_name=db_name,
        owner_id=owner_id,
        port=port,
        log_level=log_level,
    )
