"""
@title Runtime configuration
@notice Settings loaded once from the environment, at import time.
@dev Resolution order: real env vars > `.env` file > hardcoded defaults.
@dev Mirrors `lib/server/config/env.js` (strict PORT parsing).
@dev Numeric knobs must be positive: zero, negative or unparsable values fall
@dev back to the default.
"""

import os
from dataclasses import dataclass


def _parse_port(raw: str | None, fallback: int) -> int:
    """
    @notice Parse PORT strictly: only plain integers 1-65535 are accepted.
    @param raw Raw env value; None when unset.
    @param fallback Port used when `raw` is missing or invalid.
    @return The port.
    """
    if raw is None or str(raw).strip() == "":
        return fallback
    text = str(raw).strip()
    if not text.isdigit():
        return fallback
    port = int(text)
    if port < 1 or port > 65535:
        return fallback
    return port


def _load_dotenv(path: str = ".env") -> None:
    """
    @notice Minimal `.env` loader (no dependency): `KEY=value`, skips
    @notice blanks/comments.
    @dev Surrounding quotes are stripped from values. A variable the real
    @dev environment already sets wins (`os.environ.setdefault`). The path is
    @dev relative to the working directory; a missing file is ignored.
    @param path File to read.
    """
    if not os.path.isfile(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key, value = key.strip(), value.strip().strip('"').strip("'")
            os.environ.setdefault(key, value)


_load_dotenv()


@dataclass(frozen=True)
class Settings:
    """
    @notice Validated runtime settings (immutable).
    @dev Built by `load_settings`, which holds each field's default.
    """

    # @dev PORT: HTTP port when the app runs as `__main__`.
    port: int
    # @dev DATABASE_URL: MySQL URL for the checkpointer, the history tables and
    # @dev the ownership pool. None means the in-memory checkpointer.
    database_url: str | None
    # @dev KOSPLY_SERVER_URL: Express server base URL the tools call.
    kosply_server_url: str
    # @dev AI_MODEL: `provider:model` id handed to the graph.
    ai_model: str
    # @dev AI_RATE_LIMIT_PER_MIN: requests per minute per user/IP on `/ai/*`.
    rate_limit_per_min: int
    # @dev AI_MAX_BODY_BYTES: request body cap; larger bodies get 413.
    max_body_bytes: int
    # @dev AI_MAX_INFLIGHT: concurrent model runs and SSE streams.
    max_inflight: int
    # @dev AI_MAX_WAITERS: concurrent `/ai/wait` calls.
    max_waiters: int
    # @dev AI_MODEL_TIMEOUT_S: run budget of one JSON turn or resume.
    model_timeout_s: float
    # @dev AI_QUEUE_TIMEOUT_S: wait for an in-flight slot before 503.
    queue_timeout_s: float
    # @dev INTERNAL_API_KEY: shared secret with the server, checked inbound and
    # @dev sent outbound. Empty refuses every request.
    internal_api_key: str
    # @dev AI_STREAM_TIMEOUT_S: longest wait for the next SSE event.
    stream_timeout_s: float
    # @dev AI_RECURSION_LIMIT: LangGraph step bound per run.
    recursion_limit: int
    # @dev AI_COMPACTION_MAX_MESSAGES: history length past which it is compacted.
    compaction_max_messages: int
    # @dev AI_COMPACTION_THRESHOLD_PCT: share of the context window (in %) past
    # @dev which history is compacted.
    compaction_threshold_pct: float
    # @dev AI_CONTEXT_WINDOW_TOTAL: context window in tokens. 0 means resolve
    # @dev it from the provider (or a fallback) at boot.
    compaction_context_total: int
    # @dev AI_COMPACTION_KEEP_RECENT: newest messages kept verbatim on compaction.
    compaction_keep_recent: int


def _parse_int(raw: str | None, fallback: int) -> int:
    """
    @notice Parse a positive int env, else the fallback.
    @param raw Raw env value.
    @param fallback Value used when `raw` is missing, unparsable or not > 0.
    @return The parsed value or `fallback`.
    """
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError, AttributeError):
        return fallback
    return value if value > 0 else fallback


def _parse_float(raw: str | None, fallback: float) -> float:
    """
    @notice Parse a positive float env, else the fallback.
    @param raw Raw env value.
    @param fallback Value used when `raw` is missing, unparsable or not > 0.
    @return The parsed value or `fallback`.
    """
    try:
        value = float(str(raw).strip())
    except (TypeError, ValueError, AttributeError):
        return fallback
    return value if value > 0 else fallback


def load_settings() -> Settings:
    """
    @notice Build settings from the environment.
    @dev Called once at import to create `settings`. Each default sits next to
    @dev its env var below.
    @return A frozen `Settings`.
    """
    return Settings(
        port=_parse_port(os.getenv("PORT"), 8000),
        database_url=os.getenv("DATABASE_URL") or None,
        kosply_server_url=(os.getenv("KOSPLY_SERVER_URL") or "http://localhost:3000").rstrip("/"),
        ai_model=os.getenv("AI_MODEL") or "openai:gpt-4o-mini",
        rate_limit_per_min=_parse_int(os.getenv("AI_RATE_LIMIT_PER_MIN"), 60),
        max_body_bytes=_parse_int(os.getenv("AI_MAX_BODY_BYTES"), 1_000_000),
        max_inflight=_parse_int(os.getenv("AI_MAX_INFLIGHT"), 50),
        max_waiters=_parse_int(os.getenv("AI_MAX_WAITERS"), 200),
        model_timeout_s=_parse_float(os.getenv("AI_MODEL_TIMEOUT_S"), 120.0),
        # Shared secret required from the server on every /ai/* call. Unset means
        # every request is refused (fail closed), so a missing value can never
        # re-open an unauthenticated agent.
        internal_api_key=os.getenv("INTERNAL_API_KEY") or "",
        # The SSE path had no run ceiling at all, so a stalled stream held one of
        # the in-flight slots forever and 50 stalls wedged the service.
        stream_timeout_s=_parse_float(os.getenv("AI_STREAM_TIMEOUT_S"), 300.0),
        recursion_limit=_parse_int(os.getenv("AI_RECURSION_LIMIT"), 40),
        queue_timeout_s=_parse_float(os.getenv("AI_QUEUE_TIMEOUT_S"), 5.0),
        compaction_max_messages=_parse_int(os.getenv("AI_COMPACTION_MAX_MESSAGES"), 30),
        compaction_threshold_pct=_parse_float(os.getenv("AI_COMPACTION_THRESHOLD_PCT"), 75.0),
        compaction_context_total=_parse_int(os.getenv("AI_CONTEXT_WINDOW_TOTAL"), 0),
        compaction_keep_recent=_parse_int(os.getenv("AI_COMPACTION_KEEP_RECENT"), 6),
    )


# @notice Process-wide settings, read once at import.
settings = load_settings()
