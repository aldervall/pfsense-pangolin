"""Unit tests for pangolin/mcp_server.py. Run: python3 -m unittest discover -s tests"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pangolin"))
import mcp_server as pg  # noqa: E402


def _fake_api_request(method: str, path: str, query: Any = None, body: Any = None) -> Any:
    if path == "/org/test-org/private-resources":
        return {"data": {"siteResources": [{"siteResourceId": 1, "name": "nas"}]}}
    return {"data": {}}


class AuditOrgTest(unittest.TestCase):
    def test_counts_private_resources(self) -> None:
        with mock.patch.object(pg, "_api_request", side_effect=_fake_api_request):
            result = pg._audit_org("test-org")
        self.assertEqual(result["counts"]["privateResources"], 1)
        self.assertEqual(result["counts"]["publicResources"], 0)


if __name__ == "__main__":
    unittest.main()
