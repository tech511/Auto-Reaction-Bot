from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Optional

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from pymongo import ASCENDING
from pymongo.errors import DuplicateKeyError, PyMongoError

logger = logging.getLogger(__name__)


class MongoDB:
    """Asynchronous MongoDB Atlas client and repository wrapper."""

    def __init__(self, mongo_url: str, db_name: str) -> None:
        self._mongo_url = mongo_url
        self._db_name = db_name
        self._client: Optional[AsyncIOMotorClient] = None
        self._db: Optional[AsyncIOMotorDatabase] = None

    @property
    def db(self) -> AsyncIOMotorDatabase:
        if self._db is None:
            raise RuntimeError("MongoDB connection has not been initialized.")
        return self._db

    async def connect(self) -> None:
        """Connect to MongoDB Atlas, verify connectivity, and ensure indexes."""
        try:
            self._client = AsyncIOMotorClient(
                self._mongo_url,
                serverSelectionTimeoutMS=8000,
                connectTimeoutMS=8000,
                socketTimeoutMS=15000,
                maxPoolSize=10,
                minPoolSize=1,
            )
            self._db = self._client[self._db_name]
            await self._client.admin.command("ping")
            await self.ensure_indexes()
            logger.info("Connected to MongoDB database '%s'.", self._db_name)
        except PyMongoError as exc:
            logger.error("Failed to connect to MongoDB: %s", exc.__class__.__name__)
            raise

    async def ensure_indexes(self) -> None:
        """Create required unique and lookup indexes on all collections."""
        await self.db.users.create_index([("user_id", ASCENDING)], unique=True)

        await self.db.channels.create_index([("channel_id", ASCENDING)], unique=True)
        await self.db.channels.create_index([("owner_id", ASCENDING)])

        await self.db.processed_posts.create_index(
            [("channel_id", ASCENDING), ("message_id", ASCENDING)],
            unique=True,
        )
        await self.db.processed_posts.create_index([("processed_at", ASCENDING)])

    async def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None
            self._db = None
            logger.info("Closed MongoDB connection.")

    # ------------------------------------------------------------------
    # Users collection
    # ------------------------------------------------------------------
    async def upsert_user(
        self,
        user_id: int,
        username: Optional[str] = None,
        full_name: Optional[str] = None,
    ) -> None:
        now = datetime.now(timezone.utc)
        await self.db.users.update_one(
            {"user_id": user_id},
            {
                "$set": {
                    "username": username,
                    "full_name": full_name,
                    "last_seen_at": now,
                },
                "$setOnInsert": {
                    "user_id": user_id,
                    "registered_at": now,
                    "registered_channels": [],
                },
            },
            upsert=True,
        )

    async def get_user(self, user_id: int) -> Optional[dict[str, Any]]:
        return await self.db.users.find_one({"user_id": user_id})

    async def add_user_channel(self, user_id: int, channel_id: int) -> None:
        await self.db.users.update_one(
            {"user_id": user_id},
            {"$addToSet": {"registered_channels": channel_id}},
        )

    async def remove_user_channel(self, user_id: int, channel_id: int) -> None:
        await self.db.users.update_one(
            {"user_id": user_id},
            {"$pull": {"registered_channels": channel_id}},
        )

    # ------------------------------------------------------------------
    # Channels collection
    # ------------------------------------------------------------------
    async def register_channel(
        self,
        channel_id: int,
        channel_title: str,
        channel_username: Optional[str],
        owner_id: int,
        reaction_emojis: list[str],
        reaction_mode: str = "random",
        reaction_probability: int = 100,
        reactions_per_post: int = 1,
        enabled: bool = True,
    ) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        doc = {
            "channel_id": channel_id,
            "channel_title": channel_title,
            "channel_username": channel_username,
            "owner_id": owner_id,
            "reaction_emojis": reaction_emojis,
            "reaction_mode": reaction_mode,
            "reaction_probability": reaction_probability,
            "reactions_per_post": reactions_per_post,
            "enabled": enabled,
            "registered_at": now,
            "updated_at": now,
        }
        await self.db.channels.update_one(
            {"channel_id": channel_id},
            {
                "$set": {
                    "channel_title": channel_title,
                    "channel_username": channel_username,
                    "owner_id": owner_id,
                    "enabled": enabled,
                    "updated_at": now,
                },
                "$setOnInsert": {
                    "channel_id": channel_id,
                    "reaction_emojis": reaction_emojis,
                    "reaction_mode": reaction_mode,
                    "reaction_probability": reaction_probability,
                    "reactions_per_post": reactions_per_post,
                    "registered_at": now,
                },
            },
            upsert=True,
        )
        await self.add_user_channel(owner_id, channel_id)
        saved = await self.get_channel(channel_id)
        return saved or doc

    async def get_channel(self, channel_id: int) -> Optional[dict[str, Any]]:
        return await self.db.channels.find_one({"channel_id": channel_id})

    async def get_channel_by_username(self, username: str) -> Optional[dict[str, Any]]:
        clean = username.lstrip("@")
        return await self.db.channels.find_one(
            {"channel_username": {"$regex": f"^{clean}$", "$options": "i"}}
        )

    async def get_user_channels(self, owner_id: int) -> list[dict[str, Any]]:
        cursor = self.db.channels.find({"owner_id": owner_id}).sort("registered_at", ASCENDING)
        return await cursor.to_list(length=200)

    async def update_channel(
        self, channel_id: int, updates: dict[str, Any]
    ) -> Optional[dict[str, Any]]:
        updates = {**updates, "updated_at": datetime.now(timezone.utc)}
        await self.db.channels.update_one(
            {"channel_id": channel_id},
            {"$set": updates},
        )
        return await self.get_channel(channel_id)

    async def delete_channel(self, channel_id: int) -> bool:
        channel = await self.get_channel(channel_id)
        if not channel:
            return False
        result = await self.db.channels.delete_one({"channel_id": channel_id})
        owner_id = channel.get("owner_id")
        if owner_id is not None:
            await self.remove_user_channel(owner_id, channel_id)
        return result.deleted_count > 0

    # ------------------------------------------------------------------
    # Processed posts collection
    # ------------------------------------------------------------------
    async def try_claim_post(self, channel_id: int, message_id: int) -> bool:
        """Atomically claim a channel post for reaction processing.

        Returns True if claimed, False if the post was already processed/claimed.
        """
        now = datetime.now(timezone.utc)
        try:
            await self.db.processed_posts.insert_one(
                {
                    "channel_id": channel_id,
                    "message_id": message_id,
                    "status": "processing",
                    "emojis_sent": [],
                    "error": None,
                    "processed_at": now,
                }
            )
            return True
        except DuplicateKeyError:
            return False

    async def update_post_status(
        self,
        channel_id: int,
        message_id: int,
        status: str,
        emojis_sent: Optional[list[str]] = None,
        error: Optional[str] = None,
    ) -> None:
        await self.db.processed_posts.update_one(
            {"channel_id": channel_id, "message_id": message_id},
            {
                "$set": {
                    "status": status,
                    "emojis_sent": emojis_sent or [],
                    "error": error,
                    "processed_at": datetime.now(timezone.utc),
                }
            },
        )
