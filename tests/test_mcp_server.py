"""Tests for the Pangolin MCP server. Run: python3 -m unittest discover -s tests"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pangolin"))

import mcp_server  # noqa: E402

PAGINATED_TOOLS = {
    "list_sites": "/org/acme/sites",
    "list_private_resources": "/org/acme/private-resources",
}


class PaginationTest(unittest.TestCase):
    def test_schema_offers_optional_pagination(self) -> None:
        schemas = {t["name"]: t["inputSchema"] for t in mcp_server.TOOLS}
        for name in PAGINATED_TOOLS:
            with self.subTest(tool=name):
                for key in ("page", "pageSize"):
                    self.assertEqual(schemas[name]["properties"][key]["type"], "integer")
                self.assertEqual(schemas[name]["required"], ["orgId"])

    def test_forwards_page_and_page_size(self) -> None:
        for name, path in PAGINATED_TOOLS.items():
            with self.subTest(tool=name), mock.patch.object(mcp_server, "_api_request") as api:
                mcp_server._dispatch_tool(name, {"orgId": "acme", "page": 2, "pageSize": 50})
                api.assert_called_once_with("GET", path, query={"page": 2, "pageSize": 50})

    def test_works_without_pagination_arguments(self) -> None:
        for name, path in PAGINATED_TOOLS.items():
            with self.subTest(tool=name), mock.patch.object(mcp_server, "_api_request") as api:
                mcp_server._dispatch_tool(name, {"orgId": "acme"})
                # _api_request drops None values, so no query string is sent.
                api.assert_called_once_with("GET", path, query={"page": None, "pageSize": None})


if __name__ == "__main__":
    unittest.main()
