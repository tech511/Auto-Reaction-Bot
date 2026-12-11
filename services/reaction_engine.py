from __future__ import annotations

import asyncio
import logging
import random
from typing import Optional

from aiogram import Bot, types
from aiogram.enums import ChatType
from aiogram.exceptions import (
    TelegramAPIError,
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramNetworkError,
    TelegramRetryAfter,
)
from aiogram.types import ReactionTypeEmoji

from database.mongo import MongoDB
from services.channel_manager import ChannelManager
from utils.helpers import normalize_emoji

logger = logging.getLogger(__name__)


class ReactionEngine:
    """Processes incoming channel posts and sends configured emoji reactions."""

    def __init__(
        self, bot: Bot, db: MongoDB, channel_manager: ChannelManager
    ) -> None:
        self.bot = bot
        self.db = db
        self.channel_manager = channel_manager

    async def process_channel_post(self, message: types.Message) -> None:
        if message.chat.type != ChatType.CHANNEL:
            return

        channel_id = message.chat.id
        message_id = message.message_id

        channel = await self.db.get_channel(channel_id)
        if not channel:
            return

        if not channel.get("enabled", True):
            return

        # Prevent duplicate processing across restarts or duplicate updates.
        claimed = await self.db.try_claim_post(channel_id, message_id)
        if not claimed:
            logger.debug(
                "Skipping already-processed post %s in channel %s.",
                message_id,
                channel_id,
            )
            return

        try:
            probability = int(channel.get("reaction_probability", 100))
            if probability <= 0 or (
                probability < 100 and random.uniform(0, 100) > probability
            ):
                await self.db.update_post_status(
                    channel_id, message_id, "skipped", error="probability_skip"
                )
                return

            configured_emojis: list[str] = [
                normalize_emoji(e) for e in (channel.get("reaction_emojis") or []) if e
            ]
            if not configured_emojis:
                await self.db.update_post_status(
                    channel_id, message_id, "skipped", error="no_emojis_configured"
                )
                return

            available, max_channel_reactions = (
                await self.channel_manager.get_channel_available_reactions(channel_id)
            )
            if available is not None:
                if len(available) == 0:
                    await self.db.update_post_status(
                        channel_id,
                        message_id,
                        "skipped",
                        error="channel_reactions_disabled",
                    )
                    return
                allowed_emojis = [e for e in configured_emojis if e in available]
            else:
                allowed_emojis = configured_emojis

            if not allowed_emojis:
                await self.db.update_post_status(
                    channel_id,
                    message_id,
                    "skipped",
                    error="no_allowed_emojis_in_channel",
                )
                return

            requested_count = max(1, int(channel.get("reactions_per_post", 1)))
            count = min(requested_count, max_channel_reactions, len(allowed_emojis))
            mode = channel.get("reaction_mode", "random")

            if mode == "fixed":
                selected = allowed_emojis[:count]
            else:
                selected = random.sample(allowed_emojis, k=count)

            sent_emojis = await self._send_reaction_with_fallback(
                channel_id=channel_id,
                message_id=message_id,
                emojis=selected,
            )

            if sent_emojis:
                await self.db.update_post_status(
                    channel_id, message_id, "reacted", emojis_sent=sent_emojis
                )
                logger.info(
                    "Reacted to post %s in channel %s with %s.",
                    message_id,
                    channel_id,
                    sent_emojis,
                )
            else:
                await self.db.update_post_status(
                    channel_id, message_id, "failed", error="reaction_rejected"
                )

        except TelegramForbiddenError as exc:
            logger.warning(
                "Bot lost permissions/access in channel %s (%s). Disabling channel.",
                channel_id,
                exc.message,
            )
            await self.db.update_channel(channel_id, {"enabled": False})
            await self.db.update_post_status(
                channel_id, message_id, "failed", error="forbidden"
            )
        except Exception as exc:
            logger.exception(
                "Unexpected error reacting to post %s in channel %s: %s",
                message_id,
                channel_id,
                exc,
            )
            await self.db.update_post_status(
                channel_id, message_id, "failed", error=exc.__class__.__name__
            )

    async def _send_reaction_with_fallback(
        self, channel_id: int, message_id: int, emojis: list[str]
    ) -> Optional[list[str]]:
        """Send reactions via setMessageReaction, handling rate limits and API limits."""
        payload = [ReactionTypeEmoji(emoji=e) for e in emojis]
        try:
            await self.bot.set_message_reaction(
                chat_id=channel_id,
                message_id=message_id,
                reaction=payload,
            )
            return emojis
        except TelegramRetryAfter as exc:
            if exc.retry_after <= 5:
                await asyncio.sleep(exc.retry_after)
                await self.bot.set_message_reaction(
                    chat_id=channel_id,
                    message_id=message_id,
                    reaction=payload,
                )
                return emojis
            logger.warning(
                "Rate limited for %ss on channel %s; skipping post %s.",
                exc.retry_after,
                channel_id,
                message_id,
            )
            return None
        except TelegramBadRequest as exc:
            msg = exc.message or ""
            # Bots are often restricted to 1 reaction per message even if channel allows more.
            if "REACTIONS_TOO_MANY" in msg and len(emojis) > 1:
                single = [emojis[0]]
                try:
                    await self.bot.set_message_reaction(
                        chat_id=channel_id,
                        message_id=message_id,
                        reaction=[ReactionTypeEmoji(emoji=single[0])],
                    )
                    return single
                except TelegramAPIError as inner_exc:
                    logger.warning(
                        "Fallback single reaction failed in %s: %s",
                        channel_id,
                        inner_exc,
                    )
                    return None
            logger.warning(
                "TelegramBadRequest reacting to %s/%s: %s",
                channel_id,
                message_id,
                msg,
            )
            return None
        except TelegramNetworkError as exc:
            logger.warning(
                "Network error reacting to %s/%s: %s", channel_id, message_id, exc
            )
            return None
        except TelegramAPIError as exc:
            logger.warning(
                "Telegram API error reacting to %s/%s: %s", channel_id, message_id, exc
            )
            return None
