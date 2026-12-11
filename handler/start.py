from __future__ import annotations

from aiogram import F, Router, types
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext

from database.mongo import MongoDB
from keyboards.callbacks import MenuCD
from keyboards.inline import back_to_main_kb, channels_list_kb, main_menu_kb

router = Router(name="start")

WELCOME_TEXT = (
    "<b>🤖 Auto Reaction Bot</b>\n\n"
    "Automatically react to every new post in your public or private Telegram channels "
    "with customizable emojis, modes, and probabilities.\n\n"
    "Use the menu below to get started:"
)

HELP_TEXT = (
    "<b>❓ Help &amp; Commands</b>\n\n"
    "<b>Channel Management</b>\n"
    "• /addchannel — Register a channel\n"
    "• /removechannel — Remove a channel\n"
    "• /channels — List your registered channels\n"
    "• /channelinfo — View channel settings\n"
    "• /enable — Enable auto-reactions\n"
    "• /disable — Disable auto-reactions\n\n"
    "<b>Reaction Management</b>\n"
    "• /setreaction — Set reaction emojis (e.g. <code>/setreaction 👍 ❤️ 🔥</code>)\n"
    "• /addreaction — Add emoji(s) to the list\n"
    "• /removereaction — Remove emoji(s) from the list\n"
    "• /listreactions — Show configured emojis\n"
    "• /random — Enable random reaction selection\n"
    "• /fixed — Enable fixed reaction selection\n"
    "• /resetreactions — Reset reaction settings to default\n\n"
    "<i>Tip: Add me as an administrator to your channel before registering it.</i>"
)

ABOUT_TEXT = (
    "<b>ℹ️ About Auto Reaction Bot</b>\n\n"
    "A lightweight, asynchronous Telegram Auto Reaction Bot built with "
    "<b>Aiogram 3</b> and <b>MongoDB Atlas</b>.\n\n"
    "• Supports public and private channels\n"
    "• Per-channel emoji lists, modes, and probability controls\n"
    "• Duplicate-safe post processing\n"
    "• Validates emojis against each channel's allowed reactions"
)


@router.message(CommandStart())
async def cmd_start(message: types.Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(WELCOME_TEXT, reply_markup=main_menu_kb())


@router.message(Command("help"))
async def cmd_help(message: types.Message) -> None:
    await message.answer(HELP_TEXT, reply_markup=back_to_main_kb())


@router.message(Command("about"))
async def cmd_about(message: types.Message) -> None:
    await message.answer(ABOUT_TEXT, reply_markup=back_to_main_kb())


@router.message(Command("cancel"))
async def cmd_cancel(message: types.Message, state: FSMContext) -> None:
    current = await state.get_state()
    if current is None:
        await message.answer("Nothing to cancel.", reply_markup=main_menu_kb())
        return
    await state.clear()
    await message.answer("Action cancelled.", reply_markup=main_menu_kb())


@router.callback_query(MenuCD.filter(F.action == "main"))
async def cb_main_menu(callback: types.CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    if callback.message:
        await callback.message.edit_text(WELCOME_TEXT, reply_markup=main_menu_kb())
    await callback.answer()


@router.callback_query(MenuCD.filter(F.action.in_({"my_channels", "reaction_settings"})))
async def cb_my_channels(
    callback: types.CallbackQuery, db: MongoDB, state: FSMContext
) -> None:
    await state.clear()
    channels = await db.get_user_channels(callback.from_user.id)
    if not channels:
        text = (
            "<b>📢 My Channels</b>\n\n"
            "You haven't registered any channels yet.\n"
            "Tap <b>➕ Add Channel</b> below to register your first channel."
        )
    else:
        text = (
            "<b>📢 My Channels</b>\n\n"
            "Select a channel to view or configure its reaction settings:"
        )
    if callback.message:
        await callback.message.edit_text(
            text, reply_markup=channels_list_kb(channels)
        )
    await callback.answer()


@router.callback_query(MenuCD.filter(F.action == "help"))
async def cb_help(callback: types.CallbackQuery) -> None:
    if callback.message:
        await callback.message.edit_text(HELP_TEXT, reply_markup=back_to_main_kb())
    await callback.answer()


@router.callback_query(MenuCD.filter(F.action == "about"))
async def cb_about(callback: types.CallbackQuery) -> None:
    if callback.message:
        await callback.message.edit_text(ABOUT_TEXT, reply_markup=back_to_main_kb())
    await callback.answer()


@router.callback_query(MenuCD.filter(F.action == "close"))
async def cb_close(callback: types.CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    if callback.message:
        await callback.message.delete()
    await callback.answer("Closed")
