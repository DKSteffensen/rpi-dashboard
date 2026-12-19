"""Route tests for the v0.3 Pi API: headless wake, boot claim, status.headless.

DASHBOARD_ENV=dev is set before importing commands/app; commands.wake and
app.poller.burst are patched in every route test, so no test can send a WoL.
The poller is never started.
"""
import io
import json
import os
import unittest
from unittest import mock

os.environ["DASHBOARD_ENV"] = "dev"

import app  # noqa: E402
import bootflag  # noqa: E402
import commands  # noqa: E402


def call(method, path, body=None, content_type="application/json"):
    """Call the Bottle app in-process. body: None, bytes, or a JSON-able value."""
    if body is None:
        raw = b""
    elif isinstance(body, bytes):
        raw = body
    else:
        raw = json.dumps(body).encode()
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "QUERY_STRING": "",
        "SERVER_NAME": "test",
        "SERVER_PORT": "80",
        "SERVER_PROTOCOL": "HTTP/1.1",
        "wsgi.version": (1, 0),
        "wsgi.url_scheme": "http",
        "wsgi.input": io.BytesIO(raw),
        "wsgi.errors": io.StringIO(),
        "wsgi.multithread": True,
        "wsgi.multiprocess": False,
        "wsgi.run_once": False,
        "CONTENT_LENGTH": str(len(raw)),
    }
    if content_type is not None:
        environ["CONTENT_TYPE"] = content_type
    captured = {}

    def start_response(status, headers, exc_info=None):
        captured["status"] = int(status.split()[0])
        captured["headers"] = {k.lower(): v for k, v in headers}

    text = b"".join(app.app(environ, start_response)).decode("utf-8", "replace")
    try:
        parsed = json.loads(text)
    except ValueError:
        parsed = text
    return captured["status"], parsed, captured["headers"]


class RouteTest(unittest.TestCase):
    def setUp(self):
        bootflag._flags.clear()
        self.wake = mock.patch.object(commands, "wake").start()
        self.burst = mock.patch.object(app.poller, "burst").start()
        self.addCleanup(mock.patch.stopall)

    def assert_json_400(self, status, body, headers, error):
        self.assertEqual(status, 400)
        self.assertEqual(body, {"ok": False, "error": error})
        self.assertTrue(headers.get("content-type", "").startswith("application/json"))

    # design 5
    def test_headless_on_p53_rejected(self):
        status, body, headers = call("POST", "/api/wake/p53", {"mode": "headless"})
        self.assert_json_400(status, body, headers, "headless not supported")
        self.wake.assert_not_called()
        self.assertNotIn("p53", bootflag._flags)

    # design 6
    def test_bad_mode_bodies(self):
        for raw in (b'{"mode":"sleep"}', b"[]", b"not json"):
            with self.subTest(body=raw):
                bootflag._flags.clear()
                status, body, headers = call("POST", "/api/wake/bs", raw)
                self.assert_json_400(status, body, headers, "bad mode")
                self.wake.assert_not_called()
                self.assertEqual(bootflag.claim("bs", 0.0), "desktop")

    # design 7
    def test_desktop_wake_with_empty_object_and_empty_body(self):
        for raw in (b"{}", b""):
            with self.subTest(body=raw):
                self.wake.reset_mock()
                status, body, _ = call("POST", "/api/wake/bs", raw)
                self.assertEqual(status, 200)
                self.assertEqual(body, {"ok": True})
                self.wake.assert_called_once_with("bs")
                self.assertNotIn("bs", bootflag._flags)

    # design 8
    def test_wake_raises_clears_flag(self):
        self.wake.side_effect = RuntimeError("wol failed")
        status, body, _ = call("POST", "/api/wake/bs", {"mode": "headless"})
        self.assertEqual(status, 500)
        self.assertEqual(body, {"ok": False, "error": "wol failed"})
        self.assertEqual(bootflag.claim("bs", 0.0), "desktop")

    # design 9
    def test_boot_route_guards(self):
        status, _, _ = call("POST", "/api/boot/bs", b"{}", content_type="text/plain")
        self.assertEqual(status, 415)
        status, _, _ = call("POST", "/api/boot/xx", b"{}")
        self.assertEqual(status, 404)
        status, body, _ = call("POST", "/api/boot/bs", b"not json")
        self.assertEqual(status, 200)
        self.assertEqual(body, {"ok": True, "mode": "desktop"})

    # design 10
    def test_status_has_headless(self):
        snap = {k: {"online": False, "checked_at": 1} for k in commands.MACHINES}
        with mock.patch.object(app.poller, "snapshot", return_value=snap):
            status, body, _ = call("GET", "/api/status")
        self.assertEqual(status, 200)
        self.assertIs(body["bs"]["headless"], True)
        self.assertIs(body["p53"]["headless"], False)

    def test_headless_wake_then_claims(self):
        status, body, _ = call("POST", "/api/wake/bs", {"mode": "headless"})
        self.assertEqual((status, body), (200, {"ok": True}))
        self.wake.assert_called_once_with("bs")
        self.burst.assert_called_once_with("bs")
        status, body, _ = call("POST", "/api/boot/bs", b"{}")
        self.assertEqual((status, body), (200, {"ok": True, "mode": "headless"}))
        status, body, _ = call("POST", "/api/boot/bs", b"")
        self.assertEqual((status, body), (200, {"ok": True, "mode": "desktop"}))

    def test_headless_then_desktop_wake(self):
        call("POST", "/api/wake/bs", {"mode": "headless"})
        call("POST", "/api/wake/bs", {"mode": "desktop"})
        _, body, _ = call("POST", "/api/boot/bs", b"{}")
        self.assertEqual(body, {"ok": True, "mode": "desktop"})

    def test_desktop_mode_on_p53_ok(self):
        status, body, _ = call("POST", "/api/wake/p53", {"mode": "desktop"})
        self.assertEqual((status, body), (200, {"ok": True}))
        self.wake.assert_called_once_with("p53")

    def test_wake_without_json_content_type(self):
        status, _, _ = call("POST", "/api/wake/bs", b"{}", content_type="text/plain")
        self.assertEqual(status, 415)
        self.wake.assert_not_called()

    def test_flag_set_before_wake(self):
        seen = []
        self.wake.side_effect = lambda key: seen.append("bs" in bootflag._flags)
        status, _, _ = call("POST", "/api/wake/bs", {"mode": "headless"})
        self.assertEqual(status, 200)
        self.assertEqual(seen, [True])

    def test_routes_use_monotonic_clock(self):
        for claim_at, expected in ((1121.0, "desktop"), (1120.0, "headless")):
            with self.subTest(claim_at=claim_at):
                bootflag._flags.clear()
                with mock.patch.object(app.time, "monotonic", return_value=1000.0):
                    call("POST", "/api/wake/bs", {"mode": "headless"})
                with mock.patch.object(app.time, "monotonic", return_value=claim_at):
                    _, body, _ = call("POST", "/api/boot/bs", b"{}")
                self.assertEqual(body, {"ok": True, "mode": expected})


if __name__ == "__main__":
    unittest.main()
