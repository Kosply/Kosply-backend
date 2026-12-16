"""
@title Agent base test kit
@notice Stateful fake LLM (no real AI) + loop runner shared by the tests.
@dev `StatefulFakeChatModel` pops canned `AIMessage`s in order, so multi-turn
@dev scenarios are deterministic. `BaseAgentTest.loop()` feeds steps to ONE
@dev compiled graph on ONE thread_id — that is the "loop test": it exercises
@dev memory + resume across turns, not just single shots.
@dev Step shapes:
@dev - `("send", text)` ......... one user turn -> `{"answer": str}` or
@dev   `{"needs_approval": [...]}`.
@dev - `("approve", True/False)`  resume a pending interrupt -> same outcome shape.
"""

import os
import unittest

# Dummy key for every test module (import order independent): the lifespan
# constructs the lazy real model at boot but never calls it.
os.environ.setdefault("OPENAI_API_KEY", "test-dummy-key")

from pydantic import Field

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from app.agent.graph import build_graph


def canned_answer(text: str) -> AIMessage:
    """
    @notice Fake assistant reply (no tool call).
    @param text The reply content.
    @return An `AIMessage` with that content and no tool calls.
    """
    return AIMessage(content=text)


def canned_tool_call(name: str, args: dict, call_id: str = "call-1") -> AIMessage:
    """
    @notice Fake assistant turn that calls one tool.
    @param name Tool name, e.g. "request_seller_contact".
    @param args Tool arguments.
    @param call_id Tool-call id the resulting ToolMessage answers to.
    @return An empty-content `AIMessage` carrying that single tool call.
    """
    return AIMessage(
        content="",
        tool_calls=[{"name": name, "args": args, "id": call_id, "type": "tool_call"}],
    )


class StatefulFakeChatModel(BaseChatModel):
    """
    @notice Stateful fake: pops canned responses in order (no network, no key).
    @dev Once the canned list is empty it answers "empty" instead of raising.
    """

    # @dev Canned replies, consumed front to back.
    responses: list
    # @dev Every message list the model received, one entry per call.
    seen_inputs: list = Field(default_factory=list)

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        """
        @notice Pop the next canned reply and record the received input.
        @param messages The prompt the graph sent; appended to `seen_inputs`.
        @param stop Unused.
        @param run_manager Unused.
        @return A one-generation `ChatResult`; "empty" once the replies run out.
        """
        self.seen_inputs.append(list(messages))
        msg = self.responses.pop(0) if self.responses else AIMessage(content="empty")
        return ChatResult(generations=[ChatGeneration(message=msg)])

    @property
    def _llm_type(self) -> str:
        """@notice Fake model identifier (appears in traces)."""
        return "stateful-fake"

    def bind_tools(self, tools, **kwargs):
        """
        @notice Accept tool binding and return self (tools are faked too).
        @dev The canned replies decide which tools get called, so `tools` is
        @dev ignored.
        @return This same fake.
        """
        return self


class BaseAgentTest(unittest.IsolatedAsyncioTestCase):
    """@notice Base class: graph factory + loop runner. Subclasses fill RESPONSES."""

    # @notice Canned replies `make_graph()` uses when none are passed.
    RESPONSES: list = []
    # @notice Thread id `_config()` / `loop()` use when none is given.
    THREAD_ID = "test-thread"

    @staticmethod
    def reset_sse():
        """
        @notice Drop sse-starlette's global exit event (it binds to the first loop).
        @dev Each test here runs on a fresh event loop; without reset, the second
        @dev SSE test reuses an Event from a closed loop and crashes.
        """
        from sse_starlette.sse import AppStatus

        AppStatus.should_exit_event = None

    def make_graph(self, responses=None):
        """
        @notice Compile a fresh graph on InMemorySaver with the stateful fake.
        @dev The fake is kept on `self.fake_model` so a test can inspect what it
        @dev received.
        @param responses Canned replies; defaults to the class's `RESPONSES`.
        @return The compiled graph.
        """
        fake = StatefulFakeChatModel(
            responses=list(responses if responses is not None else self.RESPONSES)
        )
        # Listing tests assert the photos reached this same fake.
        self.fake_model = fake
        return build_graph(InMemorySaver(), llm=fake)

    def _config(self, thread=None) -> dict:
        """
        @notice LangGraph config pointing at one resume thread.
        @param thread Thread id; defaults to `THREAD_ID`.
        @return `{"configurable": {"thread_id": ...}}`.
        """
        return {"configurable": {"thread_id": thread or self.THREAD_ID}}

    def mount_graph(self, graph):
        """
        @notice Point the shared app at a ready graph + fresh semaphore and saver.
        @dev Replaces `graph`, `inflight` (50 slots), `waiters` (200 slots) and
        @dev `saver` (a new InMemorySaver) on the shipped app's `state`.
        @param graph The compiled graph to serve.
        @return The same graph.
        """
        import asyncio

        from langgraph.checkpoint.memory import InMemorySaver

        from app.main import app

        app.state.graph = graph
        app.state.inflight = asyncio.Semaphore(50)
        app.state.waiters = asyncio.Semaphore(200)
        app.state.saver = InMemorySaver()
        return graph

    def mount_fake(self, responses=None):
        """
        @notice Point the shared app at a fake graph + fresh semaphore.
        @param responses Canned replies for the fake model.
        @return The mounted graph.
        """
        return self.mount_graph(self.make_graph(responses))

    async def loop(self, graph, steps, thread=None, role="UNKNOWN") -> list:
        """
        @notice Run loop steps on one thread. Returns one outcome per step.
        @param graph The compiled graph.
        @param steps `("send", text)` / `("approve", bool)` tuples (see the
          module header).
        @param thread Thread id; defaults to `THREAD_ID`.
        @param role `user_role` sent with every "send" step.
        @return One `{"answer": str}` or `{"needs_approval": [...]}` per step;
          "answer" is the latest non-empty AI message.
        @throws ValueError On an unknown step kind.
        """
        outcomes = []
        config = self._config(thread)
        for kind, payload in steps:
            if kind == "send":
                result = await graph.ainvoke(
                    {
                        "messages": [HumanMessage(content=payload)],
                        "user_id": "u-test",
                        "user_role": role,
                    },
                    config,
                )
            elif kind == "approve":
                result = await graph.ainvoke(
                    Command(resume="approve" if payload else "reject"), config
                )
            else:
                raise ValueError(f"unknown step: {kind}")
            if isinstance(result, dict) and result.get("__interrupt__"):
                outcomes.append(
                    {"needs_approval": [i.value for i in result["__interrupt__"]]}
                )
            else:
                texts = [
                    m.content
                    for m in reversed(result.get("messages", []))
                    if getattr(m, "type", "") == "ai" and m.content
                ]
                outcomes.append({"answer": texts[0] if texts else ""})
        return outcomes
