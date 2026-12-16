"""
@title Inbound authentication
@notice Guards the agent's own API surface with the server's shared secret.
@dev The agent had no authentication of any kind while running on
@dev `0.0.0.0:8000`, so anyone who could reach the port could spend the LLM
@dev key, read any conversation out of the checkpointer, and — via
@dev `/ai/chat/resume` — supply the approval for a sensitive tool in someone
@dev else's thread.
@dev The server is the only legitimate client and presents a shared secret
@dev (`x-internal-key`). This module enforces it in constant time and **fails
@dev closed**: an unset `INTERNAL_API_KEY` refuses every request rather than
@dev meaning "no key needed".
"""

import hmac

from fastapi import Header

from app.core.config import settings
from app.core.errors.errors import AgentError


class InternalKeyRequired(AgentError):
    """@notice Raised when the shared internal key is missing or wrong (HTTP 401)."""

    status_code = 401

    def __init__(self, message: str = "internal service key required") -> None:
        """
        @notice Fixed default message; it never reveals whether the key exists
        @notice on this side.
        @dev `check_internal_key` does pass a "not configured" message when the
        @dev agent has no key of its own, which does reveal that.
        @param message Text echoed in the 401 response.
        """
        super().__init__(message)


def check_internal_key(value: str | None) -> None:
    """
    @notice Verify the shared secret in constant time, failing closed.
    @param value The `x-internal-key` header value.
    @throws InternalKeyRequired When the agent has no key configured, or the
      value is missing or wrong (401).
    """
    expected = settings.internal_api_key
    if not expected:
        # Fail closed: a missing key must never degrade to "open".
        raise InternalKeyRequired("INTERNAL_API_KEY is not configured on the agent")
    if not value or not hmac.compare_digest(
        str(value).encode(), str(expected).encode()
    ):
        raise InternalKeyRequired()


def require_internal_key(x_internal_key: str | None = Header(default=None)) -> None:
    """
    @notice FastAPI dependency wrapper around `check_internal_key`.
    @param x_internal_key The `x-internal-key` request header.
    @throws InternalKeyRequired See `check_internal_key`.
    """
    check_internal_key(x_internal_key)
