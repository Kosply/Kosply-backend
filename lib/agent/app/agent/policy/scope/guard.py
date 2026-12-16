"""
@title Scope guard
@notice Deterministic pre-LLM checks plus the system-prompt helper.
@dev A message rejected here gets a canned reply and never reaches the model.
"""

from dataclasses import dataclass

from langchain_core.messages import SystemMessage

from ..personas import build_system_prompt
from .rules import (
    EMPTY_MESSAGE,
    INJECTION_PATTERNS,
    MAX_MESSAGE_LEN,
    REJECTION_MESSAGE,
    SYSTEM_PROMPT,
    TOO_LONG_MESSAGE,
)


@dataclass(frozen=True)
class Verdict:
    """
    @notice Pre-check outcome.
    @dev `reason` is "" when allowed, else "empty", "too_long" or "injection".
    """

    allowed: bool
    reason: str = ""


# @notice Message id of the scope system prompt.
# @dev Lets `ensure_system_prompt` see that the prompt is already there, so it
# @dev is added once per thread and survives compaction.
SCOPE_ID = "kosply-scope"


def reply_for(reason: str) -> str:
    """
    @notice User-facing text for a rejection reason.
    @param reason `Verdict.reason`.
    @return The canned bilingual reply; unknown reasons get the off-topic one.
    """
    return {
        "injection": REJECTION_MESSAGE,
        "too_long": TOO_LONG_MESSAGE,
        "empty": EMPTY_MESSAGE,
    }.get(reason, REJECTION_MESSAGE)


def check_user_message(text: str | None) -> Verdict:
    """
    @notice Rejects blanks, overlong input, and injection shapes. Everything
    @notice else passes.
    @dev Pure regex, no model call. Patterns live in `rules.py`.
    @param text The user's message.
    @return `Verdict(allowed, reason)`, checked in the order empty, too_long,
      injection.
    """
    if text is None or not str(text).strip():
        return Verdict(False, "empty")
    body = str(text)
    if len(body) > MAX_MESSAGE_LEN:
        return Verdict(False, "too_long")
    lowered = body.lower()
    for pattern in INJECTION_PATTERNS:
        if pattern.search(lowered):
            return Verdict(False, "injection")
    return Verdict(True, "")


def ensure_system_prompt(messages: list, role: str | None = "UNKNOWN") -> list:
    """
    @notice Prepends the Kosply scope + role persona once.
    @dev Id-tagged with `SCOPE_ID`, so it is not duplicated on later turns and
    @dev survives compaction.
    @param messages Messages about to be sent to the model.
    @param role "BUYER", "SELLER", or other (neutral persona).
    @return `messages` unchanged when the prompt is present, else a new list
      with the system prompt first.
    """
    if any(getattr(m, "id", "") == SCOPE_ID for m in messages):
        return messages
    return [SystemMessage(content=build_system_prompt(SYSTEM_PROMPT, role), id=SCOPE_ID), *messages]
