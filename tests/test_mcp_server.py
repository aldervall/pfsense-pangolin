"""Protocol tests for pangolin/mcp_server.py, run over real stdio without network access."""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

SERVER = Path(__file__).resolve().parent.parent / "pangolin" / "mcp_server.py"
MODERN = "2026-07-28"
SERVER_INFO_KEY = "io.modelcontextprotocol/serverInfo"


def _meta(version: str) -> dict:
    return {
        "io.modelcontextprotocol/protocolVersion": version,
        "io.modelcontextprotocol/clientInfo": {"name": "test", "version": "1.0.0"},
        "io.modelcontextprotocol/clientCapabilities": {},
    }


def _request(req_id: int, method: str, **params) -> dict:
    return {"jsonrpc": "2.0", "id": req_id, "method": method, "params": params}


def _exchange(*messages: dict) -> list[dict]:
    proc = subprocess.run(
        [sys.executable, str(SERVER)],
        input="".join(json.dumps(m) + "\n" for m in messages),
        capture_output=True,
        encoding="utf-8",
        timeout=30,
        check=True,
    )
    return [json.loads(line) for line in proc.stdout.splitlines()]


class ModernProtocolTest(unittest.TestCase):
    def test_discover_without_initialize(self) -> None:
        (reply,) = _exchange(_request(1, "server/discover", _meta=_meta(MODERN)))
        result = reply["result"]
        self.assertEqual(result["resultType"], "complete")
        self.assertIn(MODERN, result["supportedVersions"])
        self.assertIn("tools", result["capabilities"])
        self.assertEqual(result["_meta"][SERVER_INFO_KEY]["name"], "pangolin-api")
        self.assertIn("ttlMs", result)
        self.assertIn("cacheScope", result)

    def test_tools_list(self) -> None:
        (reply,) = _exchange(_request(1, "tools/list", _meta=_meta(MODERN)))
        result = reply["result"]
        self.assertTrue(result["tools"])
        self.assertEqual(result["resultType"], "complete")
        self.assertIn(SERVER_INFO_KEY, result["_meta"])
        self.assertIn("ttlMs", result)
        self.assertIn("cacheScope", result)

    def test_tools_call_result_fields(self) -> None:
        # An invalid logType is rejected before any network request is made.
        (reply,) = _exchange(
            _request(
                1,
                "tools/call",
                name="get_logs",
                arguments={"orgId": "test", "logType": "invalid"},
                _meta=_meta(MODERN),
            )
        )
        self.assertTrue(reply["result"]["isError"])
        self.assertEqual(reply["result"]["resultType"], "complete")

    def test_unknown_version(self) -> None:
        (reply,) = _exchange(_request(1, "tools/list", _meta=_meta("1900-01-01")))
        self.assertEqual(reply["id"], 1)
        self.assertEqual(reply["error"]["code"], -32022)
        self.assertEqual(reply["error"]["data"]["requested"], "1900-01-01")
        self.assertIn(MODERN, reply["error"]["data"]["supported"])


class LegacyProtocolTest(unittest.TestCase):
    def test_handshake_then_tools_list(self) -> None:
        replies = _exchange(
            _request(
                1,
                "initialize",
                protocolVersion="2025-03-26",
                capabilities={},
                clientInfo={"name": "test", "version": "1.0.0"},
            ),
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            _request(2, "tools/list"),
        )
        self.assertEqual([r["id"] for r in replies], [1, 2])
        self.assertEqual(replies[0]["result"]["protocolVersion"], "2025-03-26")
        self.assertEqual(replies[0]["result"]["serverInfo"]["name"], "pangolin-api")
        self.assertEqual(set(replies[1]["result"]), {"tools"})
        self.assertTrue(replies[1]["result"]["tools"])

    def test_initialize_does_not_accept_modern_version(self) -> None:
        (reply,) = _exchange(_request(1, "initialize", protocolVersion=MODERN))
        self.assertEqual(reply["result"]["protocolVersion"], "2025-03-26")


if __name__ == "__main__":
    unittest.main()
