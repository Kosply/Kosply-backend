"""
@title HTTP client for agent -> server calls
@notice Sends the agent's tool calls to the Express app's `/api/internal/*`
@notice routes with the internal key attached.
@dev Every one of those routes is behind `requireInternalKey`
@dev (lib/server/middlewares/internalKey.js), so a call without
@dev `x-internal-key` is a 401.
@dev This module exists because that header was missing from all six tool
@dev calls: `search_catalog`, `get_product_detail`, `get_user_role`,
@dev `read_conversation`, `send_chat_message` and `request_seller_contact` each
@dev returned 401 -> ToolError, which left the agent able to talk but unable to
@dev do anything at all. The key was loaded from the environment for inbound
@dev auth and then simply never used outbound.
"""

from typing import Any

import httpx

from app.core.config import settings

# @notice Seconds one agent -> server request may take before httpx gives up.
TIMEOUT_S = 10.0


def server_headers() -> dict[str, str]:
    """
    @notice Headers for any `/api/internal/*` call.
    @return `{"x-internal-key": <INTERNAL_API_KEY>}`.
    @throws RuntimeError If `INTERNAL_API_KEY` is unset. Failing here at the
      first tool call is deliberate: silently issuing unauthenticated requests
      would turn a misconfiguration into six identical, unexplained 401s.
    """
    key = (settings.internal_api_key or "").strip()
    if not key:
        raise RuntimeError(
            "INTERNAL_API_KEY is not set; the agent cannot call the server's "
            "internal API (every /api/internal/* route requires it)"
        )
    return {"x-internal-key": key}


def server_get(path: str, **kwargs: Any) -> httpx.Response:
    """
    @notice GET a server URL with the internal key attached.
    @param path Server path, e.g. `/api/internal/products/search`; it is
      appended to `KOSPLY_SERVER_URL`.
    @param kwargs Extra `httpx.get` arguments (`params`, ...).
    @return The raw response; callers decide when to `raise_for_status()`.
    @throws RuntimeError If `INTERNAL_API_KEY` is unset (see `server_headers`).
    """
    return httpx.get(
        f"{settings.kosply_server_url}{path}",
        headers=server_headers(),
        timeout=TIMEOUT_S,
        **kwargs,
    )


def server_post(path: str, **kwargs: Any) -> httpx.Response:
    """
    @notice POST to a server URL with the internal key attached.
    @param path Server path, appended to `KOSPLY_SERVER_URL`.
    @param kwargs Extra `httpx.post` arguments (`json`, ...).
    @return The raw response; callers decide when to `raise_for_status()`.
    @throws RuntimeError If `INTERNAL_API_KEY` is unset (see `server_headers`).
    """
    return httpx.post(
        f"{settings.kosply_server_url}{path}",
        headers=server_headers(),
        timeout=TIMEOUT_S,
        **kwargs,
    )
