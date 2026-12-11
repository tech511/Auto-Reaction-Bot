from __future__ import annotations

import asyncio
import logging
import sys
from contextlib import suppress

from aiohttp import web
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand

from config import Settings, load_settings
from database.mongo import MongoDB
from handlers import register_all_routers
from middlewares.auth import UserRegistrationMiddleware
from services.channel_manager import ChannelManager
from services.reaction_engine import ReactionEngine


def setup_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level, logging.INFO),
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        stream=sys.stdout,
    )
    logging.getLogger("aiohttp.access").setLevel(logging.WARNING)


async def health_handler(_request: web.Request) -> web.Response:
    return web.json_response({"status": "ok", "service": "auto_reaction_bot"})


async def start_health_server(port: int) -> web.AppRunner:
    app = web.Application()
    app.router.add_get("/", health_handler)
    app.router.add_get("/health", health_handler)

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, host="0.0.0.0", port=port)
    await site.start()
    logging.getLogger(__name__).info("Health-check server listening on port %s.", port)
    return runner


async def set_bot_commands(bot: Bot) -> None:
    commands = [
        BotCommand(command="start", description="Open main menu"),
        BotCommand(command="addchannel", description="Register a channel"),
        BotCommand(command="channels", description="List registered channels"),
        BotCommand(command="channelinfo", description="View channel configuration"),
        BotCommand(command="enable", description="Enable auto-reactions"),
        BotCommand(command="disable", description="Disable auto-reactions"),
        BotCommand(command="setreaction", description="Set reaction emojis"),
        BotCommand(command="addreaction", description="Add reaction emoji(s)"),
        BotCommand(command="removereaction", description="Remove reaction emoji(s)"),
        BotCommand(command="listreactions", description="List configured emojis"),
        BotCommand(command="random", description="Set random reaction mode"),
        BotCommand(command="fixed", description="Set fixed reaction mode"),
        BotCommand(command="resetreactions", description="Reset reaction settings"),
        BotCommand(command="removechannel", description="Remove a registered channel"),
        BotCommand(command="help", description="Show help"),
        BotCommand(command="about", description="About this bot"),
    ]
    try:
        await bot.set_my_commands(commands)
    except TelegramAPIError as exc:
        logging.getLogger(__name__).warning("Failed to set bot commands: %s", exc)


async def main() -> None:
    settings: Settings = load_settings()
    setup_logging(settings.log_level)
    logger = logging.getLogger(__name__)

    db = MongoDB(mongo_url=settings.mongo_url, db_name=settings.db_name)
    await db.connect()

    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())

    channel_manager = ChannelManager(bot=bot, db=db, settings=settings)
    reaction_engine = ReactionEngine(
        bot=bot, db=db, channel_manager=channel_manager
    )

    auth_middleware = UserRegistrationMiddleware(db=db)
    dp.message.middleware(auth_middleware)
    dp.callback_query.middleware(auth_middleware)

    register_all_routers(dp)

    health_runner = await start_health_server(settings.port)
    await set_bot_commands(bot)

    logger.info("Starting Telegram Auto Reaction Bot polling...")
    try:
        await dp.start_polling(
            bot,
            allowed_updates=dp.resolve_used_update_types(),
            db=db,
            settings=settings,
            channel_manager=channel_manager,
            reaction_engine=reaction_engine,
        )
    finally:
        logger.info("Shutting down Auto Reaction Bot...")
        with suppress(Exception):
            await health_runner.cleanup()
        with suppress(Exception):
            await db.close()
        with suppress(Exception):
            await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        pass
