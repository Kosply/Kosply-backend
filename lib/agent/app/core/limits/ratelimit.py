"""
@title Rate limiting
@notice Sliding-window request limit on `/ai/*`, per user (JSON body) with a
@notice client-IP fallback.
@dev Single-process scope (dict + monotonic clock): correct behind one uvicorn
@dev worker. Multi-worker / multi-replica deployments need Redis (TODO).
@dev Abuse answers 429 with a stable code (`RATE_LIMITED`) Flutter can honor
@dev with backoff.
"""

import json
import time
from collections import deque

from starlette.responses import JSONResponse


class RateLimiter:
    """
    @notice Fixed-cap sliding window counter, one window per key.
    @dev Keeps the hit timestamps of each key. Past 10000 keys the
    @dev oldest-inserted key is evicted.
    """

    def __init__(self, max_requests: int, window_seconds: float = 60.0) -> None:
        """
        @notice Configure the cap and the window.
        @param max_requests Hits allowed per window (at least 1).
        @param window_seconds Window length in seconds (at least 1).
        """
        self.max_requests = max(1, max_requests)
        self.window = max(1.0, window_seconds)
        self._hits: dict[str, deque] = {}

    def allowed(self, key: str) -> bool:
        """
        @notice Record a hit; False when the key already spent its budget.
        @dev A refused hit is not recorded, so a key at the cap recovers as its
        @dev oldest hits leave the window.
        @param key Bucket key (`user:<id>` or `ip:<host>`).
        @return True when the request may proceed.
        """
        now = time.monotonic()
        hits = self._hits.setdefault(key, deque())
        while hits and now - hits[0] >= self.window:
            hits.popleft()
        if len(hits) >= self.max_requests:
            return False
        hits.append(now)
        if len(self._hits) > 10000:
            self._hits.pop(next(iter(self._hits)))
        return True


def _request_key(request, body: bytes) -> str:
    """
    @notice Prefer the user id from JSON bodies, else client IP.
    @dev The middleware runs before the internal-key check, so the `user_id` is
    @dev whatever the body claims (the server sends the JWT user). GET routes
    @dev (`/ai/wait`, `/ai/history`) have no body and fall back to the IP,
    @dev which behind the server proxy is the server's own address.
    @param request Incoming request.
    @param body Raw request body.
    @return `user:<id>` or `ip:<host>`.
    """
    try:
        payload = json.loads(body.decode("utf-8")) if body else {}
    except (ValueError, UnicodeDecodeError):
        payload = {}
    user_id = payload.get("user_id") if isinstance(payload, dict) else None
    if user_id:
        return f"user:{user_id}"
    client = request.client.host if request.client else "unknown"
    return f"ip:{client}"


def rate_limit_middleware(limiter: RateLimiter):
    """
    @notice Build HTTP middleware enforcing the limiter on `/ai/*` only.
    @dev It reads the whole body to find the `user_id`, which is why
    @dev `BodyCapMiddleware` must sit outside it (see app.main).
    @param limiter The shared limiter.
    @return A function for `app.middleware("http")`.
    """

    async def middleware(request, call_next):
        """
        @notice Answer 429 `RATE_LIMITED` when the caller's bucket is full.
        @param request Incoming request.
        @param call_next The rest of the app.
        @return The downstream response, or the 429 JSONResponse.
        """
        if not request.url.path.startswith("/ai/"):
            return await call_next(request)
        body = await request.body()  # cached by Starlette; downstream reuses it
        if not limiter.allowed(_request_key(request, body)):
            return JSONResponse(
                status_code=429,
                content={"status": "error", "code": "RATE_LIMITED",
                         "message": "Too many requests, slow down."},
            )
        return await call_next(request)

    return middleware
