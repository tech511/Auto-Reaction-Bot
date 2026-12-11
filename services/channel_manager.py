from __future__ import annotations

import logging
from typing import Any, Optional

from aiogram import Bot, types
from aiogram.enums import ChatMemberStatus, ChatType
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest, TelegramForbiddenError
from aiogram.types import ReactionTypeEmoji

from config import Settings
from database.mongo import MongoDB
from utils.helpers import is_valid_telegram_emoji, normalize_emoji

logger = logging.getLogger(__name__)


class ChannelManager:
    """Manages channel registration, permissions, and reaction settings."""

    def __init__(self, bot: Bot, db: MongoDB, settings: Settings) -> None:
        self.bot = bot
        self.db = db
        self.settings = settings

    async def verify_bot_permissions(
        self, chat_identifier: int | str
    ) -> tuple[bool, str, Optional[types.Chat]]:
        """Verify that the target is a channel and the bot has administrator permissions."""
        try:
            chat = await self.bot.get_chat(chat_identifier)
        except TelegramForbiddenError:
            return False, "I don't have access to that channel. Add me as an admin first.", None
        except TelegramBadRequest as exc:
            return False, f"Could not find that channel ({exc.message}).", None
        except TelegramAPIError as exc:
            logger.warning("Telegram API error fetching chat %s: %s", chat_identifier, exc)
            return False, "Telegram API error while checking the channel.", None

        if chat.type != ChatType.CHANNEL:
            return False, "Only Telegram channels are supported.", None

        try:
            bot_member = await self.bot.get_chat_member(chat.id, self.bot.id)
        except TelegramAPIError as exc:
            logger.warning("Failed to check bot membership in %s: %s", chat.id, exc)
            return False, "Could not verify my administrator status in that channel.", None

        if bot_member.status not in {ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR}:
            return (
                False,
                "I must be an administrator in the channel to react to posts.",
                None,
            )

        return True, "OK", chat

    async def verify_user_permissions(
        self, channel_id: int, user_id: int
    ) -> tuple[bool, str]:
        """Verify that the user is authorized to manage the channel."""
        if self.settings.owner_id is not None and user_id == self.settings.owner_id:
            return True, "OK"

        channel = await self.db.get_channel(channel_id)
        if channel is not None and channel.get("owner_id") == user_id:
            return True, "OK"

        try:
            member = await self.bot.get_chat_member(channel_id, user_id)
            if member.status in {ChatMemberStatus.CREATOR, ChatMemberStatus.ADMINISTRATOR}:
                return True, "OK"
        except TelegramAPIError:
            pass

        return False, "You are not authorized to manage this channel."

    async def get_channel_available_reactions(
        self, channel_id: int
    ) -> tuple[Optional[set[str]], int]:
        """Return (allowed_emoji_set_or_None_if_all_allowed, max_reaction_count)."""
        try:
            chat = await self.bot.get_chat(channel_id)
        except TelegramAPIError as exc:
            logger.warning("Failed to fetch chat info for %s: %s", channel_id, exc)
            return None, 1

        max_count = getattr(chat, "max_reaction_count", None)
        if not isinstance(max_count, int) or max_count < 1:
            max_count = 1

        available = getattr(chat, "available_reactions", None)
        if available is None:
            # None means all standard Telegram reactions are allowed.
            return None, max_count

        allowed: set[str] = set()
        for item in available:
            if isinstance(item, ReactionTypeEmoji):
                allowed.add(normalize_emoji(item.emoji))
        return allowed, max_count

    async def validate_emojis_for_channel(
        self, channel_id: int, emojis: list[str]
    ) -> tuple[list[str], list[str]]:
        """Validate emojis against Telegram's supported set and the channel's available reactions."""
        available, _ = await self.get_channel_available_reactions(channel_id)

        valid: list[str] = []
        invalid: list[str] = []
        seen: set[str] = set()

        for raw in emojis:
            emoji = normalize_emoji(raw)
            if not is_valid_telegram_emoji(emoji):
                if raw not in invalid:
                    invalid.append(raw)
                continue
            if available is not None and emoji not in available:
                if raw not in invalid:
                    invalid.append(raw)
                continue
            if emoji not in seen:
                seen.add(emoji)
                valid.append(emoji)

        return valid, invalid

    async def register_channel(
        self, chat_identifier: int | str, user_id: int
    ) -> tuple[bool, str, Optional[dict[str, Any]]]:
        """Validate bot & user permissions and register a channel in MongoDB."""
        ok, msg, chat = await self.verify_bot_permissions(chat_identifier)
        if not ok or chat is None:
            return False, msg, None

        # Verify user is an admin/creator of the channel (or global bot owner).
        is_global_owner = (
            self.settings.owner_id is not None and user_id == self.settings.owner_id
        )
        if not is_global_owner:
            try:
                user_member = await self.bot.get_chat_member(chat.id, user_id)
                if user_member.status not in {
                    ChatMemberStatus.CREATOR,
                    ChatMemberStatus.ADMINISTRATOR,
                }:
                    return (
                        False,
                        "Only channel administrators or the channel owner can register this channel.",
                        None,
                    )
            except TelegramAPIError:
                return (
                    False,
                    "Could not verify that you are an administrator of this channel.",
                    None,
                )

        existing = await self.db.get_channel(chat.id)
        if existing and existing.get("owner_id") != user_id and not is_global_owner:
            return (
                False,
                "This channel is already registered by another administrator.",
                None,
            )

        # Filter default emojis against what the channel actually allows.
        valid_defaults, _ = await self.validate_emojis_for_channel(
            chat.id, list(self.settings.default_emojis)
        )
        if not valid_defaults:
            available, _ = await self.get_channel_available_reactions(chat.id)
            if available:
                valid_defaults = sorted(available)[:5]
            else:
                valid_defaults = list(self.settings.default_emojis)

        channel_doc = await self.db.register_channel(
            channel_id=chat.id,
            channel_title=chat.title or "Untitled Channel",
            channel_username=chat.username,
            owner_id=user_id,
            reaction_emojis=valid_defaults,
            reaction_mode=self.settings.default_mode,
            reaction_probability=self.settings.default_probability,
            reactions_per_post=self.settings.default_reactions_per_post,
            enabled=True,
        )
        return True, "Channel registered successfully.", channel_doc

    async def resolve_user_channel(
        self, user_id: int, raw_identifier: Optional[str] = None
    ) -> tuple[Optional[dict[str, Any]], str]:
        """Resolve a channel owned by the user, or auto-select if they only have one."""
        channels = await self.db.get_user_channels(user_id)
        if not channels:
            return None, "You have no registered channels. Use /addchannel first."

        if not raw_identifier:
            if len(channels) == 1:
                return channels[0], "OK"
            return None, "Please specify a channel ID or @username (or use /channels)."

        from utils.helpers import parse_channel_identifier

        parsed = parse_channel_identifier(raw_identifier)
        if isinstance(parsed, int):
            ch = await self.db.get_channel(parsed)
        elif isinstance(parsed, str):
            ch = await self.db.get_channel_by_username(parsed)
        else:
            ch = None

        if not ch:
            return None, "Channel not found in your registered channels."

        allowed, reason = await self.verify_user_permissions(ch["channel_id"], user_id)
        if not allowed:
            return None, reason

        return ch, "OK"

    async def remove_channel(self, channel_id: int, user_id: int) -> tuple[bool, str]:
        allowed, reason = await self.verify_user_permissions(channel_id, user_id)
        if not allowed:
            return False, reason
        deleted = await self.db.delete_channel(channel_id)
        if not deleted:
            return False, "Channel was not found."
        return True, "Channel removed successfully."

    async def set_enabled(
        self, channel_id: int, user_id: int, enabled: bool
    ) -> tuple[bool, str, Optional[dict[str, Any]]]:
        allowed, reason = await self.verify_user_permissions(channel_id, user_id)
        if not allowed:
            return False, reason, None
        if enabled:
            bot_ok, bot_msg, _ = await self.verify_bot_permissions(channel_id)
            if not bot_ok:
                return False, bot_msg, None
        updated = await self.db.update_channel(channel_id, {"enabled": enabled})
        state_text = "enabled" if enabled else "disabled"
        return True, f"Auto-reactions {state_text}.", updated

    async def set_reaction_mode(
        self, channel_id: int, user_id: int, mode: str
    ) -> tuple[bool, str, Optional[dict[str, Any]]]:
        if mode not in {"random", "fixed"}:
            return False, "Mode must be 'random' or 'fixed'.", None
        allowed, reason = await self.verify_user_permissions(channel_id, user_id)
        if not allowed:
            return False, reason, None
        updated = await self.db.update_channel(channel_id, {"reaction_mode": mode})
        return True, f"Reaction mode set to {mode}.", updated

    async def set_reaction_probability(
        self, channel_id: int, user_id: int, probability: int
    ) -> tuple[bool, str, Optional[dict[str, Any]]]:
        if not (0 <= probability <= 100):
            return False, "Probability must be between 0 and 100.", None
        allowed, reason = await self.verify_user_permissions(channel_id, user_id)
        if not allowed:
            return False, reason, None
        updated = await self.db.update_channel(
            channel_id, {"reaction_probability": probability}
        )
        return True, f"Reaction probability set to {probability}%.", updated

    async def set_reactions_per_post(
        self, channel_id: int, user_id: int, count: int
    ) -> tuple[bool, str, Optional[dict[str, Any]]]:
        if count < 1:
            return False, "Reactions per post must be at least 1.", None
        allowed, reason = await self.verify_user_permissions(channel_id, user_id)
        if not allowed:
            return False, reason, None

        _, max_count = await self.get_channel_available_reactions(channel_id)
        effective_count = min(count, max_count)
        updated = await self.db.update_channel(
            channel_id, {"reactions_per_post": effective_count}
        )
        if effective_count < count:
            return (
                True,
                f"Channel limit is {max_count}; reactions per post set to {effective_count}.",
                updated,
            )
        return True, f"Reactions per post set to {effective_count}.", updated

    async def reset_reactions(
        self, channel_id: int, user_id: int
    ) -> tuple[bool, str, Optional[dict[str, Any]]]:
        allowed, reason = await self.verify_user_permissions(channel_id, user_id)
        if not allowed:
            return False, reason, None
        valid_defaults, _ = await self.validate_emojis_for_channel(
            channel_id, list(self.settings.default_emojis)
        )
        updated = await self.db.update_channel(
            channel_id,
            {
                "reaction_emojis": valid_defaults or list(self.settings.default_emojis),
                "reaction_mode": self.settings.default_mode,
                "reaction_probability": self.settings.default_probability,
                "reactions_per_post": self.settings.default_reactions_per_post,
            },
        )
        return True, "Reaction settings reset to defaults.", updated
