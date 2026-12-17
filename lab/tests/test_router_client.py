"""Tests for ai.router_client against a fake llama router. Pre-written with task T3: workers must not edit.

The client reads LAB_ROUTER_URL from os.environ on every call, and the CUDA index -> GpuKey
mapping from ai.config.GPUS at call time (the tests patch both).
"""
import json
import os
import socket
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

from ai import config, router_client
from tests._helpers import TEST_CONFIG


class FakeRouter:
    """routes: {(method, path_with_query): (status, body_dict, delay_s)}"""

    def __init__(self):
        self.routes = {}
        self.requests = []
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _go(self, method):
                n = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(n).decode() if n else ""
                outer.requests.append((method, self.path, body, self.headers.get("Content-Type")))
                status, payload, delay = outer.routes.get((method, self.path), (404, {"error": {"code": 404, "message": "File Not Found", "type": "not_found_error"}}, 0))
                if delay:
                    time.sleep(delay)
                raw = payload.encode() if isinstance(payload, str) else json.dumps(payload).encode()
                try:
                    self.send_response(status)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(raw)))
                    self.end_headers()
                    self.wfile.write(raw)
                except (BrokenPipeError, ConnectionResetError):
                    pass  # the client gave up (timeout tests)

            def do_GET(self):
                self._go("GET")

            def do_POST(self):
                self._go("POST")

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def entry(id, value="unloaded", args=None, source="preset", failed=None):
    st = {"value": value, "args": args if args is not None else ["llama-server", "--port", "0"]}
    if failed is not None:
        st["failed"] = failed
        st["exit_code"] = 1
    return {"id": id, "object": "model", "source": source, "status": st}


def err(code, message, typ="invalid_request_error"):
    return {"error": {"code": code, "message": message, "type": typ}}


class Base(unittest.TestCase):
    def setUp(self):
        self.r = FakeRouter()
        p1 = mock.patch.dict(os.environ, {"LAB_ROUTER_URL": self.r.url})
        p2 = mock.patch.object(config, "GPUS", TEST_CONFIG.GPUS)
        p1.start()
        p2.start()
        self.addCleanup(p1.stop)
        self.addCleanup(p2.stop)
        self.addCleanup(self.r.close)

    def models(self, *entries):
        self.r.routes[("GET", "/models")] = (200, {"object": "list", "data": list(entries)}, 0)
        return router_client.list_models()


class ListModels(Base):
    def test_device_parsing(self):
        # design tests 3 and 4
        out = self.models(
            entry("both", args=["llama-server", "--device", "CUDA0,CUDA1"]),
            entry("none-flag", args=["llama-server", "-c", "4096"]),
            entry("cpu", args=["llama-server", "--device", "none"]),
            entry("mmproj-only", args=["llama-server", "--mmproj-device", "CUDA1"]),
            entry("draft-only", args=["llama-server", "--device-draft", "CUDA1", "--device", "CUDA1"]),
            entry("lenient", args=["llama-server", "--device", " cuda1 , CUDA0 "]),
            entry("eq-form", args=["llama-server", "--device=CUDA1"]),
            entry("no-args", args=[]),
        )
        got = {m["id"]: m["gpus"] for m in out}
        self.assertEqual(got["both"], ["5070", "2070"])
        self.assertEqual(got["none-flag"], ["5070", "2070"])
        self.assertEqual(got["cpu"], [])
        self.assertEqual(got["mmproj-only"], ["5070", "2070"])
        self.assertEqual(got["draft-only"], ["2070"])
        self.assertEqual(got["lenient"], ["5070", "2070"])  # config order, not arg order
        self.assertEqual(got["eq-form"], ["2070"])
        self.assertEqual(got["no-args"], ["5070", "2070"])

    def test_ctx(self):
        # context per request = --ctx-size / --parallel (added 2026-12-17, see design changelog)
        out = self.models(
            entry("plain", args=["llama-server", "--ctx-size", "65536", "--parallel", "1"]),
            entry("short", args=["llama-server", "-c", "16384"]),
            entry("eq-form", args=["llama-server", "--ctx-size=49152"]),
            entry("slots", args=["llama-server", "--ctx-size", "98304", "--parallel", "3"]),
            entry("slots-short", args=["llama-server", "--ctx-size", "65536", "-np", "2"]),
            entry("auto", args=["llama-server", "--ctx-size", "0"]),
            entry("junk", args=["llama-server", "--ctx-size", "lots"]),
            entry("none", args=["llama-server", "--port", "0"]),
            entry("no-args", args=[]),
        )
        got = {m["id"]: m["ctx"] for m in out}
        self.assertEqual(got, {"plain": 65536, "short": 16384, "eq-form": 49152, "slots": 32768,
                               "slots-short": 32768, "auto": None, "junk": None, "none": None, "no-args": None})

    def test_states(self):
        # design test 5 and the state mapping table
        out = self.models(
            entry("a", "loaded"), entry("b", "loading"), entry("c", "sleeping"), entry("d", "unloaded"),
            entry("e", "unloaded", failed=True), entry("f", "downloading"), entry("g", "incomplete"),
            entry("h", "downloaded"), entry("i", "weird"), entry("j", "loaded", failed=True),
        )
        got = {m["id"]: m["state"] for m in out}
        self.assertEqual(got, {"a": "loaded", "b": "loading", "c": "sleeping", "d": "unloaded",
                               "e": "failed", "f": "unloaded", "g": "unloaded", "h": "unloaded",
                               "i": "unknown", "j": "failed"})

    def test_filtering_and_shape(self):
        # design test 6
        out = self.models(entry("keep", "loaded", ["llama-server", "--device", "CUDA0"]),
                          entry("default"), entry("cached", source="cache"),
                          entry("dir", source="models_dir"))
        self.assertEqual(out, [{"id": "keep", "gpus": ["5070"], "state": "loaded", "ctx": None}])

    def test_order_kept(self):
        out = self.models(entry("z"), entry("a"))
        self.assertEqual([m["id"] for m in out], ["z", "a"])

    def test_router_down_returns_none(self):
        self.r.close()
        self.assertIsNone(router_client.list_models())

    def test_slow_router_returns_none(self):
        self.r.routes[("GET", "/models")] = (200, {"data": []}, 3)
        t = time.monotonic()
        self.assertIsNone(router_client.list_models())
        self.assertLess(time.monotonic() - t, 2.9)

    def test_entries_without_status(self):
        out = self.models({"id": "bare", "source": "preset"}, entry("ok", "loaded"))
        self.assertEqual(out[0], {"id": "bare", "gpus": ["5070", "2070"], "state": "unknown", "ctx": None})
        self.assertEqual(out[1]["state"], "loaded")

    def test_bad_payload_returns_none(self):
        self.r.routes[("GET", "/models")] = (200, {"nope": 1}, 0)
        self.assertIsNone(router_client.list_models())
        self.r.routes[("GET", "/models")] = (500, err(500, "boom", "server_error"), 0)
        self.assertIsNone(router_client.list_models())


class Load(Base):
    def test_ok(self):
        self.r.routes[("POST", "/models/load")] = (200, {"success": True}, 0)
        self.assertEqual(router_client.load("m1"), {"ok": True})
        method, path, body, ctype = self.r.requests[-1]
        self.assertEqual(json.loads(body), {"model": "m1"})
        self.assertTrue(ctype.startswith("application/json"))

    def test_already_running(self):
        # design test 18
        self.r.routes[("POST", "/models/load")] = (400, err(400, "model 'm1' is already running"), 0)
        r = router_client.load("m1")
        self.assertEqual((r["ok"], r["error"]), (False, "already_running"))

    def test_limit_reached_is_busy(self):
        # design test 11
        self.r.routes[("POST", "/models/load")] = (500, err(500, "model limit reached, try again later", "server_error"), 0)
        r = router_client.load("m1")
        self.assertEqual((r["ok"], r["error"]), (False, "busy"))

    def test_unknown_model_404_file_not_found(self):
        # design test 19 (load): the real router answers 404 "File Not Found"
        self.r.routes[("POST", "/models/load")] = (404, err(404, "File Not Found", "not_found_error"), 0)
        r = router_client.load("nope")
        self.assertEqual((r["ok"], r["error"]), (False, "unknown_model"))

    def test_unknown_model_message(self):
        self.r.routes[("POST", "/models/load")] = (400, err(400, "model name=nope is not found"), 0)
        r = router_client.load("nope")
        self.assertEqual((r["ok"], r["error"]), (False, "unknown_model"))

    def test_other_error_is_failed_with_detail(self):
        self.r.routes[("POST", "/models/load")] = (500, err(500, "something odd", "server_error"), 0)
        r = router_client.load("m1")
        self.assertEqual((r["ok"], r["error"]), (False, "failed"))
        self.assertIn("something odd", r["detail"])

    def test_not_running_on_load_is_failed(self):
        self.r.routes[("POST", "/models/load")] = (400, err(400, "model is not running"), 0)
        r = router_client.load("m1")
        self.assertEqual((r["ok"], r["error"]), (False, "failed"))

    def test_html_error_body_is_failed(self):
        self.r.routes[("POST", "/models/load")] = (502, "<html>bad gateway</html>", 0)
        r = router_client.load("m1")
        self.assertEqual((r["ok"], r["error"]), (False, "failed"))

    def test_dropped_connection_never_raises(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        s.listen(5)
        port = s.getsockname()[1]
        stop = threading.Event()

        def drop():
            s.settimeout(0.2)
            while not stop.is_set():
                try:
                    c, _ = s.accept()
                except OSError:
                    continue
                c.close()
        t = threading.Thread(target=drop, daemon=True)
        t.start()
        try:
            with mock.patch.dict(os.environ, {"LAB_ROUTER_URL": f"http://127.0.0.1:{port}"}):
                r1 = router_client.load("m1")
                r2 = router_client.unload("m1")
                r3 = router_client.list_models()
        finally:
            stop.set()
            t.join(2)
            s.close()
        self.assertEqual((r1["ok"], r1["error"]), (False, "failed"))
        self.assertEqual((r2["ok"], r2["error"]), (False, "failed"))
        self.assertIsNone(r3)

    def test_timeout_is_failed_timeout(self):
        self.r.routes[("POST", "/models/load")] = (200, {"success": True}, 2)
        with mock.patch.object(router_client, "LOAD_TIMEOUT", 0.5):
            r = router_client.load("m1")
        self.assertEqual((r["ok"], r["error"], r["detail"]), (False, "failed", "timeout"))

    def test_timeout_constants(self):
        self.assertEqual((router_client.LIST_TIMEOUT, router_client.LOAD_TIMEOUT, router_client.UNLOAD_TIMEOUT),
                         (2, 60, 30))

    def test_connection_refused_is_llama_not_running(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        with mock.patch.dict(os.environ, {"LAB_ROUTER_URL": f"http://127.0.0.1:{port}"}):
            r = router_client.load("m1")
        self.assertEqual((r["ok"], r["error"]), (False, "llama_not_running"))


class Unload(Base):
    def test_ok_uses_wait(self):
        self.r.routes[("POST", "/models/unload?wait=1")] = (200, {"success": True}, 0)
        self.assertEqual(router_client.unload("m1"), {"ok": True})
        self.assertEqual(json.loads(self.r.requests[-1][2]), {"model": "m1"})

    def test_not_running_is_ok(self):
        # design test 20
        self.r.routes[("POST", "/models/unload?wait=1")] = (400, err(400, "model is not running"), 0)
        self.assertEqual(router_client.unload("m1"), {"ok": True})

    def test_unload_timeout(self):
        self.r.routes[("POST", "/models/unload?wait=1")] = (200, {"success": True}, 2)
        with mock.patch.object(router_client, "UNLOAD_TIMEOUT", 0.5):
            r = router_client.unload("m1")
        self.assertEqual((r["ok"], r["error"], r["detail"]), (False, "failed", "timeout"))

    def test_unknown_model_400(self):
        # design test 19 (unload)
        self.r.routes[("POST", "/models/unload?wait=1")] = (400, err(400, "model name=nope is not found"), 0)
        r = router_client.unload("nope")
        self.assertEqual((r["ok"], r["error"]), (False, "unknown_model"))


if __name__ == "__main__":
    unittest.main()
