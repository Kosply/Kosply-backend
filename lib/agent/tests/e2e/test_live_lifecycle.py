"""
@title Live lifecycle tests
@notice Live lifecycle test with a REAL model (no fakes).
@dev Covers the whole loop on one thread: message -> tool answer -> interrupt
@dev -> resume(approve) -> fresh instance -> follow-up from persisted memory.
@dev Opt-in only (costs real model calls + needs live infra):
@dev     E2E_LIVE_AI=1 KOSPLY_SERVER_URL=http://localhost:3100 \\
@dev       .venv/bin/python -m pytest tests/e2e/test_live_lifecycle.py -v
@dev Requires: server booted with DATABASE_URL (+ seeded dev-product-1),
@dev agent DATABASE_URL for the MySQL checkpointer, and model credentials
@dev (OPENAI_API_KEY / base URL in lib/agent/.env).
"""

import asyncio
import os
import time

import httpx
from langchain.chat_models import init_chat_model
from langchain_core.messages import HumanMessage
from langgraph.types import Command

from app.agent.graph import build_graph
from app.agent.memory import create_saver
from app.api.shared import _wait_for_resolution
from app.core.config import settings
from tests.base_test import BaseAgentTest

# @notice Hard ceiling, in seconds, on one live graph turn or wait result.
CALL_TIMEOUT_S = 180.0
# @notice The 25-minute approval-wait budget, in seconds.
WAIT_BUDGET_S = 1500.0


class LiveTestCase(BaseAgentTest):
    """
    @notice Live base that reuses ONE event loop for the whole class.
    @dev The provider SDK keeps its HTTP transport bound to the loop that made
    @dev the first call, so `IsolatedAsyncioTestCase`'s per-test loop would hand
    @dev the second live test a dead loop ("Event loop is closed"). Production
    @dev runs a single long-lived loop, so a class-scoped `asyncio.Runner`
    @dev mirrors reality. Live bodies are coroutines; the test methods are thin
    @dev `run()` wrappers.
    """

    # @dev The class-wide loop: opened in setUpClass, closed in tearDownClass.
    _runner = None

    @classmethod
    def setUpClass(cls):
        """@notice Open the class-wide `asyncio.Runner`."""
        super().setUpClass()
        cls._runner = asyncio.Runner()

    @classmethod
    def tearDownClass(cls):
        """@notice Close the class-wide runner, if one was opened."""
        if cls._runner is not None:
            cls._runner.close()
            cls._runner = None
        super().tearDownClass()

    def run_async(self, coro):
        """
        @notice Run one coroutine on the class-wide loop.
        @param coro The live test body.
        @return Whatever the coroutine returns.
        """
        return self._runner.run(coro)


class LiveLifecycleTest(LiveTestCase):
    """@notice Full lifecycle against live server + live model + MySQL memory."""

    def _require_live(self):
        """
        @notice Skip unless opted in; fail when the live infra is missing.
        @dev Skips without `E2E_LIVE_AI=1`. Once opted in, an unreachable
        @dev `/api/health` or an empty `DATABASE_URL` is a failure, not a skip.
        @return True when the live run may proceed.
        """
        if os.getenv("E2E_LIVE_AI") != "1":
            self.skipTest("set E2E_LIVE_AI=1 (needs live server, DB, model)")
        try:
            res = httpx.get(f"{settings.kosply_server_url}/api/health", timeout=5.0)
            res.raise_for_status()
        except Exception as exc:
            self.fail(f"live server unreachable at {settings.kosply_server_url}: {exc}")
        if not settings.database_url:
            self.fail("DATABASE_URL is required for the MySQL checkpointer")
        return True

    def _register_temp_user(self):
        """
        @notice Create a throwaway user through the real register endpoint.
        @return The `user` object of the 201 response.
        @throws AssertionError When registration does not answer 201.
        """
        tag = f"lc{int(time.time() * 1000)}"
        res = httpx.post(
            f"{settings.kosply_server_url}/api/auth/register",
            json={"email": f"{tag}@kosply.test", "username": tag, "name": "Cycle",
                  "password": "secret123", "universitas": "U", "programStudi": "P"},
            timeout=15.0,
        )
        assert res.status_code == 201, res.text
        return res.json()["user"]

    def _cleanup_user(self, email):
        """
        @notice Delete the temp user (cascades conversations, messages, resets).
        @dev Deletes straight from MySQL through the agent's `DATABASE_URL`.
        @param email The temp user's email.
        """
        import pymysql

        from app.core.config import mysql_conn_kwargs

        kwargs = mysql_conn_kwargs(settings.database_url)
        # pymysql renamed `db` to `database`; pass the current name to stay
        # warning-free.
        kwargs["database"] = kwargs.pop("db")
        conn = pymysql.connect(**kwargs)
        try:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM `users` WHERE `email` = %s", (email,))
            conn.commit()
        finally:
            conn.close()

    async def _invoke(self, graph, payload, thread):
        """
        @notice One graph turn with a hard ceiling (hung models fail, never hang).
        @param graph The compiled graph.
        @param payload Turn input, or a resume `Command`.
        @param thread Thread id.
        @return The graph's result for this turn.
        @throws TimeoutError After `CALL_TIMEOUT_S` seconds.
        """
        return await asyncio.wait_for(
            graph.ainvoke(payload, {"configurable": {"thread_id": thread}}),
            timeout=CALL_TIMEOUT_S,
        )

    def test_full_lifecycle(self):
        """
        @notice message -> tool -> interrupt -> approve -> fresh instance
        @notice remembers.
        """
        self.run_async(self._full_lifecycle())

    async def _full_lifecycle(self):
        """
        @notice Live body of `test_full_lifecycle`.
        @dev Four phases on one thread: a catalog turn (must call
        @dev `search_catalog`), a sensitive turn (must pause on
        @dev `request_seller_contact`), approve (must complete), then a fresh
        @dev saver + graph that must still answer from persisted memory.
        @dev The temp user is deleted even when a phase fails.
        """
        self._require_live()

        thread = f"e2e-ai-{int(time.time())}"
        email = None
        user = None
        saver, close_saver = await create_saver()
        try:
            user = self._register_temp_user()
            email = user["email"]
            llm = init_chat_model(settings.ai_model)
            graph = build_graph(saver, llm=llm)

            # 1. Catalog turn: model should call search_catalog, answer from it.
            first = await self._invoke(
                graph,
                {"messages": [HumanMessage(content="cari kipas angin second di bawah 200 ribu")],
                 "user_id": user["id"], "user_role": "BUYER"},
                thread,
            )
            tool_names = [c.get("name") for m in first.get("messages", [])
                          for c in (getattr(m, "tool_calls", None) or [])]
            self.assertIn("search_catalog", tool_names,
                          "model must use the catalog tool for product search")
            answer = next((m.content for m in reversed(first.get("messages", []))
                           if getattr(m, "type", "") == "ai" and m.content), "")
            self.assertIn("kipas", answer.lower(),
                          "answer must come from live catalog data")

            # 2. Sensitive turn: model should request approval, graph must pause.
            second = await self._invoke(
                graph,
                {"messages": [HumanMessage(
                    content="hubungi seller produk dev-product-1 untuk saya, pesannya: halo masih ada?")],
                 "user_id": user["id"], "user_role": "BUYER"},
                thread,
            )
            self.assertIn("__interrupt__", second, "sensitive tool must pause for approval")
            pending = second["__interrupt__"][0].value["pending_tools"]
            self.assertEqual(pending[0]["name"], "request_seller_contact")

            # 3. Approve: tool POSTs to the live server, turn completes.
            third = await self._invoke(graph, Command(resume="approve"), thread)
            self.assertNotIn("__interrupt__", third, "no chained interrupt expected")
            final = next((m.content for m in reversed(third.get("messages", []))
                          if getattr(m, "type", "") == "ai" and m.content), "")
            self.assertTrue(final.strip(), "approved turn must produce an answer")
        finally:
            await close_saver(None, None, None)
            if email:
                self._cleanup_user(email)

        # 4. Fresh instance, same thread: persisted memory answers the follow-up.
        self.assertIsNotNone(user, "earlier phases must succeed first")
        saver2, close2 = await create_saver()
        try:
            graph2 = build_graph(saver2, llm=init_chat_model(settings.ai_model))
            fourth = await self._invoke(
                graph2,
                {"messages": [HumanMessage(content="oke, makasih infonya")],
                 "user_id": user["id"], "user_role": "BUYER"},
                thread,
            )
            closing = next((m.content for m in reversed(fourth.get("messages", []))
                            if getattr(m, "type", "") == "ai" and m.content), "")
            self.assertTrue(closing.strip(), "resumed session must answer on a fresh instance")
        finally:
            await close2(None, None, None)

    def test_approval_wait_resolves_early(self):
        """
        @notice 25-minute budget: an answer at ~2s resolves with leftovers left.
        @dev Mirrors the phone flow: request -> `409 needs_approval` -> open
        @dev `GET /ai/wait/{id}` (app in background) -> user taps approve ->
        @dev wait returns `resolved` with most of the budget untouched.
        """
        self.run_async(self._approval_wait_resolves_early())

    async def _approval_wait_resolves_early(self):
        """
        @notice Live body of `test_approval_wait_resolves_early`.
        @dev Pauses on a sensitive tool, starts `_wait_for_resolution`, approves
        @dev 2 s later, then expects more than 1400 s of the budget left.
        """
        self._require_live()

        thread = f"e2e-wait-{int(time.time())}"
        email = None
        saver, close_saver = await create_saver()
        try:
            user = self._register_temp_user()
            email = user["email"]
            graph = build_graph(saver, llm=init_chat_model(settings.ai_model))

            paused = await self._invoke(
                graph,
                {"messages": [HumanMessage(
                    content="hubungi seller produk dev-product-1 untuk saya, pesannya: halo masih ada?")],
                 "user_id": user["id"], "user_role": "BUYER"},
                thread,
            )
            self.assertIn("__interrupt__", paused, "sensitive tool must pause for approval")

            waiter = asyncio.create_task(
                _wait_for_resolution(graph, thread, WAIT_BUDGET_S)
            )
            await asyncio.sleep(2.0)
            await self._invoke(graph, Command(resume="approve"), thread)
            out = await asyncio.wait_for(waiter, timeout=CALL_TIMEOUT_S)
        finally:
            await close_saver(None, None, None)
            if email:
                self._cleanup_user(email)

        self.assertEqual(out["status"], "resolved", out)
        self.assertTrue(out["answer"].strip(), "resolved wait must carry the answer")
        self.assertGreater(out["remainingS"], 1400,
                           "most of the 25-minute budget must survive an early answer")
