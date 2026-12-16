"""
@title History endpoint schemas
@notice Stored session messages for resume rendering.
"""

from pydantic import BaseModel


class HistoryMessage(BaseModel):
    """
    @notice One stored message (for resume rendering in Flutter).
    @dev `role` is a LangChain message type: "human" or "ai" ("unknown" for a
    @dev stored role the agent does not recognise).
    """

    role: str
    content: str


class HistoryResponse(BaseModel):
    """@notice Full stored history of a session, oldest message first."""

    conversation_id: str
    messages: list[HistoryMessage]
