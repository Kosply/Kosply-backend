"""
@title Persistence-memory package
@notice Checkpointer, shared-table history mirror, and context compaction.
@dev The checkpointer holds the runnable graph state; the history mirror holds
@dev the app-level transcript the server and Flutter read.
"""

from .checkpoint import CloseSaver, create_saver, describe_saver
from .compaction import (
    SUMMARIZE_PROMPT,
    SUMMARY_ID,
    count_tokens,
    estimate_tokens,
    get_tokenizer,
    needs_compaction,
    summarize_history,
)
from .history import (
    append_message,
    ensure_conversation,
    load_history,
    sync_turn,
    to_db_role,
)

__all__ = [
    "CloseSaver",
    "SUMMARIZE_PROMPT",
    "SUMMARY_ID",
    "append_message",
    "count_tokens",
    "create_saver",
    "describe_saver",
    "ensure_conversation",
    "estimate_tokens",
    "get_tokenizer",
    "load_history",
    "needs_compaction",
    "summarize_history",
    "sync_turn",
    "to_db_role",
]
