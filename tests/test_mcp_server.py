"""Protocol tests for pangolin/mcp_server.py over stdio. No network or API key needed.

Run with: python3 -m unittest discover -s tests
"""

import json
import subprocess
import sys
import unittest
from pathlib import Path

SERVER = Path(__file__).resolve().parent.parent / "pangolin" / "mcp_server.py"
MODERN = "2026-07-28"
VERSION_KEY = "io.modelcontextprotocol/protocolVersion"


def rpc(*requests):
    """Send (method, params) pairs to one server process and return its responses."""
    lines = [
        json.dumps({"jsonrpc": "2.0", "id": i, "method": method, "params": params})
        for i, (method, params) in enumerate(requests, 1)
    ]
    proc = subprocess.run(
        [sys.executable, str(SERVER)],
        input="\n".join(lines) + "\n",
        capture_output=True,
        encoding="utf-8",
        timeout=30,
        check=True,
    )
    return [json.loads(line) for line in proc.stdout.splitlines()]


def meta(version):
    return {
        "_meta": {
            VERSION_KEY: version,
            "io.modelcontextprotocol/clientInfo": {"name": "test", "version": "1.0.0"},
            "io.modelcontextprotocol/clientCapabilities": {},
        }
    }


class ProtocolTest(unittest.TestCase):
    def test_initialize_negotiates_version(self):
        unknown, known, modern, discover = rpc(
            ("initialize", {"protocolVersion": "1900-01-01"}),
            ("initialize", {"protocolVersion": "2025-03-26"}),
            ("initialize", {"protocolVersion": MODERN}),
            ("server/discover", meta(MODERN)),
        )
        supported = discover["result"]["supportedVersions"]
        self.assertIn(unknown["result"]["protocolVersion"], supported)
        self.assertEqual(unknown["result"]["protocolVersion"], "2025-11-25")
        self.assertEqual(known["result"]["protocolVersion"], "2025-03-26")
        self.assertEqual(modern["result"]["protocolVersion"], "2025-11-25")

    def test_discover(self):
        (response,) = rpc(("server/discover", meta(MODERN)))
        result = response["result"]
        self.assertEqual(result["resultType"], "complete")
        self.assertIn(MODERN, result["supportedVersions"])
        self.assertIn("tools", result["capabilities"])
        self.assertEqual(
            result["_meta"]["io.modelcontextprotocol/serverInfo"]["name"], "pangolin-api"
        )

    def test_unsupported_version_is_rejected(self):
        rejected, discover = rpc(
            ("tools/list", meta("1900-01-01")),
            ("server/discover", meta(MODERN)),
        )
        error = rejected["error"]
        self.assertEqual(error["code"], -32022)
        self.assertEqual(error["data"]["requested"], "1900-01-01")
        self.assertEqual(error["data"]["supported"], discover["result"]["supportedVersions"])

    def test_tools_list_is_the_same_in_both_eras(self):
        _, legacy = rpc(
            ("initialize", {"protocolVersion": "2025-11-25"}),
            ("tools/list", {}),
        )
        (modern,) = rpc(("tools/list", meta(MODERN)))
        self.assertTrue(legacy["result"]["tools"])
        self.assertEqual(legacy["result"]["tools"], modern["result"]["tools"])
        self.assertNotIn("resultType", legacy["result"])
        self.assertEqual(modern["result"]["resultType"], "complete")

    def test_ping_is_handshake_era_only(self):
        legacy, modern = rpc(("ping", {}), ("ping", meta(MODERN)))
        self.assertEqual(legacy["result"], {})
        self.assertEqual(modern["error"]["code"], -32601)


if __name__ == "__main__":
    unittest.main()
