"""Route tests for POST /api/shutdown/<key>.

commands.shutdown and app.poller.burst are patched in every test, so nothing can
leave the process. The poller is never started.
"""
import subprocess
import unittest
from unittest import mock

from tests.test_boot_api import call  # sets DASHBOARD_ENV=dev before importing app

import app
import commands


class ShutdownRouteTest(unittest.TestCase):
    def setUp(self):
        self.shutdown = mock.patch.object(commands, "shutdown").start()
        self.burst = mock.patch.object(app.poller, "burst").start()
        self.addCleanup(mock.patch.stopall)

    def test_each_machine_is_shut_down_and_burst_polled(self):
        for key in ("p53", "bs"):
            with self.subTest(key=key):
                self.shutdown.reset_mock()
                self.burst.reset_mock()
                status, body, _ = call("POST", "/api/shutdown/" + key, {})
                self.assertEqual((status, body), (200, {"ok": True}))
                self.shutdown.assert_called_once_with(key)
                self.burst.assert_called_once_with(key)

    def test_failed_command_is_a_json_500_without_burst(self):
        for error in (
            subprocess.CalledProcessError(255, ["ssh"]),
            subprocess.TimeoutExpired(["ssh"], 10),
            OSError("no ssh"),
        ):
            with self.subTest(error=type(error).__name__):
                self.shutdown.side_effect = error
                status, body, headers = call("POST", "/api/shutdown/bs", {})
                self.assertEqual(status, 500)
                self.assertEqual(body, {"ok": False, "error": str(error)})
                self.assertTrue(headers["content-type"].startswith("application/json"))
                self.burst.assert_not_called()

    def test_unknown_machine_is_404(self):
        status, _, _ = call("POST", "/api/shutdown/xx", {})
        self.assertEqual(status, 404)
        self.shutdown.assert_not_called()

    def test_wrong_content_type_is_415(self):
        for content_type in ("text/plain", "application/x-www-form-urlencoded", None):
            with self.subTest(content_type=content_type):
                status, _, _ = call("POST", "/api/shutdown/bs", b"{}", content_type=content_type)
                self.assertEqual(status, 415)
        self.shutdown.assert_not_called()

    def test_get_does_not_shut_down(self):
        status, _, _ = call("GET", "/api/shutdown/bs")
        self.assertEqual(status, 405)
        self.shutdown.assert_not_called()


if __name__ == "__main__":
    unittest.main()
