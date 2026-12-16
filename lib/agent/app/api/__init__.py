"""
@title HTTP layer
@notice One router aggregating the per-function sub-routers: health, chat
@notice and history.
@dev Chat and history routes require the internal key; health routes stay
@dev open for probes.
"""

from fastapi import APIRouter

from app.api.chat.routes import router as chat_router
from app.api.health.routes import router as health_router
from app.api.history.routes import router as history_router

# @notice The one router `app.main` mounts: health, chat, then history routes.
router = APIRouter()
router.include_router(health_router)
router.include_router(chat_router)
router.include_router(history_router)
