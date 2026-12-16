"""
@title SSE streaming helpers
@notice Turns one graph run into SSE events: answer tokens, thinking, UI
@notice callbacks, approval pauses and one terminal `done`.
@dev Events emitted:
@dev - `token`     — one LLM answer chunk (`{"text": ...}`).
@dev - `thinking`  — one reasoning-model thinking chunk (`{"text": ...}`), kept
@dev   separate so Flutter can render it collapsed/hidden.
@dev - `callback`  — one UI action payload (`{"callback": ..., "args": {...}}`)
@dev   for Flutter to execute immediately.
@dev - `interrupt` — graph paused for approval (`{"pending": [...]}`); the
@dev   client must call POST /ai/chat/resume. The stream ends right after this
@dev   event with `done` `{"ok": true, "awaitingApproval": true}`.
@dev - `error`     — the run failed (`{"message": "stream failed"}`); a `done`
@dev   `{"ok": false}` follows.
@dev - `done`      — turn finished (`{"ok": true}`, plus `listing` when a photo
@dev   turn produced a card).
"""

import asyncio

import json
from collections.abc import AsyncIterator
from typing import Any

from app.agent.navigation import TurnNavigation




def _payload(data: Any) -> str:
    """
    @notice Pre-serialize SSE data (safe across sse-starlette versions).
    @param data The payload; values JSON cannot encode are stringified.
    @return The JSON text.
    """
    return json.dumps(data, default=str)


# @notice Content-block types that carry model thinking rather than answer text.
_THINKING_BLOCK_TYPES = frozenset({"reasoning", "thinking", "redacted_thinking"})


def _split_block(block: Any) -> tuple:
    """
    @notice Split one content block into (thinking_text, answer_text).
    @dev A `non_standard` block is unwrapped into its `value`. Other block
    @dev types (tool calls, images, ...) yield nothing.
    @param block One entry of a message's `content_blocks`.
    @return `(thinking, answer)`; either may be "".
    """
    if not isinstance(block, dict):
        return "", ""
    if block.get("type") == "non_standard":
        inner = block.get("value")
        return _split_block(inner) if isinstance(inner, dict) else ("", "")
    if block.get("type") in _THINKING_BLOCK_TYPES:
        text = block.get("thinking") or block.get("reasoning") or block.get("text") or ""
        return text, ""
    if block.get("type") == "text":
        return "", block.get("text") or ""
    return "", ""


# @notice Message types that never stream into the reply.
# @dev Tool results, the system prompt, and the user's own turn are not the
# @dev reply. Callbacks already travel on their own SSE event.
_HIDDEN_MESSAGE_TYPES = frozenset({"tool", "system", "human", "function"})


def answer_parts(chunk: Any) -> tuple | None:
    """
    @notice Visible thinking and answer for one streamed message.
    @param chunk One message (chunk) from the `messages` stream mode.
    @return `(thinking, answer)`, or None when the message must not appear in
      the conversation (a tool, system, human or function message).
    """
    if getattr(chunk, "type", "") in _HIDDEN_MESSAGE_TYPES:
        return None
    return split_thinking(chunk)


def split_thinking(chunk: Any) -> tuple:
    """
    @notice Split a message chunk into (thinking_text, answer_text).
    @dev Newer reasoning models stream thinking separately from the answer.
    @dev langchain-core normalizes provider shapes into `content_blocks`
    @dev (reasoning/thinking vs text blocks); OpenAI-compatible endpoints also
    @dev surface `reasoning_content` in `additional_kwargs`, which is added
    @dev unless the blocks already carried that text.
    @dev Without `content_blocks`, a string `content` (or the strings inside a
    @dev list `content`) is the answer.
    @param chunk A message or message chunk.
    @return `(thinking, answer)`; either may be "".
    """
    thinking, answer = [], []
    blocks = getattr(chunk, "content_blocks", None) or []
    if blocks:
        for block in blocks:
            think_part, answer_part = _split_block(block)
            if think_part:
                thinking.append(think_part)
            if answer_part:
                answer.append(answer_part)
    else:
        content = getattr(chunk, "content", "")
        if isinstance(content, str):
            if content:
                answer.append(content)
        elif isinstance(content, list):
            answer.extend(p for p in content if isinstance(p, str) and p)
    extra = getattr(chunk, "additional_kwargs", None) or {}
    if extra.get("reasoning_content") and extra["reasoning_content"] not in "".join(thinking):
        thinking.append(extra["reasoning_content"])
    return "".join(thinking), "".join(answer)


async def stream_chat_events(
    graph: Any, turn: dict, *, conversation_id: str,
    recursion_limit: int = 40,
) -> AsyncIterator[dict]:
    """
    @notice Yield SSE-ready dicts for EventSourceResponse.
    @dev Every stream now ends with exactly one terminal event. Previously a
    @dev failure after the first token propagated out of the generator,
    @dev sse-starlette tore the connection down, and the client — which had
    @dev already seen HTTP 200 and some tokens — could not tell "finished" from
    @dev "crashed", so it waited forever.
    @dev `perform_callback` results are forwarded as their updates arrive.
    @dev `TurnNavigation`'s screen move is sent at the end, or before the
    @dev `interrupt` when the run pauses; `fresh` keeps it from repeating.
    @param graph The compiled graph.
    @param turn State delta from `turn.graph_input`.
    @param conversation_id Thread id (the checkpointer key).
    @param recursion_limit Bound on the ReAct loop for this run.
    @return Async iterator of `{"event": ..., "data": <json>}` dicts.
    @throws asyncio.CancelledError Re-raised when the client disconnects,
      after the upstream run has been closed.
    """
    config = {
        "configurable": {"thread_id": conversation_id},
        # The ReAct loop was bounded only by LangGraph's implicit default, and
        # a GraphRecursionError surfaced as a 500 with the raw message.
        "recursion_limit": recursion_limit,
    }
    nav = TurnNavigation()
    sent = set()

    def fresh(callbacks: list) -> list:
        """
        @notice Drop screen moves this stream already emitted.
        @param callbacks Navigation callbacks about to be sent.
        @return The ones not sent yet; they are marked as sent.
        """
        kept = []
        for item in callbacks:
            key = (item.get("callback"), json.dumps(item.get("args") or {}, sort_keys=True))
            if key in sent:
                continue
            sent.add(key)
            kept.append(item)
        return kept

    agen = graph.astream(
        turn,
        config,
        stream_mode=["messages", "updates"],
    )
    listing = None
    try:
        async for mode, chunk in agen:
            if mode == "messages":
                token, _meta = chunk
                parts = answer_parts(token)
                if parts is None:
                    continue
                thinking, text = parts
                if thinking:
                    yield {"event": "thinking", "data": _payload({"text": thinking})}
                if text:
                    yield {"event": "token", "data": _payload({"text": text})}
            elif mode == "updates" and isinstance(chunk, dict):
                if "__interrupt__" in chunk:
                    pending = [getattr(i, "value", None) for i in chunk["__interrupt__"]]
                    # Open the product and the chat before the preview is asked.
                    # The message itself stays unsent until resume(approve).
                    for callback in fresh(nav.callbacks(pending)):
                        yield {"event": "callback", "data": _payload(callback)}
                    yield {"event": "interrupt", "data": _payload({"pending": pending})}
                    # The approval is a terminal state for this request, not a
                    # failure: `interrupt` already told the client what to do.
                    yield {"event": "done", "data": _payload({"ok": True, "awaitingApproval": True})}
                    return
                nav.note_updates(chunk)
                for callback in _updates_callbacks(chunk):
                    yield {"event": "callback", "data": _payload(callback)}
                for update in chunk.values():
                    if isinstance(update, dict) and isinstance(update.get("listing_card"), dict):
                        listing = update["listing_card"]
    except asyncio.CancelledError:
        # Client went away mid-stream. Close the upstream generator explicitly
        # so the graph run stops and its in-flight slot is released; relying on
        # GC leaked permits and kept orphaned runs (and their LLM spend) alive.
        await _safe_aclose(agen)
        raise
    except Exception:
        # Always tell the client why the stream ended.
        yield {"event": "error", "data": _payload({"message": "stream failed"})}
        yield {"event": "done", "data": _payload({"ok": False})}
        return
    finally:
        # If this raises, the terminal `done` below never runs and the client
        # hangs on a truncated stream - the exact failure this module exists to
        # prevent. Cleanup must never be able to eat the terminal event.
        await _safe_aclose(agen)
    for callback in fresh(nav.callbacks()):
        yield {"event": "callback", "data": _payload(callback)}
    done = {"ok": True}
    if listing:
        done["listing"] = listing
    yield {"event": "done", "data": _payload(done)}


async def _safe_aclose(agen) -> None:
    """
    @notice Close an async generator, swallowing cleanup errors.
    @dev A cleanup error is printed, never raised, so it cannot mask the
    @dev stream's result or eat its terminal event.
    @param agen The generator; anything without `aclose` is left alone.
    """
    aclose = getattr(agen, "aclose", None)
    if aclose is None:
        return
    try:
        await aclose()
    except Exception as exc:  # noqa: BLE001 - cleanup must not mask the result
        print(f"[agent] stream cleanup error: {exc!r}")


def _updates_callbacks(chunk: dict) -> list:
    """
    @notice Collect perform_callback payloads from a stream update chunk.
    @param chunk One `updates` chunk: node name -> state update.
    @return `{"callback", "args"}` dicts in message order. Tool results that
      are not JSON objects with a `callback` are skipped.
    """
    found = []
    for update in chunk.values():
        messages = update.get("messages", []) if isinstance(update, dict) else []
        for msg in messages:
            if getattr(msg, "type", "") != "tool" or getattr(msg, "name", "") != "perform_callback":
                continue
            try:
                payload = json.loads(msg.content) if isinstance(msg.content, str) else {}
            except (ValueError, TypeError):
                continue
            if isinstance(payload, dict) and payload.get("callback"):
                found.append({"callback": payload["callback"], "args": payload.get("args", {})})
    return found
