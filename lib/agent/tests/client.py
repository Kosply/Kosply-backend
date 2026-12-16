"""
@title Test HTTP client factory
@notice Shared HTTP client factory for the agent test-suite.
@dev Every `/ai/*` route now requires the server's shared `x-internal-key`.
@dev Tests previously called the routes with no credential at all, which is
@dev exactly how the unauthenticated surface went unnoticed.
"""

from httpx import ASGITransport, AsyncClient

from app.core.config import settings

# @notice Header that carries the shared internal key.
KEY_HEADER = "x-internal-key"


def agent_headers() -> dict:
    """
    @notice Headers a legitimate caller (the server) sends.
    @return `{"x-internal-key": settings.internal_api_key}`.
    """
    return {KEY_HEADER: settings.internal_api_key}


def agent_client(app, **kwargs) -> AsyncClient:
    """
    @notice Build an ASGI-transport client that presents the internal key.
    @param app The ASGI app to call in-process.
    @param kwargs Extra `AsyncClient` arguments; `base_url` defaults to
      `http://test` and `headers` to `agent_headers()`.
    @return An `AsyncClient` bound to the app; close it (e.g. `async with`).
    """
    kwargs.setdefault("base_url", "http://test")
    kwargs.setdefault("headers", agent_headers())
    return AsyncClient(transport=ASGITransport(app=app), **kwargs)
