"""
@title History-store tests
@notice Role mapping + off-mode (stubbed settings).
"""

from types import SimpleNamespace
from unittest import mock

from app.agent.memory.history import history_store
from app.agent.memory import sync_turn, to_db_role
from tests.base_test import BaseAgentTest

# @notice Settings stub with no DATABASE_URL: the mirror's off mode.
OFF_SETTINGS = SimpleNamespace(database_url=None)


class HistoryStoreTest(BaseAgentTest):
    """@notice Shared-table mirror is best-effort: silent no-op without a database."""

    def test_role_mapping(self):
        """@notice Agent roles map to AiMessageRole; tool rows are skipped (None)."""
        self.assertEqual(to_db_role("human"), "USER")
        self.assertEqual(to_db_role("ai"), "ASSISTANT")
        self.assertEqual(to_db_role("system"), "SYSTEM")
        self.assertIsNone(to_db_role("tool"))

    async def test_sync_is_noop_without_database(self):
        """
        @notice Without DATABASE_URL the mirror silently does nothing (any local
        @notice .env).
        """
        with mock.patch.object(history_store, "settings", OFF_SETTINGS):
            self.assertIsNone(await sync_turn("c1", "u1", "halo", "hai"))
            self.assertEqual(await history_store.load_history("c1"), [])
