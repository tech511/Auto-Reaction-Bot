from __future__ import annotations

import html
import re
from typing import Any, Optional

# Standard reaction emojis supported by the Telegram Bot API.
TELEGRAM_SUPPORTED_REACTIONS: frozenset[str] = frozenset(
    {
        "👍", "👎", "❤️", "🔥", "🥰", "👏", "😁", "🤔", "🤯", "😱",
        "🤬", "😢", "🎉", "🤩", "🤮", "💩", "🙏", "👌", "🕊", "🤡",
        "🥱", "🥴", "😍", "🐳", "❤️‍🔥", "🌚", "🌭", "💯", "🤣", "⚡",
        "🍌", "🏆", "💔", "🤨", "😐", "🍓", "🍾", "💋", "🖕", "😈",
        "😴", "😭", "🤓", "👻", "👨‍💻", "👀", "🎃", "🙈", "😇", "😨",
        "🤝", "✍️", "🤗", "🫡", "🎅", "🎄", "☃️", "💅", "🤪", "🗿",
        "🆒", "💘", "🙉", "🦄", "😘", "💊", "🙊", "😎", "👾", "🤷‍♂️",
        "🤷", "🤷‍♀️", "😡",
    }
)

# Map common variation-selector variants to Telegram's canonical form.
_CANONICAL_ALIASES: dict[str, str] = {
    "❤": "❤️",
    "❤️‍🔥": "❤️‍🔥",
    "🕊️": "🕊",
    "✍️": "✍️",
    "✍": "✍️",
    "☃": "☃️",
    "⚡": "⚡",
}

_TME_PUBLIC_RE = re.compile(
    r"^(?:https?://)?(?:t\.me|telegram\.me)/([A-Za-z0-9_]{4,})(?:/\d+)?/?$"
)
_TME_PRIVATE_RE = re.compile(
    r"^(?:https?://)?(?:t\.me|telegram\.me)/c/(\d+)(?:/\d+)?/?$"
)


def escape_html(text: str) -> str:
    return html.escape(text, quote=False)


def normalize_emoji(raw: str) -> str:
    cleaned = raw.strip()
    return _CANONICAL_ALIASES.get(cleaned, cleaned)


def is_valid_telegram_emoji(emoji: str) -> bool:
    return normalize_emoji(emoji) in TELEGRAM_SUPPORTED_REACTIONS


def parse_emojis_from_text(text: str) -> list[str]:
    """Extract and deduplicate reaction emojis from space/comma-separated text or adjacent emojis."""
    tokens = [t for t in re.split(r"[\s,]+", text.strip()) if t]
    result: list[str] = []
    seen: set[str] = set()

    # Sort supported emojis longest-first so compound ZWJ emojis match before base parts.
    ordered_supported = sorted(TELEGRAM_SUPPORTED_REACTIONS, key=len, reverse=True)

    for token in tokens:
        normalized = normalize_emoji(token)
        if normalized in TELEGRAM_SUPPORTED_REACTIONS:
            if normalized not in seen:
                seen.add(normalized)
                result.append(normalized)
            continue

        # Attempt greedy scan for adjacent emojis without spaces (e.g. "👍❤️🔥")
        idx = 0
        matched_any = False
        while idx < len(token):
            matched = None
            for candidate in ordered_supported:
                if token.startswith(candidate, idx):
                    matched = candidate
                    break
            if matched is None:
                # Check alias prefixes
                for alias, canonical in _CANONICAL_ALIASES.items():
                    if token.startswith(alias, idx):
                        matched = canonical
                        idx += len(alias)
                        break
                if matched is None:
                    idx += 1
                    continue
            else:
                idx += len(matched)

            matched_any = True
            if matched not in seen:
                seen.add(matched)
                result.append(matched)

        if not matched_any and token not in seen:
            # Keep unknown token so caller can report it as invalid
            seen.add(token)
            result.append(token)

    return result


def parse_channel_identifier(raw: str) -> Optional[int | str]:
    """Parse a channel ID, @username, or t.me link into a Telegram chat_id or @username."""
    value = raw.strip()
    if not value:
        return None

    if re.fullmatch(r"-100\d{5,}", value):
        return int(value)
    if re.fullmatch(r"-\d{5,}", value):
        return int(value)

    private_match = _TME_PRIVATE_RE.match(value)
    if private_match:
        return int(f"-100{private_match.group(1)}")

    public_match = _TME_PUBLIC_RE.match(value)
    if public_match:
        username = public_match.group(1)
        if username.lower() not in {"joinchat", "addstickers", "s"}:
            return f"@{username}"

    if value.startswith("@") and len(value) > 4:
        return value

    if re.fullmatch(r"[A-Za-z0-9_]{5,}", value):
        return f"@{value}"

    return None


def format_channel_display(channel: dict[str, Any]) -> str:
    title = escape_html(channel.get("channel_title") or "Untitled Channel")
    channel_id = channel["channel_id"]
    username = channel.get("channel_username")
    handle = f"@{escape_html(username)}" if username else "Private Channel"
    status = "Enabled" if channel.get("enabled", True) else "Disabled"
    emojis = " ".join(channel.get("reaction_emojis") or []) or "None"
    mode = str(channel.get("reaction_mode", "random")).capitalize()
    prob = channel.get("reaction_probability", 100)
    per_post = channel.get("reactions_per_post", 1)

    return (
        f"<b>{title}</b>\n"
        f"• ID: <code>{channel_id}</code>\n"
        f"• Handle: {handle}\n"
        f"• Status: <b>{status}</b>\n"
        f"• Mode: <b>{mode}</b>\n"
        f"• Probability: <b>{prob}%</b>\n"
        f"• Reactions/Post: <b>{per_post}</b>\n"
        f"• Emojis: {emojis}"
    )
