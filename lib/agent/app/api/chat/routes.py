"""
@title Chat routes
@notice One chat turn as JSON (`/ai/chat`) or SSE (`/ai/chat/stream`), the
@notice approval resume (`/ai/chat/resume`) and the approval wait
@notice (`/ai/wait/{conversation_id}`).
@dev Both turn routes run the same gates before the model: thread ownership,
@dev `ui_state` size, then `precheck`. A rejected message gets a canned reply
@dev and no LLM call. Model runs are bounded by the in-flight semaphore plus
@dev queue/run timeouts (app.core.limits).
"""

import asyncio
import json

from fastapi import APIRouter, Depends, Request
from langgraph.types import Command
from sse_starlette.sse import EventSourceResponse

from app.agent.memory import sync_turn
from app.agent.policy import reply_for
from app.api.chat.turn import graph_input, listing_from_result, listing_mode_of, precheck
from app.api.shared import (
    _extract_callbacks,
    _final_answer,
    _raise_if_interrupted,
    _thread,
    _wait_for_resolution,
    assert_thread_ownership,
)
from app.core.config import settings
from app.core.errors import AgentError, ApprovalRequired, ModelError, ServerBusy
from app.core.limits import run_guarded, stream_guarded
from app.core.security import require_internal_key
from .schemas import ChatRequest, ChatResponse, ResumeRequest, WaitResponse
from .streaming import stream_chat_events

# @notice Router for every chat route.
# @dev Every route is behind the server's shared secret. The agent used to be
# @dev completely unauthenticated while published on 0.0.0.0:8000.
router = APIRouter(dependencies=[Depends(require_internal_key)])

# @notice Run budget of a JSON turn that carries photos, in seconds.
# @dev A photo card on this gateway can run past two minutes. The chatbot
# @dev budget stays at AI_MODEL_TIMEOUT_S. This one stays under the Node proxy
# @dev (180s) and the phone client (190s).
_LISTING_TIMEOUT_S = 170.0


def _run_timeout(req: ChatRequest) -> float:
    """
    @notice Budget for one JSON turn. Photo turns get the longer listing budget.
    @dev Any turn with `image_urls` counts, chat vision (`see_photos`) included;
    @dev it never gets less than AI_MODEL_TIMEOUT_S. The SSE route uses
    @dev AI_STREAM_TIMEOUT_S instead.
    @param req The validated turn.
    @return Seconds the model run may take.
    """
    if req.image_urls:
        return max(settings.model_timeout_s, _LISTING_TIMEOUT_S)
    return settings.model_timeout_s


@router.post("/ai/chat", response_model=ChatResponse, response_model_exclude_none=True)
async def chat(req: ChatRequest, request: Request) -> ChatResponse:
    """
    @notice One chat turn (non-streaming).
    @dev A message refused by `precheck` is answered with the canned
    @dev `reply_for` text and no LLM call. A refused or answered turn is
    @dev mirrored to the shared history tables (`sync_turn`); a turn that
    @dev pauses for approval is not, and `resume` later stores only its answer.
    @param req Validated turn from the server.
    @param request Incoming request; `request.app.state` holds the graph and
      the in-flight semaphore.
    @return The answer, the UI callbacks to run and, on the photo/price turn
      that produced it, the listing card.
    @throws ApprovalRequired 409 when a sensitive tool waits for approval.
    @throws ConversationNotOwned 404 when the thread belongs to another user.
    @throws OwnershipCheckUnavailable 503 when ownership cannot be verified.
    @throws ServerBusy 503 when no in-flight slot frees in time.
    @throws ModelTimeout 504 when the run exceeds `_run_timeout`.
    @throws ModelError 500 for any other failure of the graph run.
    @throws ValueError From `check_ui_state` on an oversized `ui_state`; no
      handler maps it, so it surfaces as a 500.
    """
    await assert_thread_ownership(request.app, req.conversation_id, req.user_id)
    req.check_ui_state()
    verdict = precheck(req)
    if verdict is not None:
        reply = reply_for(verdict.reason)
        await sync_turn(req.conversation_id, req.user_id, req.message, reply)
        return ChatResponse(conversation_id=req.conversation_id, answer=reply)
    graph = request.app.state.graph
    turn = graph_input(req)
    try:
        result = await run_guarded(
            request.app.state.inflight,
            lambda: graph.ainvoke(
                turn,
                _thread(req.conversation_id, recursion_limit=settings.recursion_limit),
            ),
            queue_timeout_s=settings.queue_timeout_s,
            run_timeout_s=_run_timeout(req),
        )
    except AgentError:
        raise
    except Exception as exc:
        raise ModelError(str(exc)) from exc
    _raise_if_interrupted(result)
    answer = _final_answer(result)
    await sync_turn(req.conversation_id, req.user_id, req.message, answer)
    return ChatResponse(
        conversation_id=req.conversation_id,
        answer=answer,
        callbacks=_extract_callbacks(result),
        listing=listing_from_result(listing_mode_of(req), result),
    )


@router.post("/ai/chat/stream")
async def chat_stream(req: ChatRequest, request: Request) -> EventSourceResponse:
    """
    @notice One chat turn as SSE (`token` / `thinking` / `callback` /
    @notice `interrupt` / `error` / `done`; see streaming.py).
    @dev Same gates as `/ai/chat`. A refused message is stored with its canned
    @dev reply and streamed as one `token` plus `done`, with no LLM call.
    @dev Only that refusal is mirrored (`sync_turn`): a streamed answer is not
    @dev written to the shared history tables.
    @dev The stream holds one in-flight slot until it ends and waits at most
    @dev AI_STREAM_TIMEOUT_S for each next event. When no slot frees within
    @dev AI_QUEUE_TIMEOUT_S, `stream_guarded` raises ServerBusy only after the
    @dev 200 response has started, so the client gets an empty stream, not a
    @dev 503.
    @param req Validated turn from the server.
    @param request Incoming request; `request.app.state` holds the graph and
      the in-flight semaphore.
    @return EventSourceResponse over the guarded event stream.
    @throws ConversationNotOwned 404 when the thread belongs to another user.
    @throws OwnershipCheckUnavailable 503 when ownership cannot be verified.
    @throws ValueError From `check_ui_state` on an oversized `ui_state`; no
      handler maps it, so it surfaces as a 500.
    """
    await assert_thread_ownership(request.app, req.conversation_id, req.user_id)
    req.check_ui_state()
    verdict = precheck(req)
    if verdict is not None:
        reply = reply_for(verdict.reason)
        await sync_turn(req.conversation_id, req.user_id, req.message, reply)

        async def _rejected():
            """
            @notice SSE refusal: a single explainer `token`, then `done`.
            @return Async iterator of the two SSE event dicts.
            """
            yield {"event": "token", "data": json.dumps({"text": reply})}
            yield {"event": "done", "data": json.dumps({"ok": True})}

        return EventSourceResponse(_rejected())
    graph = request.app.state.graph
    return EventSourceResponse(
        stream_guarded(
            request.app.state.inflight,
            stream_chat_events(
                graph,
                graph_input(req),
                conversation_id=req.conversation_id,
                recursion_limit=settings.recursion_limit,
            ),
            queue_timeout_s=settings.queue_timeout_s,
            run_timeout_s=settings.stream_timeout_s,
        )
    )


@router.post("/ai/chat/resume", response_model=ChatResponse)
async def resume(req: ResumeRequest, request: Request) -> ChatResponse:
    """
    @notice Answer a pending approval: approve runs the tool, reject cancels it.
    @dev Resumes the paused graph with `Command(resume="approve" | "reject")`
    @dev and mirrors the result as a turn with no user message (`sync_turn`).
    @dev The response carries no `listing`.
    @param req Conversation, user and the approve flag.
    @param request Incoming request; `request.app.state` holds the graph and
      the in-flight semaphore.
    @return The answer after the resume and the UI callbacks to run.
    @throws ApprovalRequired 409 when the resumed run pauses again.
    @throws ConversationNotOwned 404 when the thread belongs to another user.
    @throws OwnershipCheckUnavailable 503 when ownership cannot be verified.
    @throws ServerBusy 503 when no in-flight slot frees in time.
    @throws ModelTimeout 504 when the run exceeds AI_MODEL_TIMEOUT_S.
    @throws ModelError 500 for any other failure of the graph run.
    """
    await assert_thread_ownership(request.app, req.conversation_id, req.user_id)
    graph = request.app.state.graph
    try:
        result = await run_guarded(
            request.app.state.inflight,
            lambda: graph.ainvoke(
                Command(resume="approve" if req.approve else "reject"),
                _thread(req.conversation_id, recursion_limit=settings.recursion_limit),
            ),
            queue_timeout_s=settings.queue_timeout_s,
            run_timeout_s=settings.model_timeout_s,
        )
    except AgentError:
        raise
    except Exception as exc:
        raise ModelError(str(exc)) from exc
    _raise_if_interrupted(result)
    answer = _final_answer(result)
    await sync_turn(req.conversation_id, req.user_id, "", answer)
    return ChatResponse(
        conversation_id=req.conversation_id,
        answer=answer,
        callbacks=_extract_callbacks(result),
    )


@router.get("/ai/wait/{conversation_id}", response_model=WaitResponse)
async def wait_approval(
    conversation_id: str,
    request: Request,
    timeout: float = 60.0,
    user_id: str | None = None,
) -> WaitResponse:
    """
    @notice Wait for a pending user approval: resolves when it clears, else on
    @notice timeout.
    @dev Polls the thread state once a second and returns as soon as the
    @dev interrupt clears, with `remainingS` leftovers (see
    @dev `_wait_for_resolution`). `timeout` is clamped to 1..1500 seconds.
    @dev `noop` when nothing is pending. Long waits need background permission
    @dev on the phone.
    @dev Concurrent waits are capped by `app.state.waiters` (AI_MAX_WAITERS).
    @dev Without `user_id` the agent skips its own ownership check; the server
    @dev checks ownership before proxying.
    @param conversation_id Thread whose approval is awaited.
    @param request Incoming request; `request.app.state` holds the graph and
      the waiter semaphore.
    @param timeout Seconds to wait at most.
    @param user_id Caller; when given, thread ownership is checked first.
    @return `resolved`, `timeout` or `noop`, with the answer and `remainingS`.
    @throws ConversationNotOwned 404 when the thread belongs to another user.
    @throws OwnershipCheckUnavailable 503 when ownership cannot be verified.
    @throws ServerBusy 503 when no waiter slot frees within one second.
    """
    if user_id:
        await assert_thread_ownership(request.app, conversation_id, user_id)
    graph = request.app.state.graph
    waiters = getattr(request.app.state, "waiters", None)
    # Racy check-then-act: the old `locked()` peek could pass and then
    # `acquire()` blocked forever with no timeout and no disconnect escape.
    if waiters is not None:
        try:
            await asyncio.wait_for(waiters.acquire(), timeout=1.0)
        except asyncio.TimeoutError as exc:
            raise ServerBusy() from exc
    try:
        out = await _wait_for_resolution(graph, conversation_id, timeout)
    finally:
        if waiters is not None:
            waiters.release()
    return WaitResponse(conversation_id=conversation_id, **out)
