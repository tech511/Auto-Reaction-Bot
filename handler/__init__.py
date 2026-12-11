"""Bot update handlers package."""

from aiogram import Dispatcher

from handlers.channels import router as channels_router
from handlers.reactions import router as reactions_router
from handlers.settings import router as settings_router
from handlers.start import router as start_router


def register_all_routers(dp: Dispatcher) -> None:
    """Register all feature routers in priority order."""
    dp.include_router(start_router)
    dp.include_router(channels_router)
    dp.include_router(settings_router)
    dp.include_router(reactions_router)
