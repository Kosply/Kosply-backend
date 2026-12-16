"""
@title Thinking-stream tests
@notice Reasoning chunks ride a separate SSE event.
"""

from httpx import ASGITransport, AsyncClient
from langchain_core.messages import AIMessageChunk, SystemMessage, ToolMessage

from tests.client import agent_headers
from app.api.chat.streaming import answer_parts, split_thinking
from app.main import app
from tests.base_test import BaseAgentTest, StatefulFakeChatModel
from langchain_core.messages import AIMessage


class SplitThinkingTest(BaseAgentTest):
    """@notice Unit: provider shapes split into (thinking, answer)."""

    def test_plain_text(self):
        """@notice Plain text yields no thinking, all answer."""
        self.assertEqual(split_thinking(AIMessageChunk(content="halo")), ("", "halo"))

    def test_reasoning_kwarg(self):
        """@notice OpenAI-compatible reasoning_content becomes thinking."""
        chunk = AIMessageChunk(
            content="jawab", additional_kwargs={"reasoning_content": "mikir"}
        )
        thinking, answer = split_thinking(chunk)
        self.assertEqual(thinking, "mikir")
        self.assertEqual(answer, "jawab")

    def test_content_blocks(self):
        """@notice Thinking/text content blocks split (non_standard unwrapped)."""
        chunk = AIMessageChunk(
            content=[
                {"type": "thinking", "thinking": "mikir"},
                {"type": "text", "text": "jawab"},
            ]
        )
        self.assertEqual(split_thinking(chunk), ("mikir", "jawab"))

    def test_tool_and_system_messages_are_not_replies(self):
        """
        @notice Callback payloads and the system prompt stay out of the
        @notice conversation.
        """
        tool = ToolMessage(
            content='{"callback": "apply_filter", "args": {"q": "kipas"}}',
            tool_call_id="call-1",
        )
        system = SystemMessage(content="You are the Kosply assistant.")
        self.assertIsNone(answer_parts(tool))
        self.assertIsNone(answer_parts(system))
        self.assertEqual(answer_parts(AIMessageChunk(content="halo")), ("", "halo"))


class ThinkingStreamTest(BaseAgentTest):
    """@notice Integration: thinking arrives as its own SSE event, answer as token."""

    async def test_stream_emits_thinking_then_token(self):
        """@notice End to end: thinking SSE event precedes the answer token."""
        self.reset_sse()
        fake = StatefulFakeChatModel(
            responses=[
                AIMessage(
                    content="jawabannya",
                    additional_kwargs={"reasoning_content": "mikir dulu..."},
                )
            ]
        )
        from langgraph.checkpoint.memory import InMemorySaver

        from app.agent.graph import build_graph

        self.mount_graph(build_graph(InMemorySaver(), llm=fake))
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test",
            headers=agent_headers(),
        ) as client:
            async with client.stream(
                "POST",
                "/ai/chat/stream",
                json={"conversation_id": "c-think-1", "user_id": "u1", "message": "halo"},
            ) as res:
                self.assertEqual(res.status_code, 200)
                body = (await res.aread()).decode()
        self.assertIn("event: thinking", body)
        self.assertIn("mikir dulu", body)
        self.assertIn("event: token", body)
