from __future__ import annotations

import logging
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject
from pymongo.errors import PyMongoError

from database.mongo import MongoDB

logger = logging.getLogger(__name__)


class UserRegistrationMiddleware(BaseMiddleware):
    """Registers interacting users in MongoDB and ensures user context is available."""

    def __init__(self, db: MongoDB) -> None:
        self.db = db

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user = None
        if isinstance(event, (Message, CallbackQuery)):
            user = event.from_user

        if user is not None and not user.is_bot:
            try:
                await self.db.upsert_user(
                    user_id=user.id,
                    username=user.username,
                    full_name=user.full_name,
                )
            except PyMongoError as exc:
                logger.warning(
                    "Failed to upsert user %s: %s", user.id, exc.__class__.__name__
                )

        return await handler(event, data)
