"""
@title Nego tool tests
@notice Read history + approved send (mocked HTTP).
"""

from unittest import mock

from langgraph.checkpoint.memory import InMemorySaver
from langchain_core.messages import HumanMessage

from app.agent.graph import build_graph
from app.agent.tools import read_conversation, send_chat_message
from app.core.errors import ToolError
from tests.base_test import BaseAgentTest, StatefulFakeChatModel, canned_answer, canned_tool_call


class FakeResp:
    """@notice Minimal httpx response double."""

    def __init__(self, payload, status=200):
        """
        @notice Store payload and status.
        @param payload Body `json()` returns.
        @param status HTTP status; 400 and above make `raise_for_status()` fail.
        """
        self._payload = payload
        self._status = status

    def raise_for_status(self):
        """
        @notice Fail on 4xx/5xx like httpx does.
        @throws RuntimeError On a status of 400 or more.
        """
        if self._status >= 400:
            raise RuntimeError(f"HTTP {self._status}")

    def json(self):
        """@notice Return the canned payload."""
        return self._payload


class NegoToolTest(BaseAgentTest):
    """
    @notice read_conversation passes history through; send posts as the state
    @notice user.
    """

    def test_read_returns_history(self):
        """@notice History payload reaches the model untouched."""
        with mock.patch(
            "app.agent.tools.chat.chat.server_get",
            return_value=FakeResp({"status": "ok", "items": [{"text": "nego 100rb?"}]}),
        ):
            # `user_id` from graph state is required: the server's membership
            # gate needs `userId`, so without it the call was a 400.
            out = read_conversation.invoke(
                {"conversation_id": "c1", "state": {"user_id": "u-1"}}
            )
        self.assertIn("nego 100rb?", out)

    def test_read_refuses_without_a_session_user(self):
        """@notice No session user must never reach the network."""
        with mock.patch("app.agent.tools.chat.chat.server_get") as call:
            out = read_conversation.invoke({"conversation_id": "c1", "state": {}})
        self.assertIn("No user in session", out)
        call.assert_not_called()

    def test_read_failure_is_tool_error(self):
        """@notice Transport failures surface as ToolError."""
        with mock.patch(
            "app.agent.tools.chat.chat.server_get", side_effect=ConnectionError("down")
        ):
            with self.assertRaises(ToolError):
                read_conversation.invoke(
                    {"conversation_id": "c1", "state": {"user_id": "u-1"}}
                )

    def test_send_guards_empty_and_userless(self):
        """
        @notice Empty text and missing users never hit the network.
        @dev Only the empty-text case is exercised here; the user-less send is
        @dev covered in tests/graph/test_approval_identity.py and
        @dev tests/security/test_outbound_auth.py.
        """
        with mock.patch(
            "app.agent.tools.chat.chat.server_post",
            side_effect=AssertionError("must not call"),
        ):
            out = send_chat_message.invoke(
                {"conversation_id": "c1", "text": "  ",
                 "state": {"user_id": "u1"}}
            )
            self.assertIn("Empty message", out)

    def test_send_posts_as_state_user(self):
        """@notice Approved sends POST senderId from graph state (never invented)."""
        seen = {}

        def fake_post(url, **kwargs):
            """
            @notice Capture the outgoing payload.
            @return An ok response carrying message "m1".
            """
            seen.update(kwargs.get("json", {}))
            return FakeResp({"status": "ok", "item": {"id": "m1"}})

        with mock.patch("app.agent.tools.chat.chat.server_post", side_effect=fake_post):
            out = send_chat_message.invoke(
                {"conversation_id": "c1", "text": "deal 100rb",
                 "state": {"user_id": "u9"}}
            )
        self.assertEqual(seen.get("senderId"), "u9")
        self.assertIn("ok", out)


class NegoApprovalTest(BaseAgentTest):
    """@notice send_chat_message pauses for approval like any sensitive tool."""

    async def test_send_needs_approval(self):
        """@notice Interrupt names the tool; the payload is untouched."""
        fake = StatefulFakeChatModel(
            responses=[
                canned_tool_call("send_chat_message",
                                 {"conversation_id": "c1", "text": "deal?"}),
                canned_answer("dikirim"),
            ]
        )
        graph = build_graph(InMemorySaver(), llm=fake)
        outs = await self.loop(graph, [("send", "tawarkan deal"), ("approve", True)])
        self.assertIn("needs_approval", outs[0])
        self.assertEqual(
            outs[0]["needs_approval"][0]["pending_tools"][0]["name"],
            "send_chat_message",
        )
