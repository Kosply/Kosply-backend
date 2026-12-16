"""
@title History package
@notice Shared-table mirror of finished turns (`ai_conversations` / `ai_messages`).
"""

from .history_store import (
    append_message,
    ensure_conversation,
    load_history,
    sync_turn,
    to_db_role,
)

__all__ = ["append_message", "ensure_conversation", "load_history", "sync_turn", "to_db_role"]
