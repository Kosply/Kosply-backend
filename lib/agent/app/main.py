"""
@title Kosply AI agent entrypoint
@notice Builds the FastAPI app: lifespan (memory setup, graph compile),
@notice exception handlers, middleware and routes.
@dev Run as `__main__` it serves `app.main:app` with uvicorn on
@dev `0.0.0.0:PORT`.
"""

from contextlib import asynccontextmanager

import os

import uvicorn
from fastapi import FastAPI

from app.agent.graph import build_graph
from app.agent.memory import create_saver
from app.api import router
from app.core.config import settings
from app.core.errors import register_exception_handlers
from app.core.limits import RateLimiter, BodyCapMiddleware, rate_limit_middleware


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    @notice Boot and shutdown of the service.
    @dev Boot: set up the checkpointer tables, resolve the model's context
    @dev window, compile the graph once and share it via `app.state.graph`.
    @dev It also opens the ownership pool (`app.state.db`; None when
    @dev `DATABASE_URL` is unset or the pool cannot connect) and the two
    @dev capacity semaphores (`app.state.inflight`, `app.state.waiters`).
    @dev Shutdown: close the pool, then the checkpointer.
    @param app The app whose `state` receives the shared objects.
    @return Async context manager; the app serves requests while it is open.
    @throws MemoryError When the MySQL checkpointer cannot set up its tables
      (from `create_saver`); the service then does not start.
    """
    import asyncio

    saver, close_saver = await create_saver()
    try:
        from app.agent.models import resolve_context_total

        total = resolve_context_total(
            settings.ai_model,
            explicit=settings.compaction_context_total,
            base_url=os.getenv("OPENAI_BASE_URL", ""),
            api_key=os.getenv("OPENAI_API_KEY", ""),
        )
        print(f"[agent] context window: {total} tokens "
              f"(threshold {settings.compaction_threshold_pct}%)")
        app.state.graph = build_graph(
            checkpointer=saver,
            model_name=settings.ai_model,
            compaction_max_messages=settings.compaction_max_messages,
            compaction_threshold_pct=settings.compaction_threshold_pct,
            compaction_context_total=total,
            compaction_keep_recent=settings.compaction_keep_recent,
        )
        app.state.saver = saver
        # A small pool for the ownership check in api/shared.assert_thread_ownership.
        # `history_store` opened a fresh connection per statement (3 per turn,
        # plus one per /readyz and per /ai/history call) against a database whose
        # max_connections is shared with Prisma, so overlapping turns could
        # starve every connection in the system.
        app.state.db = None
        if settings.database_url:
            pool = None
            try:
                # aiomysql's pool exposes `acquire()` (an async context
                # manager). `mysql_conn_kwargs` is exported from the
                # app.core.config PACKAGE: an earlier psycopg version imported
                # the helper from a sibling module, the resulting ImportError
                # was swallowed below, `app.state.db` stayed None, and the
                # ownership check was skipped on every request in every
                # deployment.
                import aiomysql

                from app.core.config import mysql_conn_kwargs

                pool = await aiomysql.create_pool(
                    minsize=1,
                    maxsize=8,
                    # The ownership check is a read-only SELECT; autocommit
                    # keeps stray transactions from pinning pooled
                    # connections.
                    autocommit=True,
                    **mysql_conn_kwargs(settings.database_url),
                )
                # Verify connectivity now (create_pool fills lazily); a dead
                # database must warn at boot, not on the first request.
                async with pool.acquire() as probe:
                    await probe.ping()
                app.state.db = pool
                print("[agent] ownership pool ready")
            except Exception as exc:  # pragma: no cover - boot degradation
                # Loud, because a missing pool means the ownership check is
                # inert. The server still checks ownership in Prisma first, so
                # this is defence in depth rather than the only barrier.
                if pool is not None:
                    try:
                        pool.close()
                        await pool.wait_closed()
                    except Exception:
                        pass
                print(
                    f"[agent] WARNING ownership pool unavailable "
                    f"({exc!r}); /ai/* ownership is NOT enforced by the agent"
                )
        app.state.inflight = asyncio.Semaphore(settings.max_inflight)
        # Long approval waits are cheap (no model call) but must stay bounded
        # so a burst of phones cannot pin an unbounded number of coroutines.
        app.state.waiters = asyncio.Semaphore(settings.max_waiters)
        yield
    finally:
        pool = getattr(app.state, "db", None)
        if pool is not None:
            try:
                # aiomysql: close() is sync, wait_closed() drains the sockets.
                pool.close()
                await pool.wait_closed()
            except Exception:
                pass
        await close_saver(None, None, None)


# @notice The ASGI app uvicorn serves.
# @dev Docs/OpenAPI were served unauthenticated on a public port, handing an
# @dev attacker a complete map of the API for free, so they are off.
# @dev `AI_ENABLE_DOCS=1` was meant to turn them back on, but both branches of
# @dev the `docs_url` / `openapi_url` conditionals yield None, so the docs stay
# @dev disabled either way.
app = FastAPI(
    title="kosply-agent",
    version="0.1.0",
    lifespan=lifespan,
    docs_url=None if os.getenv("AI_ENABLE_DOCS") == "1" else None,
    redoc_url=None,
    openapi_url=None if os.getenv("AI_ENABLE_DOCS") == "1" else None,
)
register_exception_handlers(app)
# `add_middleware` (and the `middleware("http")` decorator, which calls it)
# INSERTS AT INDEX 0, so the middleware added LAST ends up OUTERMOST. The rate
# limiter reads the entire body with `await request.body()`, so the body cap
# MUST be registered last in order to sit in front of it: with the reverse
# order the limiter buffered a complete 8 MB chunked upload before the 1 MB cap
# ever saw a byte, which is the exact amplification the cap exists to prevent.
app.middleware("http")(
    rate_limit_middleware(RateLimiter(settings.rate_limit_per_min))
)
app.add_middleware(BodyCapMiddleware, max_bytes=settings.max_body_bytes)
app.include_router(router)


@app.get("/")
async def root() -> dict:
    """
    @notice Root info for load-balancer checks.
    @dev Open like `/health`: no internal key, no graph or database access.
    @return `{"name": "kosply-agent", "status": "ok"}`.
    """
    return {"name": "kosply-agent", "status": "ok"}


if __name__ == "__main__":
    uvicorn.run("app.main:app", host="0.0.0.0", port=settings.port)
