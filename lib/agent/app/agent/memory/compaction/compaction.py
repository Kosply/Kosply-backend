"""
@title Context compaction
@notice Shrinks long histories so small-window models survive.
@dev When a thread grows past message/token budgets, older turns are
@dev summarized into one `SystemMessage` and the originals are dropped via
@dev `RemoveMessage` (plus `REMOVE_ALL_MESSAGES`). Recent turns always stay
@dev verbatim, so resume quality holds while token usage stays bounded.
@dev The drop itself happens in the graph's `agent` node.
"""

from langchain_core.messages import HumanMessage, SystemMessage

# @notice Instruction sent to the model, followed by the transcript to condense.
SUMMARIZE_PROMPT = (
    "Summarize this conversation history for continuation. "
    "Preserve: the user's goal, key facts and decisions, pending items, "
    "and open questions. Be concise (under 300 words).\n\nHistory:\n"
)

# @notice Message id of the summary, so it can be recognised in the history.
SUMMARY_ID = "context-summary"

# @dev Tokenizer cache: None = not loaded yet, False = tiktoken unavailable.
_tokenizer = None


def get_tokenizer():
    """
    @notice The cl100k tokenizer, loaded once.
    @dev A failed import is cached too, so it is not retried every call.
    @return The tiktoken encoding, or None when tiktoken is missing (callers
      fall back to a heuristic).
    """
    global _tokenizer
    if _tokenizer is None:
        try:
            import tiktoken

            _tokenizer = tiktoken.get_encoding("cl100k_base")
        except Exception:
            _tokenizer = False
    return _tokenizer or None


def count_tokens(messages: list) -> int:
    """
    @notice Token count of the messages' content.
    @dev Real count via tiktoken; ~chars/4 without it. Non-string content
    @dev (content blocks) is counted on its `str()`.
    @param messages Messages to count.
    @return Total tokens, rounded down.
    """
    tokenizer = get_tokenizer()
    total = 0
    for message in messages:
        content = getattr(message, "content", "")
        text = content if isinstance(content, str) else str(content)
        total += len(tokenizer.encode(text)) if tokenizer else len(text) / 4
    return int(total)


def estimate_tokens(messages: list) -> int:
    """
    @notice Alias of `count_tokens`, kept for callers (now tokenizer-backed).
    @param messages Messages to count.
    @return Total tokens.
    """
    return count_tokens(messages)


def needs_compaction(messages: list, *, max_messages: int,
                     threshold_pct: float, context_total: int) -> bool:
    """
    @notice True past the message cap or past threshold % of the total window.
    @param messages Current history.
    @param max_messages Message count that triggers compaction when exceeded.
    @param threshold_pct Percentage of `context_total` that triggers it.
    @param context_total Model window in tokens; <= 0 disables the token check.
    @return Whether the history should be compacted now.
    """
    if len(messages) > max_messages:
        return True
    if context_total <= 0:
        return False
    return count_tokens(messages) > context_total * threshold_pct / 100


async def summarize_history(old_messages: list, llm) -> SystemMessage:
    """
    @notice Condenses older turns into one system message.
    @dev Rolling: an earlier summary is part of `old_messages`, so summaries
    @dev re-summarize.
    @param old_messages Messages to condense, rendered as `type: content` lines.
    @param llm Chat model to call.
    @return SystemMessage with id `SUMMARY_ID`, headed with the message count.
    """
    transcript = "\n".join(
        f"{getattr(m, 'type', 'msg')}: {getattr(m, 'content', '')}" for m in old_messages
    )
    out = await llm.ainvoke([HumanMessage(content=SUMMARIZE_PROMPT + transcript)])
    text = out.content if isinstance(out.content, str) else str(out.content)
    return SystemMessage(
        content=f"[Compacted context — summary of {len(old_messages)} earlier messages]\n{text}",
        id=SUMMARY_ID,
    )
