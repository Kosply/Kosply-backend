"""
@title Graph checkpointer
@notice Persistence-memory: MySQL/MariaDB checkpointer, so resume survives
@notice restarts.
@dev `DATABASE_URL` set   -> AIOMySQLSaver, tables auto-created via `setup()`.
@dev `DATABASE_URL` empty -> InMemorySaver dev fallback (no resume across
@dev restarts).
@dev Driver: `langgraph-checkpoint-mysql[aiomysql]` (the community sibling of
@dev `langgraph-checkpoint-postgres`; supports MariaDB >= 10.7.1).
@dev Importing this module patches aiomysql once (see
@dev `_repair_aiomysql_bytes_escape`).
"""

from collections.abc import Awaitable, Callable
from typing import Any

from app.core.config import mysql_dsn, settings
from app.core.errors import MemoryError

# @notice Type of the closer `create_saver` returns; await it on shutdown.
CloseSaver = Callable[..., Awaitable[None]]


def _repair_aiomysql_bytes_escape() -> None:
    """
    @notice Keeps checkpoint blobs writable on the PyMySQL that aiomysql 0.3.2
    @notice ships with.
    @dev PyMySQL 1.2.3 turned ``escape_bytes_prefixed`` into the sentinel string
    @dev ``"DO NOT IMPORT THIS!!!"``. aiomysql 0.3.2 still calls that name for a
    @dev ``bytes`` parameter. LangGraph writes each checkpoint as bytes, so every
    @dev photo turn died with ``'str' object is not callable`` after the model
    @dev had already answered. aiomysql 0.3.3 (not released yet) inlines this
    @dev same hex escape. Drop the repair once that release is installed.
    @dev A no-op when the installed name is already callable.
    """
    import aiomysql.connection as connection

    if callable(getattr(connection, "escape_bytes_prefixed", None)):
        return

    def escape_bytes(value: bytes) -> str:
        """
        @notice Escapes bytes as a MySQL hex literal.
        @param value Raw bytes of a query parameter.
        @return `_binary X'<hex>'`.
        """
        return "_binary X'%s'" % value.hex()

    connection.escape_bytes_prefixed = escape_bytes


_repair_aiomysql_bytes_escape()


async def _noop_close(*_args: Any) -> None:
    """@notice Closer for savers that hold no connection; does nothing."""
    return None


async def create_saver() -> tuple[Any, CloseSaver]:
    """
    @notice Creates the checkpointer for the graph.
    @dev With `DATABASE_URL`: AIOMySQLSaver, its tables created by `setup()`.
    @dev Without it: InMemorySaver (dev fallback, nothing survives a restart).
    @return `(saver, aclose)`; await `aclose()` on shutdown.
    @throws MemoryError When the MySQL saver connects but `setup()` fails; the
      connection is closed first.
    """
    if settings.database_url:
        try:
            from langgraph.checkpoint.mysql.aio import AIOMySQLSaver
        except ImportError:
            from langgraph_checkpoint_mysql.aio import AIOMySQLSaver
        saver_cm = AIOMySQLSaver.from_conn_string(mysql_dsn(settings.database_url))
        saver = await saver_cm.__aenter__()
        try:
            await saver.setup()
        except Exception as exc:
            await saver_cm.__aexit__(None, None, None)
            raise MemoryError(f"checkpointer setup failed: {exc}") from exc
        return saver, saver_cm.__aexit__
    from langgraph.checkpoint.memory import InMemorySaver

    return InMemorySaver(), _noop_close


def describe_saver(saver: Any) -> str:
    """
    @notice Backend name for readiness output.
    @param saver The saver from `create_saver`.
    @return "mysql" (durable) or "memory" (degraded).
    """
    return "mysql" if type(saver).__name__.endswith("MySQLSaver") else "memory"
