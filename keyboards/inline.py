from __future__ import annotations

from typing import Any

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from keyboards.callbacks import ChannelCD, MenuCD


def main_menu_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(
            text="📢 My Channels",
            callback_data=MenuCD(action="my_channels").pack(),
        ),
        InlineKeyboardButton(
            text="➕ Add Channel",
            callback_data=MenuCD(action="add_channel").pack(),
        ),
    )
    builder.row(
        InlineKeyboardButton(
            text="⚙️ Reaction Settings",
            callback_data=MenuCD(action="reaction_settings").pack(),
        ),
    )
    builder.row(
        InlineKeyboardButton(
            text="❓ Help",
            callback_data=MenuCD(action="help").pack(),
        ),
        InlineKeyboardButton(
            text="ℹ️ About",
            callback_data=MenuCD(action="about").pack(),
        ),
    )
    builder.row(
        InlineKeyboardButton(
            text="✖️ Close",
            callback_data=MenuCD(action="close").pack(),
        ),
    )
    return builder.as_markup()


def back_to_main_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(
            text="⬅️ Back to Menu",
            callback_data=MenuCD(action="main").pack(),
        )
    )
    return builder.as_markup()


def channels_list_kb(
    channels: list[dict[str, Any]],
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for ch in channels:
        status_icon = "🟢" if ch.get("enabled", True) else "🔴"
        title = ch.get("channel_title") or str(ch["channel_id"])
        builder.row(
            InlineKeyboardButton(
                text=f"{status_icon} {title}",
                callback_data=ChannelCD(
                    action="view", channel_id=ch["channel_id"]
                ).pack(),
            )
        )
    builder.row(
        InlineKeyboardButton(
            text="➕ Add Channel",
            callback_data=MenuCD(action="add_channel").pack(),
        ),
        InlineKeyboardButton(
            text="⬅️ Back",
            callback_data=MenuCD(action="main").pack(),
        ),
    )
    return builder.as_markup()


def channel_settings_kb(channel: dict[str, Any]) -> InlineKeyboardMarkup:
    channel_id = channel["channel_id"]
    enabled = channel.get("enabled", True)
    mode = channel.get("reaction_mode", "random")
    prob = channel.get("reaction_probability", 100)
    per_post = channel.get("reactions_per_post", 1)

    mode_label = "🎲 Mode: Random" if mode == "random" else "📌 Mode: Fixed"
    toggle_label = "🔴 Disable" if enabled else "🟢 Enable"

    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(
            text="😀 Set Reactions",
            callback_data=ChannelCD(
                action="set_reactions", channel_id=channel_id
            ).pack(),
        ),
        InlineKeyboardButton(
            text=mode_label,
            callback_data=ChannelCD(
                action="toggle_mode", channel_id=channel_id
            ).pack(),
        ),
    )
    builder.row(
        InlineKeyboardButton(
            text=f"🎯 Probability: {prob}%",
            callback_data=ChannelCD(
                action="prob_menu", channel_id=channel_id
            ).pack(),
        ),
        InlineKeyboardButton(
            text=f"🔢 Per Post: {per_post}",
            callback_data=ChannelCD(
                action="count_menu", channel_id=channel_id
            ).pack(),
        ),
    )
    builder.row(
        InlineKeyboardButton(
            text=toggle_label,
            callback_data=ChannelCD(
                action="toggle_enable", channel_id=channel_id
            ).pack(),
        ),
        InlineKeyboardButton(
            text="🔄 Reset",
            callback_data=ChannelCD(action="reset", channel_id=channel_id).pack(),
        ),
    )
    builder.row(
        InlineKeyboardButton(
            text="🗑 Remove Channel",
            callback_data=ChannelCD(
                action="remove_confirm", channel_id=channel_id
            ).pack(),
        ),
    )
    builder.row(
        InlineKeyboardButton(
            text="⬅️ Back",
            callback_data=MenuCD(action="my_channels").pack(),
        ),
    )
    return builder.as_markup()


def probability_kb(channel_id: int, current_prob: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    options = [25, 50, 75, 100]
    buttons = []
    for val in options:
        label = f"✓ {val}%" if val == current_prob else f"{val}%"
        buttons.append(
            InlineKeyboardButton(
                text=label,
                callback_data=ChannelCD(
                    action="set_prob", channel_id=channel_id, value=val
                ).pack(),
            )
        )
    builder.row(*buttons)
    builder.row(
        InlineKeyboardButton(
            text="⬅️ Back",
            callback_data=ChannelCD(action="view", channel_id=channel_id).pack(),
        )
    )
    return builder.as_markup()


def count_kb(channel_id: int, current_count: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    options = [1, 2, 3]
    buttons = []
    for val in options:
        label = f"✓ {val}" if val == current_count else f"{val}"
        buttons.append(
            InlineKeyboardButton(
                text=label,
                callback_data=ChannelCD(
                    action="set_count", channel_id=channel_id, value=val
                ).pack(),
            )
        )
    builder.row(*buttons)
    builder.row(
        InlineKeyboardButton(
            text="⬅️ Back",
            callback_data=ChannelCD(action="view", channel_id=channel_id).pack(),
        )
    )
    return builder.as_markup()


def confirm_remove_kb(channel_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(
            text="✅ Yes, Remove",
            callback_data=ChannelCD(action="remove", channel_id=channel_id).pack(),
        ),
        InlineKeyboardButton(
            text="❌ Cancel",
            callback_data=ChannelCD(action="view", channel_id=channel_id).pack(),
        ),
    )
    return builder.as_markup()
