from __future__ import annotations

import logging
from typing import Optional

from aiogram import F, Router, types
from aiogram.enums import ChatMemberStatus, ChatType
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from database.mongo import MongoDB
from keyboards.callbacks import MenuCD
from keyboards.inline import (
    back_to_main_kb,
    channel_settings_kb,
    channels_list_kb,
)
from services.channel_manager import ChannelManager
from utils.helpers import format_channel_display, parse_channel_identifier

logger = logging.getLogger(__name__)

router = Router(name="channels")


class ChannelForm(StatesGroup):
    waiting_for_channel = State()


ADD_CHANNEL_PROMPT = (
    "<b>➕ Add Channel</b>\n\n"
    "1. Add me as an <b>Administrator</b> to your channel.\n"
    "2. Send the channel <b>@username</b>, <b>t.me link</b>, numeric <b>ID</b> "
    "(e.g. <code>-1001234567890</code>), or <b>forward any post</b> from the channel.\n\n"
    "Send /cancel to abort."
)


@router.callback_query(MenuCD.filter(F.action == "add_channel"))
async def cb_add_channel(callback: types.CallbackQuery, state: FSMContext) -> None:
    await state.set_state(ChannelForm.waiting_for_channel)
    if callback.message:
        await callback.message.edit_text(
            ADD_CHANNEL_PROMPT, reply_markup=back_to_main_kb()
        )
    await callback.answer()


@router.message(Command("addchannel"))
async def cmd_add_channel(
    message: types.Message,
    command: CommandObject,
    state: FSMContext,
    channel_manager: ChannelManager,
) -> None:
    if not command.args:
        await state.set_state(ChannelForm.waiting_for_channel)
        await message.answer(ADD_CHANNEL_PROMPT, reply_markup=back_to_main_kb())
        return

    identifier = parse_channel_identifier(command.args)
    if identifier is None:
        await message.answer(
            "Invalid channel format. Send a <code>@username</code>, "
            "<code>t.me</code> link, or numeric channel ID (e.g. <code>-100...</code>)."
        )
        return

    await _handle_register_channel(message, identifier, channel_manager, state)


@router.message(ChannelForm.waiting_for_channel)
async def process_channel_input(
    message: types.Message,
    state: FSMContext,
    channel_manager: ChannelManager,
) -> None:
    identifier: Optional[int | str] = None

    if message.forward_from_chat and message.forward_from_chat.type == ChatType.CHANNEL:
        identifier = message.forward_from_chat.id
    elif message.text:
        identifier = parse_channel_identifier(message.text)

    if identifier is None:
        await message.answer(
            "Could not recognize a channel. Please send a <code>@username</code>, "
            "<code>t.me</code> link, numeric ID, or forward a post from the channel "
            "(or /cancel)."
        )
        return

    await _handle_register_channel(message, identifier, channel_manager, state)


async def _handle_register_channel(
    message: types.Message,
    identifier: int | str,
    channel_manager: ChannelManager,
    state: FSMContext,
) -> None:
    if message.from_user is None:
        return

    ok, msg, channel_doc = await channel_manager.register_channel(
        identifier, message.from_user.id
    )
    if not ok or channel_doc is None:
        await message.answer(f"❌ {msg}")
        return

    await state.clear()
    await message.answer(
        f"✅ <b>Channel Registered!</b>\n\n{format_channel_display(channel_doc)}",
        reply_markup=channel_settings_kb(channel_doc),
    )


@router.message(Command("channels"))
async def cmd_channels(message: types.Message, db: MongoDB) -> None:
    if message.from_user is None:
        return
    channels = await db.get_user_channels(message.from_user.id)
    if not channels:
        await message.answer(
            "You have no registered channels. Use /addchannel to register one.",
            reply_markup=channels_list_kb([]),
        )
        return

    await message.answer(
        "<b>📢 Your Registered Channels</b>\n\nTap a channel to manage its settings:",
        reply_markup=channels_list_kb(channels),
    )


@router.message(Command("channelinfo"))
async def cmd_channel_info(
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

    await message.answer(
        format_channel_display(channel),
        reply_markup=channel_settings_kb(channel),
    )


@router.message(Command("removechannel"))
async def cmd_remove_channel(
    message: types.Message,
    command: CommandObject,
    db: MongoDB,
    channel_manager: ChannelManager,
) -> None:
    if message.from_user is None:
        return

    if not command.args:
        channels = await db.get_user_channels(message.from_user.id)
        if not channels:
            await message.answer("You have no registered channels.")
            return
        await message.answer(
            "Select the channel you want to remove:",
            reply_markup=channels_list_kb(channels),
        )
        return

    channel, err = await channel_manager.resolve_user_channel(
        message.from_user.id, command.args
    )
    if not channel:
        await message.answer(f"❌ {err}")
        return

    ok, msg = await channel_manager.remove_channel(
        channel["channel_id"], message.from_user.id
    )
    prefix = "✅" if ok else "❌"
    await message.answer(f"{prefix} {msg}")


@router.message(Command("enable"))
async def cmd_enable(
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

    ok, msg, updated = await channel_manager.set_enabled(
        channel["channel_id"], message.from_user.id, True
    )
    if not ok or not updated:
        await message.answer(f"❌ {msg}")
        return
    await message.answer(
        f"✅ {msg}\n\n{format_channel_display(updated)}",
        reply_markup=channel_settings_kb(updated),
    )


@router.message(Command("disable"))
async def cmd_disable(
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

    ok, msg, updated = await channel_manager.set_enabled(
        channel["channel_id"], message.from_user.id, False
    )
    if not ok or not updated:
        await message.answer(f"❌ {msg}")
        return
    await message.answer(
        f"✅ {msg}\n\n{format_channel_display(updated)}",
        reply_markup=channel_settings_kb(updated),
    )


@router.my_chat_member()
async def on_bot_chat_member_update(
    event: types.ChatMemberUpdated, db: MongoDB
) -> None:
    """Disable auto-reactions if the bot is removed or demoted from a channel."""
    if event.chat.type != ChatType.CHANNEL:
        return

    new_status = event.new_chat_member.status
    channel_id = event.chat.id

    if new_status in {
        ChatMemberStatus.LEFT,
        ChatMemberStatus.KICKED,
        ChatMemberStatus.RESTRICTED,
        ChatMemberStatus.MEMBER,
    }:
        existing = await db.get_channel(channel_id)
        if existing and existing.get("enabled", False):
            await db.update_channel(channel_id, {"enabled": False})
            logger.info(
                "Bot lost admin status (%s) in channel %s; auto-reactions disabled.",
                new_status,
                channel_id,
            )
