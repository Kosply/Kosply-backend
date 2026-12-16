"""
@title Agent security regression tests
@notice Internal-key auth, bounded input, the body cap, thread ownership,
@notice middleware order and the stream guard.
@dev Every case here passed against the pre-fix build: the agent had no
@dev authentication at all, `thread_id` came straight from the request body
@dev with no ownership check, and the body cap trusted the `Content-Length`
@dev header.
"""

import asyncio
import types
import unittest

from httpx import ASGITransport, AsyncClient

from app.core.limits import BodyCapMiddleware, stream_guarded
from app.core.security import InternalKeyRequired, check_internal_key
from app.main import app
from tests.client import agent_headers

# @notice Every route that must refuse a caller without the internal key.
# @dev `(method, path, JSON body)`; GET routes have no body.
AUTHED_ROUTES = [
    ("post", "/ai/chat", {"conversation_id": "c1", "user_id": "u1", "message": "hi"}),
    ("post", "/ai/chat/stream", {"conversation_id": "c1", "user_id": "u1", "message": "hi"}),
    ("post", "/ai/chat/resume", {"conversation_id": "c1", "user_id": "u1", "approve": True}),
    ("get", "/ai/history/c1", None),
    ("get", "/ai/wait/c1", None),
]


def _client(headers=None):
    """
    @notice ASGI client against the shipped app.
    @param headers Request headers; none by default, so no internal key.
    @return An `AsyncClient`; use it with `async with`.
    """
    return AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test", headers=headers or {}
    )


class InternalKeyTest(unittest.TestCase):
    """@notice The shared secret is the agent's only access control."""

    def _with_key(self, key):
        """
        @notice Temporarily point the guard at a specific configured key.
        @dev The original settings come back on cleanup.
        @param key The key the guard should expect.
        """
        import app.core.security as security

        original = security.settings
        security.settings = types.SimpleNamespace(internal_api_key=key)
        self.addCleanup(lambda: setattr(security, "settings", original))

    def test_unset_key_fails_closed(self):
        """@notice An unconfigured key must refuse, never mean "no key needed"."""
        self._with_key("")
        with self.assertRaises(InternalKeyRequired):
            check_internal_key("anything")

    def test_wrong_key_refused(self):
        """@notice A key that does not match is refused."""
        self._with_key("secret123")
        with self.assertRaises(InternalKeyRequired):
            check_internal_key("nope")

    def test_missing_key_refused(self):
        """@notice A request without a key is refused."""
        self._with_key("secret123")
        with self.assertRaises(InternalKeyRequired):
            check_internal_key(None)

    def test_correct_key_accepted(self):
        """@notice The configured key passes (no exception)."""
        self._with_key("secret123")
        check_internal_key("secret123")


class RoutesRequireKeyTest(unittest.IsolatedAsyncioTestCase):
    """@notice No agent endpoint may be reachable without the server's key."""

    async def _status(self, method, path, body, headers):
        """
        @notice Call one route on the shipped app.
        @param method "get" or "post".
        @param path Route path.
        @param body JSON body for a POST.
        @param headers Request headers.
        @return The HTTP status code.
        """
        async with _client(headers) as client:
            if method == "get":
                response = await client.get(path)
            else:
                response = await client.post(path, json=body)
        return response.status_code

    async def test_routes_are_401_without_key(self):
        """@notice Every authed route answers 401 without a key."""
        for method, path, body in AUTHED_ROUTES:
            with self.subTest(route=f"{method} {path}"):
                self.assertEqual(await self._status(method, path, body, {}), 401)

    async def test_routes_are_401_with_wrong_key(self):
        """@notice Every authed route answers 401 with a wrong key."""
        for method, path, body in AUTHED_ROUTES:
            with self.subTest(route=f"{method} {path}"):
                self.assertEqual(
                    await self._status(method, path, body, {"x-internal-key": "nope"}), 401
                )

    async def test_health_stays_open_for_probes(self):
        """@notice /health answers 200 with no key, for probes."""
        self.assertEqual(await self._status("get", "/health", None, {}), 200)

    async def test_docs_are_not_published(self):
        """@notice /docs, /openapi.json and /redoc do not exist (404)."""
        for path in ("/docs", "/openapi.json", "/redoc"):
            with self.subTest(path=path):
                self.assertEqual(await self._status("get", path, None, {}), 404)


class BoundedIdentifierTest(unittest.IsolatedAsyncioTestCase):
    """@notice Unbounded ids became SQL primary keys and URL path segments."""

    # @notice Over-long id / message / role, a path-traversal id, an unknown role.
    HOSTILE_BODIES = [
        {"conversation_id": "c" * 5000, "user_id": "u1", "message": "hi"},
        {"conversation_id": "c1", "user_id": "u1", "message": "m" * 50000},
        {"conversation_id": "../etc/passwd", "user_id": "u1", "message": "hi"},
        {"conversation_id": "c1", "user_id": "u1", "message": "hi", "role": "R" * 500},
        {"conversation_id": "c1", "user_id": "u1", "message": "hi", "role": "not a role"},
    ]

    async def test_hostile_input_is_rejected(self):
        """@notice Every hostile body is refused with 422."""
        for body in self.HOSTILE_BODIES:
            with self.subTest(body=body):
                self.assertEqual(
                    await self._status_post(body), 422, f"must reject {body}"
                )

    async def _status_post(self, body):
        """
        @notice POST one body to /ai/chat with the internal key.
        @param body JSON body.
        @return The HTTP status code.
        """
        async with _client(agent_headers()) as client:
            response = await client.post("/ai/chat", json=body)
        return response.status_code

    def test_ui_state_is_bounded(self):
        """@notice A ui_state over UI_STATE_MAX_CHARS raises ValueError."""
        from app.api.chat.schemas import ChatRequest, UI_STATE_MAX_CHARS

        request = ChatRequest(
            conversation_id="c1",
            user_id="u1",
            message="hi",
            ui_state={"blob": "z" * (UI_STATE_MAX_CHARS + 100)},
        )
        with self.assertRaises(ValueError):
            request.check_ui_state()


class BodyCapTest(unittest.IsolatedAsyncioTestCase):
    """@notice The cap must not depend on a header the caller controls."""

    async def test_chunked_body_without_content_length_is_capped(self):
        """
        @notice A chunked upload with no Content-Length used to bypass the cap
        @notice entirely.
        """
        from fastapi import FastAPI, Request

        inner = FastAPI()

        @inner.post("/echo")
        async def echo(request: Request):
            """@notice Echo the body length (the app behind the cap)."""
            body = await request.body()
            return {"len": len(body)}

        capped = BodyCapMiddleware(inner, max_bytes=32)
        state = {"sent": 0}

        async def receive():
            """@notice Endless 512-byte chunks, counting what was handed out."""
            state["sent"] += 512
            return {"type": "http.request", "body": b"x" * 512, "more_body": True}

        messages = []

        async def send(message):
            """@notice Record every ASGI message the cap sends."""
            messages.append(message)

        await capped(
            {
                "type": "http",
                "method": "POST",
                "path": "/echo",
                "headers": [],  # no content-length: chunked framing
                "query_string": b"",
            },
            receive,
            send,
        )
        statuses = [m["status"] for m in messages if m["type"] == "http.response.start"]
        self.assertTrue(statuses, "a response must be produced")
        self.assertEqual(statuses[0], 413, f"expected 413, got {statuses}")
        self.assertLess(state["sent"], 4096, "must stop reading once the budget is gone")

    async def test_small_body_passes(self):
        """@notice A body under the cap reaches the app (200)."""
        from fastapi import FastAPI, Request

        inner = FastAPI()

        @inner.post("/echo")
        async def echo(request: Request):
            """@notice Echo the body length."""
            return {"len": len(await request.body())}

        capped = BodyCapMiddleware(inner, max_bytes=1024)

        async def receive():
            """@notice One 5-byte body, then done."""
            return {"type": "http.request", "body": b"hello", "more_body": False}

        messages = []

        async def send(message):
            """@notice Record every ASGI message."""
            messages.append(message)

        await capped(
            {
                "type": "http",
                "method": "POST",
                "path": "/echo",
                "headers": [(b"content-length", b"5")],
                "query_string": b"",
            },
            receive,
            send,
        )
        statuses = [m["status"] for m in messages if m["type"] == "http.response.start"]
        self.assertEqual(statuses[0], 200)


class _FakeCursor:
    """@notice Minimal async cursor returning one canned row."""

    def __init__(self, row):
        """
        @notice Keep the row `fetchone()` returns.
        @param row The canned row, or None for an unknown thread.
        """
        self._row = row

    async def execute(self, *_args, **_kwargs):
        """@notice Accept any query and do nothing."""
        return None

    async def fetchone(self):
        """@notice Return the canned row."""
        return self._row

    async def __aenter__(self):
        """@notice Enter as itself."""
        return self

    async def __aexit__(self, *_exc):
        """@notice Never swallow an exception."""
        return False


class _FakeConn:
    """@notice Minimal async connection handing out a `_FakeCursor`."""
    def __init__(self, row):
        """
        @notice Keep the row its cursors return.
        @param row The canned row.
        """
        self._row = row

    def cursor(self):
        """@notice A cursor that returns the canned row."""
        return _FakeCursor(self._row)

    async def __aenter__(self):
        """@notice Enter as itself."""
        return self

    async def __aexit__(self, *_exc):
        """@notice Never swallow an exception."""
        return False


class _FakePool:
    """
    @notice Pool stub exposing the SAME surface the production code calls.
    @dev aiomysql's `Pool` exposes `acquire()` (async context manager) and has
    @dev no `connection()`; the psycopg pool was the opposite. A stub with only
    @dev `acquire()` reproduces the trap, so this test fails if the wrong
    @dev method is used again.
    """

    def __init__(self, row, raise_on_use=None):
        """
        @notice Build a pool that answers every query with one canned row.
        @param row The row (the thread owner), or None for an unknown thread.
        @param raise_on_use Error `acquire()` raises instead, if given.
        """
        self._row = row
        self._raise = raise_on_use
        self.calls = 0

    def acquire(self):
        """
        @notice Hand out a fake connection and count the call.
        @return A `_FakeConn` returning the canned row.
        @throws Exception The `raise_on_use` error, when one was given.
        """
        self.calls += 1
        if self._raise is not None:
            raise self._raise
        return _FakeConn(self._row)

    def close(self):
        """@notice Nothing to close."""
        return None


class ThreadOwnershipTest(unittest.IsolatedAsyncioTestCase):
    """@notice `thread_id` is the request body's conversation_id: the IDOR fix."""

    def _set_pool(self, pool):
        """
        @notice Install a pool on the shipped app; it is reset on cleanup.
        @param pool The fake pool.
        """
        app.state.db = pool
        self.addCleanup(lambda: setattr(app.state, "db", None))

    async def _chat(self, body):
        """
        @notice POST one body to /ai/chat with the internal key.
        @param body JSON body.
        @return The response.
        """
        async with _client(agent_headers()) as client:
            return await client.post("/ai/chat", json=body)

    async def test_another_users_thread_is_refused(self):
        """
        @notice A caller must not be able to write into (or read) a foreign
        @notice thread.
        """
        self._set_pool(_FakePool(("victim-user",)))
        for path, body in (
            ("/ai/chat", {"conversation_id": "victim", "user_id": "attacker", "message": "hi"}),
            ("/ai/chat/resume", {"conversation_id": "victim", "user_id": "attacker", "approve": True}),
        ):
            with self.subTest(route=path):
                async with _client(agent_headers()) as client:
                    response = await client.post(path, json=body)
                self.assertEqual(response.status_code, 404, f"{path} must refuse a foreign thread")

    async def test_history_of_a_foreign_thread_is_refused(self):
        """@notice History of another user's thread answers 404."""
        self._set_pool(_FakePool(("victim-user",)))
        async with _client(agent_headers()) as client:
            response = await client.get("/ai/history/victim?user_id=attacker")
        self.assertEqual(response.status_code, 404)

    async def test_the_owners_own_thread_is_allowed(self):
        """
        @notice Ownership must not become a blanket block: the real owner
        @notice proceeds.
        """
        from app.api.shared import assert_thread_ownership

        self._set_pool(_FakePool(("me",)))
        # No exception is the assertion.
        await assert_thread_ownership(app, "mine", "me")

    async def test_an_unknown_thread_is_allowed(self):
        """
        @notice A first turn creates the thread, so there is nothing to own
        @notice yet.
        """
        from app.api.shared import assert_thread_ownership

        self._set_pool(_FakePool(None))
        await assert_thread_ownership(app, "brand-new", "me")

    async def test_a_failing_pool_fails_closed(self):
        """
        @notice An exhausted pool must not silently skip the check (that is a
        @notice bypass).
        """
        self._set_pool(_FakePool(None, raise_on_use=RuntimeError("pool exhausted")))
        async with _client(agent_headers()) as client:
            response = await client.get("/ai/history/x?user_id=me")
        self.assertEqual(
            response.status_code, 503, "a broken ownership check must refuse, not allow"
        )

    async def test_the_pool_method_actually_exists(self):
        """
        @notice Guards the regression directly: `connection()` does not exist
        @notice on the pool.
        """
        from aiomysql import Pool

        self.assertTrue(hasattr(Pool, "acquire"))
        self.assertFalse(
            hasattr(Pool, "connection"),
            "if this ever becomes true the stub in this file is no longer faithful",
        )


class MiddlewareOrderTest(unittest.IsolatedAsyncioTestCase):
    """
    @notice The body cap must be OUTERMOST, or the rate limiter buffers the
    @notice upload.
    @dev The rate limiter calls `await request.body()`. If it sits outside the
    @dev cap it reads an entire 8 MB chunked upload into memory before the 1 MB
    @dev cap ever sees a byte, which is the amplification the cap exists to
    @dev prevent. The ordering was previously inverted and this test measures
    @dev it.
    """

    async def test_rate_limiter_never_buffers_an_oversized_chunked_body(self):
        """
        @notice A 8 MiB chunked upload must never reach the rate limiter's
        @notice reader.
        @dev Built as a local app rather than by reloading `app.main`, which
        @dev would mutate module state shared with every other test.
        """
        from fastapi import FastAPI

        from app.core.limits import RateLimiter
        from app.core.limits.ratelimit import rate_limit_middleware

        seen = {}

        def spy(limiter):
            """
            @notice Wrap the rate-limit middleware to record what it reads.
            @param limiter The limiter the real middleware uses.
            @return A middleware that logs entry and buffered bytes in `seen`.
            """
            middleware = rate_limit_middleware(limiter)

            async def wrapped(request, call_next):
                """@notice Record entry and the buffered body size, then rate-limit."""
                seen["entered"] = True
                seen["buffered"] = len(await request.body())
                return await middleware(request, call_next)

            return wrapped

        # Mirrors the registration order in app/main.py. `add_middleware` and
        # the `middleware("http")` decorator both INSERT AT INDEX 0, so the one
        # added LAST is OUTERMOST: the body cap is registered last, putting it
        # in front of the rate limiter.
        api = FastAPI()

        @api.post("/ai/chat")
        async def chat():
            """@notice Trivial route behind both middlewares."""
            return {"ok": True}

        api.middleware("http")(spy(RateLimiter(1000)))
        api.add_middleware(BodyCapMiddleware, max_bytes=1000)

        async def chunks():
            """@notice Sixteen 512 KiB chunks: an 8 MiB chunked body."""
            for _ in range(16):
                yield b"x" * 524288  # 8 MiB total

        async with AsyncClient(
            transport=ASGITransport(app=api), base_url="http://t"
        ) as client:
            response = await client.post("/ai/chat", content=chunks())

        self.assertEqual(response.status_code, 413)
        # The limiter may be *entered* (it sits behind the cap), but it must
        # never have buffered the oversized body: by then the cap has already
        # cut the stream, so its read raises instead of accumulating 8 MB.
        self.assertLess(
            seen.get("buffered") or 0,
            1000,
            f"the rate limiter buffered {seen.get('buffered')} bytes, defeating the cap",
        )

    async def test_no_double_response_after_substitution(self):
        """
        @notice Sending our 413 must not also forward the app's own error
        @notice body.
        """
        from fastapi import FastAPI, Request

        inner = FastAPI()

        @inner.post("/echo")
        async def echo(request: Request):
            """@notice Echo the body length."""
            return {"len": len(await request.body())}

        capped = BodyCapMiddleware(inner, max_bytes=32)
        sent = []

        async def receive():
            """@notice One 4 KiB chunk that promises more."""
            return {"type": "http.request", "body": b"x" * 4096, "more_body": True}

        async def send(message):
            """@notice Record every ASGI message."""
            sent.append(message)

        await capped(
            {"type": "http", "method": "POST", "path": "/echo", "headers": [],
             "query_string": b""},
            receive,
            send,
        )
        starts = [m for m in sent if m["type"] == "http.response.start"]
        bodies = [m for m in sent if m["type"] == "http.response.body"]
        self.assertEqual(len(starts), 1, f"exactly one response start, got {len(starts)}")
        self.assertEqual(starts[0]["status"], 413)
        self.assertEqual(len(bodies), 1, f"exactly one body frame, got {len(bodies)}")


class StreamGuardTest(unittest.IsolatedAsyncioTestCase):
    """@notice A stalled stream must not hold a capacity slot forever."""

    async def test_stalled_stream_ends_with_a_terminal_event(self):
        """@notice Previously there was no run ceiling, so a stall pinned a slot."""

        async def never_yields():
            """@notice A stream that stalls for an hour before its first event."""
            await asyncio.sleep(3600)
            yield {"event": "token", "data": "{}"}  # pragma: no cover

        semaphore = asyncio.Semaphore(1)
        events = [
            event
            async for event in stream_guarded(
                semaphore, never_yields(), queue_timeout_s=0.1, run_timeout_s=0.05
            )
        ]
        kinds = [e["event"] for e in events]
        self.assertIn("error", kinds, f"expected a terminal error, got {kinds}")
        self.assertEqual(kinds[-1], "done", "must end with a terminal event")
        self.assertEqual(semaphore._value, 1, "the capacity slot must be released")

    async def test_saturated_semaphore_still_raises(self):
        """@notice No free slot: ServerBusy once the queue timeout passes."""
        from app.core.errors import ServerBusy

        async def gen():
            """@notice A one-event stream that never gets a slot."""
            yield {"event": "token", "data": "{}"}  # pragma: no cover

        semaphore = asyncio.Semaphore(0)
        with self.assertRaises(ServerBusy):
            async for _ in stream_guarded(semaphore, gen(), queue_timeout_s=0.05):
                pass


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
