from __future__ import annotations

from aiogram import F, Router, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from database.mongo import MongoDB
from keyboards.callbacks import ChannelCD
from keyboards.inline import (
    channel_settings_kb,
    channels_list_kb,
    confirm_remove_kb,
    count_kb,
    probability_kb,
)
from services.channel_manager import ChannelManager
from utils.helpers import (
    escape_html,
    format_channel_display,
    parse_emojis_from_text,
)

router = Router(name="settings")


class ReactionForm(StatesGroup):
    waiting_for_emojis = State()


async def _get_authorized_channel(
    callback: types.CallbackQuery,
    channel_id: int,
    db: MongoDB,
    channel_manager: ChannelManager,
):
    channel = await db.get_channel(channel_id)
    if not channel:
        await callback.answer("Channel not found.", show_alert=True)
        return None
    allowed, reason = await channel_manager.verify_user_permissions(
        channel_id, callback.from_user.id
    )
    if not allowed:
        await callback.answer(reason, show_alert=True)
        return None
    return channel


@router.callback_query(ChannelCD.filter(F.action == "view"))
async def cb_view_channel(
    callback: types.CallbackQuery,
    callback_data: ChannelCD,
    db: MongoDB,
    channel_manager: ChannelManager,
    state: FSMContext,
) -> None:
    await state.clear()
    channel = await _get_authorized_channel(
        callback, callback_data.channel_id, db, channel_manager
    )
    if not channel:
        return
    if callback.message:
        await callback.message.edit_text(
            format_channel_display(channel),
            reply_markup=channel_settings_kb(channel),
        )
    await callback.answer()


@router.callback_query(ChannelCD.filter(F.action == "set_reactions"))
async def cb_set_reactions(
    callback: types.CallbackQuery,
    callback_data: ChannelCD,
    db: MongoDB,
    channel_manager: ChannelManager,
    state: FSMContext,
) -> None:
    channel = await _get_authorized_channel(
        callback, callback_data.channel_id, db, channel_manager
    )
    if not channel:
        return

    await state.set_state(ReactionForm.waiting_for_emojis)
    await state.update_data(channel_id=channel["channel_id"])

    title = escape_html(channel.get("channel_title") or str(channel["channel_id"]))
    if callback.message:
        await callback.message.edit_text(
            f"<b>😀 Set Reactions for {title}</b>\n\n"
            "Send the emoji(s) you want to use, separated by spaces "
            "(e.g. <code>👍 ❤️ 🔥 🎉</code>).\n\n"
            "Send /cancel to abort."
        )
    await callback.answer()


@router.message(ReactionForm.waiting_for_emojis)
async def process_emoji_input(
    message: types.Message,
    state: FSMContext,
    db: MongoDB,
    channel_manager: ChannelManager,
) -> None:
    if not message.text or message.from_user is None:
        await message.answer("Please send emoji characters (or /cancel).")
        return

    data = await state.get_data()
    channel_id = data.get("channel_id")
    if channel_id is None:
        await state.clear()
        await message.answer("Session expired. Please select your channel again.")
        return

    allowed, reason = await channel_manager.verify_user_permissions(
        channel_id, message.from_user.id
    )
    if not allowed:
        await state.clear()
        await message.answer(f"❌ {reason}")
        return

    parsed = parse_emojis_from_text(message.text)
    if not parsed:
        await message.answer("❌ No emojis detected. Try again or send /cancel.")
        return

    valid, invalid = await channel_manager.validate_emojis_for_channel(
        channel_id, parsed
    )
    if not valid:
        await message.answer(
            f"❌ None of those emojis are supported in this channel: "
            f"{escape_html(' '.join(invalid))}\nTry again or send /cancel."
        )
        return

    updated = await db.update_channel(channel_id, {"reaction_emojis": valid})
    await state.clear()

    note = ""
    if invalid:
        note = f"\n⚠️ Ignored unsupported: {escape_html(' '.join(invalid))}"

    if updated:
        await message.answer(
            f"✅ Reactions updated!{note}\n\n{format_channel_display(updated)}",
            reply_markup=channel_settings_kb(updated),
        )


@router.callback_query(ChannelCD.filter(F.action == "toggle_mode"))
async def cb_toggle_mode(
    callback: types.CallbackQuery,
    callback_data: ChannelCD,
    db: MongoDB,
    channel_manager: ChannelManager,
) -> None:
    channel = await _get_authorized_channel(
        callback, callback_data.channel_id, db, channel_manager
    )
    if not channel:
        return

    new_mode = "fixed" if channel.get("reaction_mode", "random") == "random" else "random"
    ok, msg, updated = await channel_manager.set_reaction_mode(
        channel["channel_id"], callback.from_user.id, new_mode
    )
    if not ok or not updated:
        await callback.answer(msg, show_alert=True)
        return
    if callback.message:
        await callback.message.edit_text(
            format_channel_display(updated),
            reply_markup=channel_settings_kb(updated),
        )
    await callback.answer(msg)


@router.callback_query(ChannelCD.filter(F.action == "prob_menu"))
async def cb_prob_menu(
    callback: types.CallbackQuery,
    callback_data: ChannelCD,
    db: MongoDB,
    channel_manager: ChannelManager,
) -> None:
    channel = await _get_authorized_channel(
        callback, callback_data.channel_id, db, channel_manager
    )
    if not channel:
        return
    current = int(channel.get("reaction_probability", 100))
    if callback.message:
        await callback.message.edit_text(
            f"<b>🎯 Reaction Probability</b>\n\n"
            f"Current setting: <b>{current}%</b>\n"
            "Choose how often the bot should react to new posts:",
            reply_markup=probability_kb(channel["channel_id"], current),
        )
    await callback.answer()


@router.callback_query(ChannelCD.filter(F.action == "set_prob"))
async def cb_set_prob(
    callback: types.CallbackQuery,
    callback_data: ChannelCD,
    channel_manager: ChannelManager,
) -> None:
    ok, msg, updated = await channel_manager.set_reaction_probability(
        callback_data.channel_id, callback.from_user.id, callback_data.value
    )
    if not ok or not updated:
        await callback.answer(msg, show_alert=True)
        return
    if callback.message:
        await callback.message.edit_text(
            format_channel_display(updated),
            reply_markup=channel_settings_kb(updated),
        )
    await callback.answer(msg)


@router.callback_query(ChannelCD.filter(F.action == "count_menu"))
async def cb_count_menu(
    callback: types.CallbackQuery,
    callback_data: ChannelCD,
    db: MongoDB,
    channel_manager: ChannelManager,
) -> None:
    channel = await _get_authorized_channel(
        callback, callback_data.channel_id, db, channel_manager
    )
    if not channel:
        return
    current = int(channel.get("reactions_per_post", 1))
    if callback.message:
        await callback.message.edit_text(
            f"<b>🔢 Reactions Per Post</b>\n\n"
            f"Current setting: <b>{current}</b>\n"
            "Select how many emojis to add per post (respects channel/Telegram limits):",
            reply_markup=count_kb(channel["channel_id"], current),
        )
    await callback.answer()


@router.callback_query(ChannelCD.filter(F.action == "set_count"))
async def cb_set_count(
    callback: types.CallbackQuery,
    callback_data: ChannelCD,
    channel_manager: ChannelManager,
) -> None:
    ok, msg, updated = await channel_manager.set_reactions_per_post(
        callback_data.channel_id, callback.from_user.id, callback_data.value
    )
    if not ok or not updated:
        await callback.answer(msg, show_alert=True)
        return
    if callback.message:
        await callback.message.edit_text(
            format_channel_display(updated),
            reply_markup=channel_settings_kb(updated),
        )
    await callback.answer(msg)


@router.callback_query(ChannelCD.filter(F.action == "toggle_enable"))
async def cb_toggle_enable(
    callback: types.CallbackQuery,
    callback_data: ChannelCD,
    db: MongoDB,
    channel_manager: ChannelManager,
) -> None:
    channel = await _get_authorized_channel(
        callback, callback_data.channel_id, db, channel_manager
    )
    if not channel:
        return

    new_state = not channel.get("enabled", True)
    ok, msg, updated = await channel_manager.set_enabled(
        channel["channel_id"], callback.from_user.id, new_state
    )
    if not ok or not updated:
        await callback.answer(msg, show_alert=True)
        return
    if callback.message:
        await callback.message.edit_text(
            format_channel_display(updated),
            reply_markup=channel_settings_kb(updated),
        )
    await callback.answer(msg)


@router.callback_query(ChannelCD.filter(F.action == "reset"))
async def cb_reset(
    callback: types.CallbackQuery,
    callback_data: ChannelCD,
    channel_manager: ChannelManager,
) -> None:
    ok, msg, updated = await channel_manager.reset_reactions(
        callback_data.channel_id, callback.from_user.id
    )
    if not ok or not updated:
        await callback.answer(msg, show_alert=True)
        return
    if callback.message:
        await callback.message.edit_text(
            format_channel_display(updated),
            reply_markup=channel_settings_kb(updated),
        )
    await callback.answer(msg)


@router.callback_query(ChannelCD.filter(F.action == "remove_confirm"))
async def cb_remove_confirm(
    callback: types.CallbackQuery,
    callback_data: ChannelCD,
    db: MongoDB,
    channel_manager: ChannelManager,
) -> None:
    channel = await _get_authorized_channel(
        callback, callback_data.channel_id, db, channel_manager
    )
    if not channel:
        return
    title = escape_html(channel.get("channel_title") or str(channel["channel_id"]))
    if callback.message:
        await callback.message.edit_text(
            f"Are you sure you want to remove <b>{title}</b>?",
            reply_markup=confirm_remove_kb(channel["channel_id"]),
        )
    await callback.answer()


@router.callback_query(ChannelCD.filter(F.action == "remove"))
async def cb_remove_channel(
    callback: types.CallbackQuery,
    callback_data: ChannelCD,
    db: MongoDB,
    channel_manager: ChannelManager,
) -> None:
    ok, msg = await channel_manager.remove_channel(
        callback_data.channel_id, callback.from_user.id
    )
    if not ok:
        await callback.answer(msg, show_alert=True)
        return

    channels = await db.get_user_channels(callback.from_user.id)
    if callback.message:
        await callback.message.edit_text(
            f"✅ {msg}\n\n<b>📢 My Channels</b>",
            reply_markup=channels_list_kb(channels),
        )
    await callback.answer(msg)
