"""
@title Scope policy package
@notice Prompt text, rules, and their enforcement.
@dev `rules.py` holds the constants and loads `system_prompt.md`; `guard.py`
@dev applies them before and around the model call.
"""

from .guard import SCOPE_ID, Verdict, check_user_message, ensure_system_prompt, reply_for
from .rules import (
    EMPTY_MESSAGE,
    INJECTION_PATTERNS,
    MAX_MESSAGE_LEN,
    REJECTION_MESSAGE,
    SYSTEM_PROMPT,
    TOO_LONG_MESSAGE,
)

__all__ = [
    "EMPTY_MESSAGE",
    "INJECTION_PATTERNS",
    "MAX_MESSAGE_LEN",
    "REJECTION_MESSAGE",
    "SCOPE_ID",
    "SYSTEM_PROMPT",
    "TOO_LONG_MESSAGE",
    "Verdict",
    "check_user_message",
    "ensure_system_prompt",
    "reply_for",
]
