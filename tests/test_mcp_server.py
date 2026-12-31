"""Tests for pangolin/mcp_server.py. Run: python3 -m unittest discover -s tests"""

import os
import sys
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pangolin"))

import mcp_server  # noqa: E402

TEST_ENV = {
    "PANGOLIN_API_URL": "https://pangolin.invalid/v1",
    "PANGOLIN_API_KEY": "test-key",
}


class _RequestBuilt(BaseException):
    """Stops the call before any network access and carries the request URL."""


def _fake_request(url, *args, **kwargs):
    raise _RequestBuilt(url)


class ListPrivateResourcesTest(unittest.TestCase):
    def _requested_url(self, args):
        with mock.patch.dict(os.environ, TEST_ENV), mock.patch(
            "urllib.request.Request", _fake_request
        ):
            with self.assertRaises(_RequestBuilt) as ctx:
                mcp_server._dispatch_tool("list_private_resources", args)
        return urllib.parse.urlsplit(ctx.exception.args[0])

    def test_sends_page_and_page_size(self):
        url = self._requested_url({"orgId": "org1", "page": 2, "pageSize": 50})
        self.assertEqual(url.path, "/v1/org/org1/private-resources")
        self.assertEqual(
            urllib.parse.parse_qs(url.query), {"page": ["2"], "pageSize": ["50"]}
        )

    def test_org_id_only_sends_no_query(self):
        url = self._requested_url({"orgId": "org1"})
        self.assertEqual(url.path, "/v1/org/org1/private-resources")
        self.assertEqual(url.query, "")


if __name__ == "__main__":
    unittest.main()
