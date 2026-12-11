from __future__ import annotations

from typing import Optional

from aiogram import Router, types
from aiogram.filters import Command, CommandObject

from database.mongo import MongoDB
from keyboards.inline import channel_settings_kb
from services.channel_manager import ChannelManager
from services.reaction_engine import ReactionEngine
from utils.helpers import (
    escape_html,
    parse_channel_identifier,
    parse_emojis_from_text,
)

router = Router(name="reactions")


@router.channel_post()
async def on_channel_post(
    message: types.Message, reaction_engine: ReactionEngine
) -> None:
    """Detect all new channel posts (text or media) and trigger auto-reactions."""
    await reaction_engine.process_channel_post(message)


def _split_channel_and_emojis(args: str) -> tuple[Optional[str], str]:
    """If the first token looks like a channel ID/@username/link, split it from emojis."""
    parts = args.strip().split(maxsplit=1)
    if not parts:
        return None, ""
    first = parts[0]
    if parse_channel_identifier(first) is not None:
        return first, parts[1] if len(parts) > 1 else ""
    return None, args.strip()


@router.message(Command("setreaction"))
async def cmd_set_reaction(
    message: types.Message,
    command: CommandObject,
    db: MongoDB,
    channel_manager: ChannelManager,
) -> None:
    if message.from_user is None:
        return
    if not command.args:
        await message.answer(
            "Usage: <code>/setreaction 👍 ❤️ 🔥</code>\n"
            "Or for a specific channel: <code>/setreaction @channel 👍 ❤️</code>"
        )
        return

    raw_ch, emoji_text = _split_channel_and_emojis(command.args)
    channel, err = await channel_manager.resolve_user_channel(
        message.from_user.id, raw_ch
    )
    if not channel:
        await message.answer(f"❌ {err}")
        return

    parsed = parse_emojis_from_text(emoji_text)
    if not parsed:
        await message.answer("❌ Please provide at least one emoji.")
        return

    valid, invalid = await channel_manager.validate_emojis_for_channel(
        channel["channel_id"], parsed
    )
    if not valid:
        await message.answer(
            f"❌ None of the provided emojis are supported in this channel: "
            f"{escape_html(' '.join(invalid))}"
        )
        return

    updated = await db.update_channel(
        channel["channel_id"], {"reaction_emojis": valid}
    )
    reply = f"✅ Reaction emojis updated to: {' '.join(valid)}"
    if invalid:
        reply += f"\n⚠️ Ignored unsupported emojis: {escape_html(' '.join(invalid))}"
    await message.answer(
        reply, reply_markup=channel_settings_kb(updated) if updated else None
    )


@router.message(Command("addreaction"))
async def cmd_add_reaction(
    message: types.Message,
    command: CommandObject,
    db: MongoDB,
    channel_manager: ChannelManager,
) -> None:
    if message.from_user is None:
        return
    if not command.args:
        await message.answer(
            "Usage: <code>/addreaction 🎉 👏</code>\n"
            "Or: <code>/addreaction @channel 🎉 👏</code>"
        )
        return

    raw_ch, emoji_text = _split_channel_and_emojis(command.args)
    channel, err = await channel_manager.resolve_user_channel(
        message.from_user.id, raw_ch
    )
    if not channel:
        await message.answer(f"❌ {err}")
        return

    parsed = parse_emojis_from_text(emoji_text)
    if not parsed:
        await message.answer("❌ Please provide at least one emoji to add.")
        return

    valid, invalid = await channel_manager.validate_emojis_for_channel(
        channel["channel_id"], parsed
    )
    if not valid:
        await message.answer(
            f"❌ Unsupported emoji(s): {escape_html(' '.join(invalid))}"
        )
        return

    existing: list[str] = list(channel.get("reaction_emojis") or [])
    merged = list(existing)
    for emoji in valid:
        if emoji not in merged:
            merged.append(emoji)

    updated = await db.update_channel(
        channel["channel_id"], {"reaction_emojis": merged}
    )
    reply = f"✅ Reactions list: {' '.join(merged)}"
    if invalid:
        reply += f"\n⚠️ Ignored unsupported: {escape_html(' '.join(invalid))}"
    await message.answer(
        reply, reply_markup=channel_settings_kb(updated) if updated else None
    )


@router.message(Command("removereaction"))
async def cmd_remove_reaction(
    message: types.Message,
    command: CommandObject,
    db: MongoDB,
    channel_manager: ChannelManager,
) -> None:
    if message.from_user is None:
        return
    if not command.args:
        await message.answer(
            "Usage: <code>/removereaction 👍</code>\n"
            "Or: <code>/removereaction @channel 👍</code>"
        )
        return

    raw_ch, emoji_text = _split_channel_and_emojis(command.args)
    channel, err = await channel_manager.resolve_user_channel(
        message.from_user.id, raw_ch
    )
    if not channel:
        await message.answer(f"❌ {err}")
        return

    to_remove = set(parse_emojis_from_text(emoji_text))
    if not to_remove:
        await message.answer("❌ Please provide at least one emoji to remove.")
        return

    existing: list[str] = list(channel.get("reaction_emojis") or [])
    remaining = [e for e in existing if e not in to_remove]
    if not remaining:
        await message.answer(
            "❌ At least one reaction emoji must remain configured. "
            "Use /setreaction to replace the list instead."
        )
        return

    updated = await db.update_channel(
        channel["channel_id"], {"reaction_emojis": remaining}
    )
    await message.answer(
        f"✅ Remaining reactions: {' '.join(remaining)}",
        reply_markup=channel_settings_kb(updated) if updated else None,
    )


@router.message(Command("listreactions"))
async def cmd_list_reactions(
    message: types.Message,
    command: CommandObject,
    channel_manager: ChannelManager,
) -> None:
    if message.from_user is None:
        return
    channel, err = await channel_manager.resolve_user_channel(
        message.from_user.id, command.args
    )
    if not channel:
        await message.answer(f"❌ {err}")
        return

    emojis = " ".join(channel.get("reaction_emojis") or []) or "None"
    title = escape_html(channel.get("channel_title") or str(channel["channel_id"]))
    await message.answer(
        f"<b>😀 Configured Reactions for {title}</b>\n\n{emojis}",
        reply_markup=channel_settings_kb(channel),
    )


@router.message(Command("random"))
async def cmd_random_mode(
    message: types.Message,
    command: CommandObject,
    channel_manager: ChannelManager,
) -> None:
    if message.from_user is None:
        return
    channel, err = await channel_manager.resolve_user_channel(
        message.from_user.id, command.args
    )
    if not channel:
        await message.answer(f"❌ {err}")
        return

    ok, msg, updated = await channel_manager.set_reaction_mode(
        channel["channel_id"], message.from_user.id, "random"
    )
    if not ok or not updated:
        await message.answer(f"❌ {msg}")
        return
    await message.answer(f"🎲 {msg}", reply_markup=channel_settings_kb(updated))


@router.message(Command("fixed"))
async def cmd_fixed_mode(
    message: types.Message,
    command: CommandObject,
    channel_manager: ChannelManager,
) -> None:
    if message.from_user is None:
        return
    channel, err = await channel_manager.resolve_user_channel(
        message.from_user.id, command.args
    )
    if not channel:
        await message.answer(f"❌ {err}")
        return

    ok, msg, updated = await channel_manager.set_reaction_mode(
        channel["channel_id"], message.from_user.id, "fixed"
    )
    if not ok or not updated:
        await message.answer(f"❌ {msg}")
        return
    await message.answer(f"📌 {msg}", reply_markup=channel_settings_kb(updated))


@router.message(Command("resetreactions"))
async def cmd_reset_reactions(
    message: types.Message,
    command: CommandObject,
    channel_manager: ChannelManager,
) -> None:
    if message.from_user is None:
        return
    channel, err = await channel_manager.resolve_user_channel(
        message.from_user.id, command.args
    )
    if not channel:
        await message.answer(f"❌ {err}")
        return

    ok, msg, updated = await channel_manager.reset_reactions(
        channel["channel_id"], message.from_user.id
    )
    if not ok or not updated:
        await message.answer(f"❌ {msg}")
        return
    await message.answer(f"🔄 {msg}", reply_markup=channel_settings_kb(updated))
