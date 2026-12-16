"""
@title History routes
@notice Stored session reads: shared history tables first, checkpointer
@notice fallback.
@dev System and tool messages are never returned.
"""

from fastapi import APIRouter, Depends, Request

from app.agent.memory import load_history
from app.api.shared import _thread, assert_thread_ownership, visible_text
from app.core.security import require_internal_key
from .schemas import HistoryMessage, HistoryResponse

# @notice Router for the history route.
# @dev This route returns a full transcript, so it requires the server's key.
router = APIRouter(dependencies=[Depends(require_internal_key)])

# @notice Roles never returned to the client.
# @dev The system prompt is the agent's whole policy and tool contract. The
# @dev compaction summary is model-generated from untrusted content and was
# @dev being persisted as a SystemMessage, i.e. promoted above user trust
# @dev inside the graph. Tool results are internal payloads, not conversation.
_HIDDEN_ROLES = {"system", "tool"}


@router.get("/ai/history/{conversation_id}", response_model=HistoryResponse)
async def history(
    conversation_id: str,
    request: Request,
    user_id: str | None = None,
) -> HistoryResponse:
    """
    @notice Stored messages of a session: shared tables first, checkpointer
    @notice fallback.
    @dev Any stored row wins: the checkpointer is read only when the tables
    @dev hold nothing for the thread (or the database is off). Streamed
    @dev answers are not mirrored into the tables (see `chat_stream`), so a
    @dev thread with stored rows can miss its streamed turns.
    @dev Roles are LangChain message types ("human", "ai"); messages without
    @dev visible text are skipped in the fallback.
    @param conversation_id Thread to read.
    @param request Incoming request; `request.app.state.graph` serves the
      fallback.
    @param user_id Caller; when given, thread ownership is checked first.
    @return The visible messages, oldest first.
    @throws ConversationNotOwned 404 when the thread belongs to another user.
    @throws OwnershipCheckUnavailable 503 when ownership cannot be verified.
    """
    if user_id:
        await assert_thread_ownership(request.app, conversation_id, user_id)
    stored_rows = await load_history(conversation_id)
    if stored_rows:
        return HistoryResponse(
            conversation_id=conversation_id,
            messages=[
                HistoryMessage(**row)
                for row in stored_rows
                if str(row.get("role", "")).lower() not in _HIDDEN_ROLES
            ],
        )
    graph = request.app.state.graph
    snapshot = await graph.aget_state(_thread(conversation_id))
    stored = snapshot.values.get("messages", []) or []
    messages = []
    for item in stored:
        role = getattr(item, "type", "")
        if role in _HIDDEN_ROLES:
            continue
        text = visible_text(getattr(item, "content", "")).strip()
        if not text:
            continue
        messages.append(HistoryMessage(role=role or "unknown", content=text))
    return HistoryResponse(conversation_id=conversation_id, messages=messages)
