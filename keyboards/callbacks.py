from __future__ import annotations

from aiogram.filters.callback_data import CallbackData


class MenuCD(CallbackData, prefix="menu"):
    action: str


class ChannelCD(CallbackData, prefix="ch"):
    action: str
    channel_id: int
    value: int = 0
