"""The Pi app serves requests in threads: a slow shutdown must not freeze the rest.

Runs the real server class on a free loopback port. commands.wake/shutdown and the
poller are patched, so nothing can leave the process.
"""
import http.client
import json
import os
import threading
import unittest
from unittest import mock
from wsgiref.simple_server import WSGIRequestHandler, make_server

os.environ["DASHBOARD_ENV"] = "dev"

import app  # noqa: E402
import bootflag  # noqa: E402
import commands  # noqa: E402

WAIT = 5  # seconds before a stuck test gives up


class QuietHandler(WSGIRequestHandler):
    def log_message(self, *args):
        pass


class ThreadedServerTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(mock.patch.stopall)
        bootflag._flags.clear()
        self.addCleanup(bootflag._flags.clear)
        snap = {k: {"online": True, "checked_at": 1} for k in commands.MACHINES}
        mock.patch.object(app.poller, "snapshot", return_value=snap).start()
        mock.patch.object(app.poller, "burst").start()
        self.wake = mock.patch.object(commands, "wake").start()

        # Every shutdown records its key, then blocks until released.
        self.release = threading.Event()
        self.entered = threading.Semaphore(0)
        self.running = []

        def slow_shutdown(key):
            self.running.append(key)
            self.entered.release()
            self.release.wait(WAIT)

        mock.patch.object(commands, "shutdown", side_effect=slow_shutdown).start()

        # Take the server class from the app's own start-up, so the test follows production.
        with mock.patch.object(app.app, "run") as run, mock.patch.object(
            app.poller, "start"
        ) as self.poller_start, mock.patch.dict(os.environ, {"BOTTLE_CHILD": "true"}):
            app.main()
        server_class = run.call_args.kwargs["server_class"]
        self.server = make_server("127.0.0.1", 0, app.app, server_class, QuietHandler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.release.set)

    def request(self, method, path, body=None, timeout=WAIT):
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=timeout)
        try:
            conn.request(method, path, body, {"Content-Type": "application/json"})
            res = conn.getresponse()
            return res.status, json.loads(res.read())
        finally:
            conn.close()

    def post_in_background(self, path, body="{}"):
        result = []
        thread = threading.Thread(
            target=lambda: result.append(self.request("POST", path, body, timeout=2 * WAIT)), daemon=True
        )
        thread.start()
        return thread, result

    def test_other_requests_are_answered_during_a_slow_shutdown(self):
        thread, result = self.post_in_background("/api/shutdown/bs")
        self.assertTrue(self.entered.acquire(timeout=WAIT))
        self.assertEqual(self.request("GET", "/api/status", timeout=2)[0], 200)
        self.assertEqual(self.request("GET", "/api/health", timeout=2)[0], 200)
        self.assertEqual(
            self.request("POST", "/api/boot/bs", "{}", timeout=2), (200, {"ok": True, "mode": "desktop"})
        )
        self.assertEqual(result, [], "the shutdown finished too early to prove anything")
        self.release.set()
        thread.join(WAIT)
        self.assertEqual(result, [(200, {"ok": True})])

    def test_the_other_machine_can_be_controlled_during_a_slow_shutdown(self):
        self.post_in_background("/api/shutdown/bs")
        self.assertTrue(self.entered.acquire(timeout=WAIT))
        self.assertEqual(self.request("POST", "/api/wake/p53", "{}", timeout=2), (200, {"ok": True}))

    def test_actions_on_one_machine_run_one_at_a_time(self):
        first, _ = self.post_in_background("/api/shutdown/bs")
        self.assertTrue(self.entered.acquire(timeout=WAIT))
        second, _ = self.post_in_background("/api/shutdown/bs")
        wake, _ = self.post_in_background("/api/wake/bs")
        self.assertFalse(self.entered.acquire(timeout=0.5), "two shutdowns of bs ran at once")
        self.wake.assert_not_called()
        self.release.set()
        for thread in (first, second, wake):
            thread.join(WAIT)
        self.assertEqual(self.running, ["bs", "bs"])
        self.wake.assert_called_once_with("bs")

    def test_startup_starts_the_poller(self):
        self.poller_start.assert_called_once_with()

    def test_a_failed_action_does_not_lock_the_machine(self):
        self.wake.side_effect = RuntimeError("wol failed")
        self.assertEqual(self.request("POST", "/api/wake/bs", "{}")[0], 500)
        self.wake.side_effect = None
        self.assertEqual(self.request("POST", "/api/wake/bs", "{}", timeout=2)[0], 200)


if __name__ == "__main__":
    unittest.main()
