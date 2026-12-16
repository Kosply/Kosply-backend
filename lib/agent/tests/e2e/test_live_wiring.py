"""
@title Live wiring tests
@notice Live wiring proof: agent tools against a real server + seeded DB.
@dev Opt-in only (needs network + data), so the default suite stays hermetic:
@dev     E2E_LIVE=1 KOSPLY_SERVER_URL=http://localhost:3100 \\
@dev       .venv/bin/python -m pytest tests/e2e -v
@dev Requires: server booted with DATABASE_URL + `npm run seed` in lib/db.
"""

import os

from tests.base_test import BaseAgentTest

# @notice True when the live wiring run is opted in (`E2E_LIVE=1`).
LIVE = os.getenv("E2E_LIVE") == "1"


class LiveWiringTest(BaseAgentTest):
    """@notice Agent -> server -> db paths return real data (seeded fixtures)."""

    def _require_live(self):
        """@notice Skip unless `E2E_LIVE=1` (needs a live, seeded server)."""
        if not LIVE:
            self.skipTest("set E2E_LIVE=1 with a live seeded server")

    def test_search_returns_seed(self):
        """@notice Catalog search finds the seeded fan."""
        self._require_live()
        from app.agent.tools.catalog import search_catalog

        self.assertIn("Kipas", search_catalog.invoke({"query": "kipas"}))

    def test_unknown_product_is_tool_error(self):
        """@notice Server 404 surfaces as ToolError (no silent fallback)."""
        self._require_live()
        from app.core.errors import ToolError
        from app.agent.tools.catalog import get_product_detail

        with self.assertRaises(ToolError):
            get_product_detail.invoke({"product_id": "does-not-exist"})
