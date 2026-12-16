"""
@title Role tools
@notice Lets the model verify who it is talking to (BUYER / SELLER / ADMIN).
@dev Basic lookup over the server's internal HTTP API; the agent never reads
@dev the database itself.
"""

from langchain_core.tools import tool

from app.core.config import settings
from app.core.http import server_get
from app.core.errors import ToolError


# @notice Looks up a user's role by their id.
# @dev The docstring below is the tool description the model reads: change it
# @dev as prompt text, not as code documentation.
# @dev A response without a dict `item` (or without `role`) yields "UNKNOWN"
# @dev rather than an error.
# @param user_id Kosply user id.
# @return The upper-cased role, e.g. "BUYER", or "UNKNOWN".
# @throws ToolError When the server call fails or answers with an error status.
@tool
def get_user_role(user_id: str) -> str:
    """Look up a user's role (BUYER / SELLER / ADMIN) by their id."""
    try:
        resp = server_get(f"/api/internal/users/{user_id}")
        resp.raise_for_status()
    except Exception as exc:
        raise ToolError(f"user lookup failed: {exc}") from exc
    data = resp.json() if isinstance(resp.json(), dict) else {}
    item = data.get("item", {}) if isinstance(data.get("item"), dict) else {}
    return str(item.get("role", "UNKNOWN")).upper()
