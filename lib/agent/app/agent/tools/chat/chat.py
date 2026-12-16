"""
@title Negotiation tools
@notice Read the COD chat history and send a message as the user (approved
@notice only).
@dev Flow: catalog detail -> read -> click chat -> AI negotiates. The model
@dev reads the room, drafts/offers in its answer, and — after human approval —
@dev sends via `send_chat_message` (sender comes from graph state, never
@dev invented).
"""

from typing import Annotated

from langchain_core.tools import tool
from langgraph.prebuilt import InjectedState

from app.core.errors import ToolError
from app.core.http import server_get, server_post


def _session_user(state: dict | None) -> str:
    """
    @notice The authenticated user from graph state (never from the model's text).
    @param state Graph state injected into the tool; may be None.
    @return The stripped `user_id`, or "" when there is none.
    """
    return ((state or {}).get("user_id") or "").strip()


# @notice Reads a COD chat's messages, oldest first, so the model negotiates
# @notice with context.
# @dev The docstring below is the tool description the model reads: change it
# @dev as prompt text, not as code documentation.
# @dev The server's membership gate needs the session user as `userId`, so a
# @dev turn without one gets a plain-text refusal instead of a server call.
# @param conversation_id Chat room id.
# @param state Injected graph state; supplies `user_id`.
# @return `str()` of the server's JSON response, or a refusal sentence when no
#   user is in session.
# @throws ToolError When the server call fails or answers with an error status.
@tool
def read_conversation(conversation_id: str,
                      state: Annotated[dict, InjectedState()] = None) -> str:
    """Read COD chat history (oldest first) to negotiate with context."""
    # The server's membership gate requires `userId` as a query param
    # (internal.controller.js), so without this the call was a 400 even with a
    # valid key and the negotiator could never read the room it negotiates in.
    sender = _session_user(state)
    if not sender:
        return "No user in session — cannot read the conversation."
    try:
        resp = server_get(
            f"/api/internal/conversations/{conversation_id}/messages",
            params={"userId": sender},
        )
        resp.raise_for_status()
    except Exception as exc:
        raise ToolError(f"conversation read failed: {exc}") from exc
    return str(resp.json())


# @notice Sends a COD chat message as the session user.
# @dev The docstring below is the tool description the model reads: change it
# @dev as prompt text, not as code documentation.
# @dev Listed in `SENSITIVE_TOOLS`, so it runs only after human approval.
# @dev The sender comes from the graph state, never from the model.
# @param conversation_id Chat room id.
# @param text Message body; stripped, and refused when empty.
# @param state Injected graph state; supplies `user_id` as `senderId`.
# @return `str()` of the server's JSON response, or a sentence telling the model
#   why nothing was sent (empty text, no user in session).
# @throws ToolError When the server call fails or answers with an error status.
@tool
def send_chat_message(conversation_id: str, text: str,
                      state: Annotated[dict, InjectedState()] = None) -> str:
    """Send a COD chat message as the user. Requires human approval."""
    body = (text or "").strip()
    if not body:
        return "Empty message — tell the user to provide the offer text first."
    sender = _session_user(state)
    if not sender:
        return "No user in session — cannot send."
    try:
        resp = server_post(
            f"/api/internal/conversations/{conversation_id}/messages",
            json={"senderId": sender, "message": {"text": body}},
        )
        resp.raise_for_status()
    except Exception as exc:
        raise ToolError(f"chat send failed: {exc}") from exc
    return str(resp.json())