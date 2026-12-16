"""
@title Shared history store
@notice Mirrors turns into `ai_conversations` / `ai_messages`.
@dev Same MariaDB, same tables Prisma maps (see `lib/db`). The LangGraph
@dev checkpointer keeps the runnable state; these tables keep the app-level
@dev history the server/Flutter read. `thread_id == ai_conversations.id`.
@dev Best-effort by design: without `DATABASE_URL` (or when the mirror fails,
@dev e.g. the user row doesn't exist yet) the turn is skipped with a warning —
@dev chat itself never breaks.
@dev SQL dialect notes (migrated from PostgreSQL):
@dev - identifiers are backtick-quoted (MySQL treats `"x"` as a string literal);
@dev - `ON CONFLICT ... DO NOTHING` -> `INSERT IGNORE` (needs the PK/unique on
@dev   id, which the schema has);
@dev - no `::"AiMessageRole"` cast: the column is a native MySQL ENUM and
@dev   accepts the role string directly.
"""

import logging
import uuid

from app.core.config import mysql_conn_kwargs, settings

logger = logging.getLogger(__name__)

# @notice LangChain message type -> `AiMessageRole` enum value.
# @dev Tool messages have no entry, so they are never mirrored.
_ROLE_TO_DB = {"human": "USER", "ai": "ASSISTANT", "system": "SYSTEM"}


def to_db_role(role: str) -> str | None:
    """
    @notice Maps a message role to `AiMessageRole`.
    @param role LangChain message type: "human", "ai", "system", "tool", ...
    @return "USER" / "ASSISTANT" / "SYSTEM", or None for anything else (tool
      messages are skipped).
    """
    return _ROLE_TO_DB.get(role)


def _new_id() -> str:
    """
    @notice Random primary key for an `ai_messages` row.
    @dev The TEXT column accepts non-cuid strings, so a uuid4 hex is enough.
    @return 32 hex characters.
    """
    return uuid.uuid4().hex


async def _connect():
    """
    @notice Opens a short-lived async connection (basic: one per call).
    @return An aiomysql connection; the caller closes it.
    """
    import aiomysql

    return await aiomysql.connect(**mysql_conn_kwargs(settings.database_url))


async def ensure_conversation(conversation_id: str, user_id: str, title: str) -> None:
    """
    @notice Inserts the session row once; no-op when switched off.
    @dev `INSERT IGNORE`, so an existing row is left as it is.
    @param conversation_id Thread id, used as `ai_conversations.id`.
    @param user_id Owner of the conversation.
    @param title Conversation title, cut to 120 characters.
    @throws Exception Any database error, after a rollback.
    """
    if not settings.database_url:
        return
    conn = await _connect()
    try:
        # aiomysql connections default to autocommit=False: manage it here.
        await conn.begin()
        try:
            async with conn.cursor() as cur:
                await cur.execute(
                    'INSERT IGNORE INTO `ai_conversations`'
                    ' (`id`, `userId`, `title`, `createdAt`, `updatedAt`)'
                    " VALUES (%s, %s, %s, NOW(), NOW())",
                    (conversation_id, user_id, title[:120]),
                )
            await conn.commit()
        except Exception:
            await conn.rollback()
            raise
    finally:
        conn.close()


async def append_message(
    conversation_id: str, role: str, content: str, model: str | None = None
) -> None:
    """
    @notice Appends one row to `ai_messages` and bumps `lastMessageAt`.
    @dev Tool rows are skipped; both writes run in one transaction.
    @param conversation_id Thread id the message belongs to.
    @param role LangChain message type, mapped by `to_db_role`.
    @param content Message text.
    @param model Model id for assistant rows; None otherwise.
    @throws Exception Any database error, after a rollback.
    """
    if not settings.database_url:
        return
    db_role = to_db_role(role)
    if db_role is None:
        return
    conn = await _connect()
    try:
        await conn.begin()
        try:
            async with conn.cursor() as cur:
                await cur.execute(
                    'INSERT INTO `ai_messages`'
                    ' (`id`, `conversationId`, `role`, `content`, `model`, `createdAt`)'
                    ' VALUES (%s, %s, %s, %s, %s, NOW())',
                    (_new_id(), conversation_id, db_role, content, model),
                )
                await cur.execute(
                    'UPDATE `ai_conversations` SET `lastMessageAt` = NOW(), `updatedAt` = NOW()'
                    ' WHERE `id` = %s',
                    (conversation_id,),
                )
            await conn.commit()
        except Exception:
            await conn.rollback()
            raise
    finally:
        conn.close()


async def load_history(conversation_id: str) -> list:
    """
    @notice Loads the stored rows of one conversation, oldest first.
    @dev A refused or missing database is the same as "off": the history route
    @dev then falls back to the checkpointer. `sync_turn` already treats that
    @dev failure as non-fatal; this read used to 500 instead.
    @dev Only a failed connect is treated as "off"; an error from the query
    @dev itself still propagates.
    @param conversation_id Thread id.
    @return `[{"role": "human" | "ai" | "system", "content"}]`; [] when off.
    """
    if not settings.database_url:
        return []
    back = {"USER": "human", "ASSISTANT": "ai", "SYSTEM": "system"}
    try:
        conn = await _connect()
    except Exception as exc:
        logger.warning("history read skipped: %s", exc)
        return []
    try:
        async with conn.cursor() as cur:
            await cur.execute(
                'SELECT `role`, `content` FROM `ai_messages`'
                ' WHERE `conversationId` = %s ORDER BY `createdAt` ASC',
                (conversation_id,),
            )
            rows = await cur.fetchall()
    finally:
        conn.close()
    return [{"role": back.get(r[0], "unknown"), "content": r[1]} for r in rows]


async def sync_turn(
    conversation_id: str, user_id: str, user_message: str, answer: str
) -> None:
    """
    @notice Mirrors one finished turn (user + assistant).
    @dev Warns and continues on failure, so chat itself never breaks.
    @param conversation_id Thread id.
    @param user_id Owner, used when the conversation row is created.
    @param user_message The user's text; empty on a resumed turn (then the row
      title is "(resumed turn)" and no user row is written).
    @param answer The final answer; skipped when empty.
    """
    if not settings.database_url:
        return
    try:
        await ensure_conversation(conversation_id, user_id, user_message or "(resumed turn)")
        if user_message:
            await append_message(conversation_id, "human", user_message)
        if answer:
            await append_message(conversation_id, "ai", answer, settings.ai_model)
    except Exception as exc:
        logger.warning("history mirror skipped: %s", exc)
