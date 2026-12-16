"""
@title Error hierarchy and FastAPI handlers
@notice Every agent failure is an `AgentError` subclass carrying its HTTP
@notice status; one handler renders them all as JSON.
@dev All agent errors funnel through `AgentError` (one place, easy to manage).
@dev `ApprovalRequired` is special: it becomes HTTP 409 carrying the interrupt
@dev payload so Flutter can show approve/reject for the pending tool action.
@dev Exceptions outside the hierarchy are not handled here and surface as
@dev FastAPI's default 500.
"""

from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class AgentError(Exception):
    """
    @notice Base agent error (default: HTTP 500).
    @dev Subclasses override `status_code`. The handler echoes `message` to the
    @dev caller as-is.
    """

    # @notice HTTP status the handler answers with.
    status_code: int = 500

    def __init__(self, message: str, *, details: Any = None) -> None:
        """
        @notice Store the message plus optional machine-readable details.
        @param message Text echoed in the JSON response.
        @param details Extra payload; only `ApprovalRequired` renders it.
        """
        super().__init__(message)
        self.message = message
        self.details = details


class ModelError(AgentError):
    """
    @notice LLM call failed (missing key, provider down, bad model id).
    @dev The chat routes wrap any unexpected run failure as
    @dev `ModelError(str(exc))`, so its message is the raw exception text.
    """


class ModelTimeout(ModelError):
    """@notice LLM call exceeded its hard ceiling (HTTP 504)."""

    status_code: int = 504

    def __init__(self) -> None:
        """@notice Fixed message: the response never carries the duration."""
        super().__init__("model call timed out")


class ServerBusy(AgentError):
    """@notice No capacity slot freed in time (HTTP 503, retry with backoff)."""

    status_code: int = 503

    def __init__(self) -> None:
        """@notice Fixed message: the response never carries the queue depth."""
        super().__init__("server busy, try again")


class ToolError(AgentError):
    """
    @notice A tool (catalog / internal API) call failed.
    @dev Raised inside tools. The graph's ToolNode handles tool errors, so it
    @dev reaches the model as an error ToolMessage it can explain, not the
    @dev client as an HTTP error.
    """


class MemoryError(AgentError):
    """
    @notice Checkpointer unavailable (persistence down).
    @dev Raised by `create_saver` when the MySQL checkpointer cannot set up its
    @dev tables. It shadows the builtin `MemoryError` wherever it is imported
    @dev by name.
    """


class ApprovalRequired(AgentError):
    """@notice Human-in-the-loop: a sensitive tool needs approve/reject (HTTP 409)."""

    status_code: int = 409

    def __init__(self, interrupt_payload: Any) -> None:
        """
        @notice Wrap the interrupt payload for the 409 approval response.
        @param interrupt_payload The interrupt values of the paused run.
        """
        super().__init__("approval required", details=interrupt_payload)


def register_exception_handlers(app: FastAPI) -> None:
    """
    @notice Map the hierarchy to JSON responses.
    @dev `ApprovalRequired` -> 409 `{"status": "needs_approval", "interrupt":
    @dev ...}`; any other `AgentError` -> its `status_code` with
    @dev `{"status": "error", "message": ...}`.
    @param app The app to register the handler on.
    """

    @app.exception_handler(AgentError)
    async def _handle_agent_error(_request: Request, exc: AgentError) -> JSONResponse:
        """
        @notice Render approval pauses as 409, everything else as its status code.
        @param _request Unused.
        @param exc The raised error.
        @return The JSON response.
        """
        if isinstance(exc, ApprovalRequired):
            return JSONResponse(
                status_code=409,
                content={"status": "needs_approval", "interrupt": exc.details},
            )
        return JSONResponse(
            status_code=exc.status_code,
            content={"status": "error", "message": exc.message},
        )
