"""
@title Health routes
@notice Liveness (`/health`) and readiness (`/readyz`) probes.
@dev Open to load balancers: no internal key, and the rate limiter only
@dev covers `/ai/*`.
"""

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.agent.memory import describe_saver
from app.core.config import mysql_conn_kwargs, settings

# @notice Router for the probes (no internal-key dependency).
router = APIRouter()


@router.get("/health")
async def health() -> dict:
    """
    @notice Liveness probe.
    @dev Touches neither the graph nor the database.
    @return `{"status": "ok", "service": "kosply-agent"}`.
    """
    return {"status": "ok", "service": "kosply-agent"}


@router.get("/readyz")
async def ready(request: Request) -> dict:
    """
    @notice Readiness probe: 200 when the persistence backend answers.
    @dev With the in-memory checkpointer it answers 200 `degraded` without a
    @dev probe. Otherwise it opens a one-off connection and runs `SELECT 1`.
    @param request Incoming request; `request.app.state.saver` is the
      checkpointer.
    @return `{"status": "ok" | "degraded", "checkpointer": <backend>}`, or a
      503 JSONResponse with `"status": "down"` when the database does not
      answer.
    """
    backend = describe_saver(request.app.state.saver)
    if backend == "memory":
        return {"status": "degraded", "checkpointer": backend}
    try:
        import aiomysql

        async with aiomysql.connect(**mysql_conn_kwargs(settings.database_url or "")) as conn:
            async with conn.cursor() as cur:
                await cur.execute("SELECT 1")
    except Exception:
        return JSONResponse(
            status_code=503,
            content={"status": "down", "checkpointer": backend},
        )
    return {"status": "ok", "checkpointer": backend}
