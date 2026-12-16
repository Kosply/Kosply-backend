"""
@title Seller contact tool
@notice Sensitive tool: opens the product chat and messages the seller as the
@notice buyer.
@dev It only runs after the user approves it (see `human_approval` in
@dev `graph.py` + POST /ai/chat/resume).
"""

from typing import Annotated

from langchain_core.tools import tool
from langgraph.prebuilt import InjectedState

from app.core.config import settings
from app.core.http import server_post
from app.core.errors import ToolError


# @notice Opens the product chat and sends `message` as the buyer.
# @dev The docstring below is the tool description the model reads: change it
# @dev as prompt text, not as code documentation.
# @dev Listed in `SENSITIVE_TOOLS`, so the graph pauses for approval first.
# @dev The buyer id comes from the graph state (`InjectedState`), never from the
# @dev model, so the model cannot write as another user.
# @param product_id Listing the buyer is asking about.
# @param message Chat text to send to the seller.
# @param state Injected graph state; supplies `user_id` as the buyer id.
# @return `str()` of the server's JSON response.
# @throws ToolError When the server call fails or answers with an error status.
@tool
def request_seller_contact(
    product_id: str,
    message: str,
    state: Annotated[dict, InjectedState()],
) -> str:
    """Open the product chat and send this message as the buyer.

    Requires user approval. The message is stored in the seller's chat room.
    """
    buyer_id = (state or {}).get("user_id", "")
    try:
        resp = server_post(
            "/api/internal/contact-requests",
            json={"productId": product_id, "buyerId": buyer_id, "message": message},
        )
        resp.raise_for_status()
    except Exception as exc:
        raise ToolError(f"contact request failed: {exc}") from exc
    return str(resp.json())
