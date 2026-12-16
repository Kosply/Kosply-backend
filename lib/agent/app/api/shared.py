"""
@title Shared route helpers
@notice Thread ownership, thread config, answer extraction, UI callbacks,
@notice approval interrupts and the approval wait.
@dev Used by the chat and history routes; the `_`-prefixed helpers are shared
@dev across route modules despite the prefix.
"""

import asyncio
import json
import time
from typing import Any

from app.core.errors import ApprovalRequired
from app.core.errors.errors import AgentError


class OwnershipCheckUnavailable(AgentError):
    """
    @notice The ownership check could not run (pool exhausted, DB down): HTTP 503.
    @dev The check fails closed instead of being skipped; see
    @dev `assert_thread_ownership`.
    """

    status_code = 503

    def __init__(self) -> None:
        """@notice Fixed message: never discloses infrastructure detail."""
        super().__init__("conversation ownership could not be verified")


class ConversationNotOwned(AgentError):
    """
    @notice The conversation exists but belongs to a different user (HTTP 404).
    @dev Reported as 404 rather than 403 so the response does not confirm that
    @dev the id exists.
    """

    status_code = 404

    def __init__(self) -> None:
        """@notice Fixed message: never discloses the real owner."""
        super().__init__("conversation not found")


async def assert_thread_ownership(app, conversation_id: str, user_id: str) -> None:
    """
    @notice Refuse to touch a thread owned by somebody else.
    @dev `thread_id` is the request body's `conversation_id` and was used with
    @dev no ownership check at all, so any caller could read another user's
    @dev transcript, inject turns into their thread, and — worst — satisfy the
    @dev human-approval interrupt on their behalf via `/ai/chat/resume`. The
    @dev interrupt *is* the consent gate, so that last one is a full
    @dev account-takeover primitive.
    @dev An unknown id is allowed: the turn creates it for this user. A known id
    @dev owned by someone else is refused.
    @dev Skipped when either id is empty, or when there is no ownership pool
    @dev (`app.state.db` is None); the server then stays the only authority.
    @param app The FastAPI app; `app.state.db` is the aiomysql pool.
    @param conversation_id Thread to check (`ai_conversations.id`).
    @param user_id The caller the server vouches for.
    @throws ConversationNotOwned When another user owns the thread (404).
    @throws OwnershipCheckUnavailable When the lookup itself fails (503, fail
      closed).
    """
    if not conversation_id or not user_id:
        return
    db = getattr(app.state, "db", None)
    if db is None:
        # No ownership pool: the *server* is the authority and it checks
        # ownership in Prisma before proxying (services/ai/ai.service.js), so
        # there is nothing to compare against here. The API is also unauthenticated
        # without INTERNAL_API_KEY, so this path is not publicly reachable.
        return
    try:
        # aiomysql's pool exposes `acquire()` (an async context manager).
        # The psycopg version exposed `connection()` and no `acquire()`; a
        # mismatch here raises AttributeError, which is caught by the bare
        # `except` below and turns into a 503 rather than a silent skip.
        async with db.acquire() as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    'SELECT `userId` FROM ai_conversations WHERE id = %s',
                    (conversation_id,),
                )
                row = await cur.fetchone()
    except Exception as exc:  # noqa: BLE001 - deliberately broad, see below
        # A pool timeout, a dropped connection or a missing table must NOT
        # silently skip the check: that turns the ownership guard into a
        # one-line bypass. Fail closed with a 503 and log loudly.
        print(f"[agent] ownership check failed, refusing: {exc!r}")
        raise OwnershipCheckUnavailable() from exc
    if row and row[0] and str(row[0]) != str(user_id):
        raise ConversationNotOwned()


def _thread(conversation_id: str, *, recursion_limit: int | None = None) -> dict:
    """
    @notice LangGraph config for one thread.
    @dev `thread_id` is the resume key (== ai_conversations.id).
    @dev `recursion_limit` bounds the ReAct loop. Without it the graph relied on
    @dev LangGraph's implicit default, and exceeding it raised
    @dev GraphRecursionError, which the route's catch-all turned into a 500
    @dev carrying the raw message.
    @param conversation_id Thread id.
    @param recursion_limit Loop bound; None or 0 keeps LangGraph's default.
    @return `{"configurable": {"thread_id": ...}}`, plus `recursion_limit` when
      given.
    """
    config: dict = {"configurable": {"thread_id": conversation_id}}
    if recursion_limit:
        config["recursion_limit"] = recursion_limit
    return config


def visible_text(content: Any) -> str:
    """
    @notice Text a student can read. Tool-call blocks are not part of the reply.
    @param content Message content: a string, or a list of strings and blocks.
    @return The string parts and `text` / `output_text` blocks joined; "" for
      any other content.
    """
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict) and block.get("type") in ("text", "output_text"):
                parts.append(str(block.get("text") or ""))
        return "".join(parts)
    return ""


def _final_answer(result: dict) -> str:
    """
    @notice Extract the last assistant text from an invoke result.
    @dev AI messages without visible text (a pure tool-call message) are
    @dev skipped.
    @param result Final state of a graph run.
    @return The text, or "" when no AI message has any.
    """
    for msg in reversed(result.get("messages", [])):
        if getattr(msg, "type", "") != "ai":
            continue
        text = visible_text(getattr(msg, "content", "")).strip()
        if text:
            return text
    return ""


def _extract_callbacks(result: dict) -> list:
    """
    @notice Collect screen actions Flutter should run after this turn.
    @dev `perform_callback` is the model's own request. Catalog and detail
    @dev tools also open the product they picked, so a search moves the screen
    @dev without a second tool call (`TurnNavigation`).
    @dev `perform_callback` payloads come first, in message order, then the
    @dev navigation move. A repeat of the same name and args is dropped.
    @param result Final state of a graph run.
    @return `{"callback", "args"}` dicts.
    """
    from app.agent.navigation import TurnNavigation

    callbacks = []
    seen = set()
    nav = TurnNavigation()

    def add(name: str, args: dict) -> None:
        """
        @notice Queue one callback unless it is unnamed or already queued.
        @param name Callback name.
        @param args Callback arguments.
        """
        key = (name, json.dumps(args, sort_keys=True, default=str))
        if not name or key in seen:
            return
        seen.add(key)
        callbacks.append({"callback": name, "args": args})

    for msg in result.get("messages", []):
        if getattr(msg, "type", "") != "tool":
            continue
        name = getattr(msg, "name", "")
        nav.note_message(name, getattr(msg, "content", ""))
        payload = {}
        content = getattr(msg, "content", "")
        if isinstance(content, str):
            try:
                payload = json.loads(content)
            except (ValueError, TypeError):
                payload = {}
        elif isinstance(content, dict):
            payload = content
        if name == "perform_callback" and isinstance(payload, dict) and payload.get("callback"):
            add(str(payload["callback"]), payload.get("args") or {})
    for item in nav.callbacks():
        add(item["callback"], item["args"])
    return callbacks


def _raise_if_interrupted(result: dict) -> None:
    """
    @notice Convert a paused graph into HTTP 409 for the approval UI.
    @param result Final state of a graph run.
    @throws ApprovalRequired When the run stopped at an interrupt; it carries
      the interrupt values.
    """
    if isinstance(result, dict) and result.get("__interrupt__"):
        payload = [getattr(i, "value", None) for i in result["__interrupt__"]]
        raise ApprovalRequired(payload)


def _pending_interrupts(snapshot) -> list:
    """
    @notice Pending approval payloads from a state snapshot (values + tasks).
    @dev Reads both `values["__interrupt__"]` and each task's `interrupts`.
    @param snapshot Result of `graph.aget_state`.
    @return Interrupt values; empty when nothing is pending.
    """
    found = []
    values = getattr(snapshot, "values", None) or {}
    if isinstance(values, dict):
        for item in values.get("__interrupt__", []) or []:
            found.append(getattr(item, "value", None))
    for task in getattr(snapshot, "tasks", None) or []:
        for item in getattr(task, "interrupts", None) or []:
            found.append(getattr(item, "value", None))
    return found


async def _wait_for_resolution(graph, conversation_id: str, timeout_s: float) -> dict:
    """
    @notice Block until the pending approval resolves or the timeout elapses.
    @dev Polls the thread state once a second and returns as soon as the
    @dev interrupt clears; there is no fixed wait. The budget is clamped to
    @dev 1..1500 seconds and `remainingS` reports what is left of it, for
    @dev chaining waits.
    @dev Once the interrupt clears it returns the newest AI text in the thread.
    @dev If the resumed run has not answered yet, that can be an earlier turn's
    @dev answer; it keeps polling only while the thread has no AI text at all.
    @param graph The compiled graph.
    @param conversation_id Thread whose approval is awaited.
    @param timeout_s Requested budget in seconds.
    @return `{"status", "answer", "remainingS"}` with status `noop` (nothing
      pending), `resolved` or `timeout`.
    """
    config = _thread(conversation_id)
    cap = min(max(timeout_s, 1.0), 1500.0)
    deadline = time.monotonic() + cap
    snapshot = await graph.aget_state(config)
    if not _pending_interrupts(snapshot):
        return {"status": "noop", "answer": "", "remainingS": int(cap)}
    answer = ""
    while True:
        await asyncio.sleep(1.0)
        snapshot = await graph.aget_state(config)
        remaining = max(0, int(deadline - time.monotonic()))
        if _pending_interrupts(snapshot):
            if time.monotonic() >= deadline:
                return {"status": "timeout", "answer": "", "remainingS": 0}
            continue
        messages = (getattr(snapshot, "values", None) or {}).get("messages", []) or []
        for msg in reversed(messages):
            if getattr(msg, "type", "") != "ai":
                continue
            text = visible_text(getattr(msg, "content", "")).strip()
            if text:
                answer = text
                break
        if answer or time.monotonic() >= deadline:
            status = "resolved" if answer else "timeout"
            return {"status": status, "answer": answer, "remainingS": remaining}
