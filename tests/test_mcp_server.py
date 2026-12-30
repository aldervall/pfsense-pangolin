"""Tests for pangolin/mcp_server.py. Run: python3 -m unittest discover -s tests"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pangolin"))

import mcp_server  # noqa: E402


def _target(target_id: int, site_id: int) -> dict[str, Any]:
    return {
        "targetId": target_id,
        "siteId": site_id,
        "ip": "127.0.0.1",
        "port": 8080,
        "method": "http",
        "path": None,
        "enabled": True,
    }


def _duplicate_targets(targets: list[dict[str, Any]]) -> list[dict[str, Any]]:
    def fake_api_request(method: str, path: str, query: Any = None, body: Any = None) -> Any:
        if path.endswith("/public-resources"):
            resource = {"resourceId": 1, "fullDomain": "app.example.com", "mode": "http", "enabled": True}
            return {"data": {"resources": [resource]}}
        if path.endswith("/targets"):
            return {"data": {"targets": targets}}
        return {"data": {}}

    with patch.object(mcp_server, "_api_request", side_effect=fake_api_request):
        return mcp_server._audit_org("test-org")["duplicateTargets"]


class AuditOrgDuplicateTargetsTest(unittest.TestCase):
    def test_same_address_on_different_sites_is_not_duplicate(self) -> None:
        self.assertEqual(_duplicate_targets([_target(1, 34), _target(2, 49)]), [])

    def test_same_address_on_same_site_is_duplicate(self) -> None:
        duplicates = _duplicate_targets([_target(1, 34), _target(2, 34)])
        self.assertEqual([(d["targetId"], d["duplicateOf"]) for d in duplicates], [(2, 1)])


if __name__ == "__main__":
    unittest.main()
