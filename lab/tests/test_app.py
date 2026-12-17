"""Tests for lab/app.py: routes, error mapping and the status cache. Pre-written with task T5: workers must not edit.

app.py exposes: `app` (the Bottle instance), `wrapper` and `router` (the client modules or the mock),
`config` (ai.config), `get_status()` and `clear_cache()`. The tests swap wrapper/router/config.
"""
import threading
import time
import unittest
from types import SimpleNamespace
from unittest import mock

import app as lab
from tests._helpers import TEST_CONFIG, call, wrapper_raw

MODELS = [{"id": "m1", "gpus": ["5070"], "state": "loaded"}]


def fakes(raw=None, models=MODELS):
    w = SimpleNamespace(status=mock.Mock(return_value=wrapper_raw() if raw is None else raw),
                        start=mock.Mock(return_value={"ok": True}),
                        stop=mock.Mock(return_value={"ok": True}))
    r = SimpleNamespace(list_models=mock.Mock(return_value=models),
                        load=mock.Mock(return_value={"ok": True}),
                        unload=mock.Mock(return_value={"ok": True}))
    return w, r


class Base(unittest.TestCase):
    raw = None
    unreachable = False

    def setUp(self):
        self.w, self.r = fakes(self.raw)
        if self.unreachable:
            self.w.status.return_value = None
        for name, val in (("wrapper", self.w), ("router", self.r), ("config", TEST_CONFIG)):
            p = mock.patch.object(lab, name, val)
            p.start()
            self.addCleanup(p.stop)
        lab.clear_cache()
        self.addCleanup(lab.clear_cache)

    def post(self, path, body=None):
        return call(lab.app, "POST", path, {} if body is None else body)


class Basics(Base):
    def test_health(self):
        code, body = call(lab.app, "GET", "/api/lab/health")
        self.assertEqual(code, 200)
        self.assertIs(body["ok"], True)
        self.assertIn(body["env"], ("dev", "prod"))
        self.assertIsInstance(body["commit"], str)

    def test_415_without_json_content_type(self):
        # design test 9
        for ctype in (None, "text/plain", "application/x-www-form-urlencoded"):
            code, body = call(lab.app, "POST", "/api/lab/ai/services/llama/start", b"{}", content_type=ctype)
            self.assertEqual(code, 415, ctype)
            self.assertEqual(body, {"ok": False, "error": "failed", "detail": "content-type"})
        self.w.start.assert_not_called()

    def test_json_charset_is_fine(self):
        code, _ = call(lab.app, "POST", "/api/lab/ai/services/llama/start", b"{}",
                       content_type="application/json; charset=utf-8")
        self.assertEqual(code, 200)

    def test_wrong_method_is_json(self):
        code, body = call(lab.app, "GET", "/api/lab/ai/services/llama/start")
        self.assertEqual(code, 405)
        self.assertIs(body["ok"], False)

    def test_raising_client_is_502_and_clears_cache(self):
        self.w.start.side_effect = RuntimeError("boom")
        lab.get_status()
        code, body = self.post("/api/lab/ai/services/llama/start")
        self.assertEqual((code, body["ok"], body["error"]), (502, False, "failed"))
        n = self.w.status.call_count
        lab.get_status()
        self.assertEqual(self.w.status.call_count, n + 1)

    def test_unknown_route_is_json(self):
        code, body = call(lab.app, "GET", "/api/lab/nope")
        self.assertEqual(code, 404)
        self.assertIsInstance(body, dict)
        self.assertIs(body["ok"], False)


class StatusRoute(Base):
    def test_status_shape(self):
        code, body = call(lab.app, "GET", "/api/lab/ai/status")
        self.assertEqual(code, 200)
        self.assertIs(body["reachable"], True)
        self.assertEqual(body["models"], MODELS)
        self.assertRegex(body["checked_at"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?Z$")
        self.assertEqual(len(body["services"]), 4)

    def test_llama_inactive_skips_router(self):
        # design test 2
        self.w.status.return_value = wrapper_raw(units={"llama": "inactive", "comfyui@5070": "inactive",
                                                        "comfyui@2070": "inactive", "chatterbox": "inactive"})
        body = lab.get_status()
        self.assertIsNone(body["models"])
        self.r.list_models.assert_not_called()

    def test_router_failure_gives_null_models(self):
        self.r.list_models.return_value = None
        self.assertIsNone(lab.get_status()["models"])

    def test_unreachable(self):
        # design test 1 (end to end)
        self.w.status.return_value = None
        body = lab.get_status()
        self.assertEqual((body["reachable"], body["gpus"], body["models"]), (False, [], None))
        self.assertTrue(all(s["state"] == "unknown" for s in body["services"]))
        self.r.list_models.assert_not_called()


class Cache(Base):
    def test_two_calls_within_2s_one_ssh(self):
        # design test 7
        lab.get_status()
        lab.get_status()
        self.assertEqual(self.w.status.call_count, 1)

    def test_cache_expires(self):
        lab.get_status()
        with mock.patch.object(lab, "CACHE_SECONDS", 0.05):
            time.sleep(0.1)
            lab.get_status()
        self.assertEqual(self.w.status.call_count, 2)

    def test_concurrent_calls_one_ssh(self):
        # design test 16
        def slow():
            time.sleep(0.3)
            return wrapper_raw()
        self.w.status.side_effect = slow
        results = []
        ts = [threading.Thread(target=lambda: results.append(lab.get_status())) for _ in range(3)]
        for t in ts:
            t.start()
        for t in ts:
            t.join(5)
        self.assertEqual(len(results), 3)
        self.assertEqual(self.w.status.call_count, 1)

    def test_clear_during_fetch_not_cached(self):
        # design test 17
        gate, entered = threading.Event(), threading.Event()

        def blocking():
            entered.set()
            gate.wait(5)
            return wrapper_raw()
        self.w.status.side_effect = blocking
        t = threading.Thread(target=lab.get_status)
        t.start()
        self.assertTrue(entered.wait(5))
        lab.clear_cache()
        gate.set()
        t.join(5)
        self.w.status.side_effect = None
        lab.get_status()
        self.assertEqual(self.w.status.call_count, 2)

    def test_action_clears_cache(self):
        # design test 24
        lab.get_status()
        code, _ = self.post("/api/lab/ai/services/comfyui@5070/start")
        self.assertEqual(code, 200)
        n = self.w.status.call_count
        lab.get_status()
        self.assertEqual(self.w.status.call_count, n + 1)

    def test_failed_action_clears_cache_too(self):
        self.r.load.return_value = {"ok": False, "error": "failed", "detail": "x"}
        lab.get_status()
        self.post("/api/lab/ai/models/load", {"model": "m1"})
        n = self.w.status.call_count
        lab.get_status()
        self.assertEqual(self.w.status.call_count, n + 1)


class Services(Base):
    def test_start_and_stop_ok(self):
        self.assertEqual(self.post("/api/lab/ai/services/comfyui@5070/start"), (200, {"ok": True}))
        self.w.start.assert_called_once_with("comfyui@5070")
        self.assertEqual(self.post("/api/lab/ai/services/llama/stop"), (200, {"ok": True}))
        self.w.stop.assert_called_once_with("llama")

    def test_unknown_unit_no_ssh(self):
        # design test 22
        code, body = self.post("/api/lab/ai/services/nginx/start")
        self.assertEqual((code, body["ok"], body["error"]), (400, False, "unknown_unit"))
        self.w.status.assert_not_called()
        self.w.start.assert_not_called()

    def test_wrapper_errors_map_to_http(self):
        cases = [("unknown_unit", 400), ("not_ready", 503), ("failed", 502)]
        for error, http in cases:
            lab.clear_cache()
            self.w.start.return_value = {"ok": False, "error": error, "detail": "d"}
            code, body = self.post("/api/lab/ai/services/llama/start")
            self.assertEqual((code, body["error"]), (http, error))


class NotReady(Base):
    unreachable = True

    def test_every_action_503(self):
        # design test 23
        for path, body in (("/api/lab/ai/services/llama/start", {}), ("/api/lab/ai/services/llama/stop", {}),
                           ("/api/lab/ai/models/load", {"model": "m1"}), ("/api/lab/ai/models/unload", {"model": "m1"})):
            code, out = self.post(path, body)
            self.assertEqual((code, out["ok"], out["error"]), (503, False, "not_ready"), path)
        self.w.start.assert_not_called()
        self.w.stop.assert_not_called()
        self.r.load.assert_not_called()
        self.r.unload.assert_not_called()

    def test_bad_model_body_is_400_before_status(self):
        code, out = call(lab.app, "POST", "/api/lab/ai/models/load", b"{}")
        self.assertEqual((code, out["error"]), (400, "unknown_model"))


class LlamaStopped(Base):
    raw = wrapper_raw(units={"llama": "inactive", "comfyui@5070": "active",
                             "comfyui@2070": "inactive", "chatterbox": "inactive"})

    def test_load_and_unload_409(self):
        # design test 10
        for path in ("/api/lab/ai/models/load", "/api/lab/ai/models/unload"):
            code, out = self.post(path, {"model": "m1"})
            self.assertEqual((code, out["error"]), (409, "llama_not_running"), path)
        self.r.load.assert_not_called()
        self.r.unload.assert_not_called()

    def test_services_still_work(self):
        # Start llama must be possible while llama is stopped.
        self.assertEqual(self.post("/api/lab/ai/services/llama/start"), (200, {"ok": True}))
        self.w.start.assert_called_once_with("llama")


class Models(Base):
    def test_load_and_unload_ok(self):
        self.assertEqual(self.post("/api/lab/ai/models/load", {"model": "m2"}), (200, {"ok": True}))
        self.r.load.assert_called_once_with("m2")
        self.assertEqual(self.post("/api/lab/ai/models/unload", {"model": "m1"}), (200, {"ok": True}))
        self.r.unload.assert_called_once_with("m1")

    def test_bad_body_is_unknown_model(self):
        for raw in (b"{}", b'{"model": ""}', b'{"model": 5}', b"not json", b"[]"):
            code, out = call(lab.app, "POST", "/api/lab/ai/models/load", raw)
            self.assertEqual((code, out["error"]), (400, "unknown_model"), raw)
        self.r.load.assert_not_called()

    def test_router_errors_map_to_http(self):
        cases = [("unknown_model", 400), ("already_running", 409), ("busy", 409),
                 ("llama_not_running", 409), ("failed", 502)]
        for error, http in cases:
            lab.clear_cache()
            self.r.load.return_value = {"ok": False, "error": error, "detail": "d"}
            code, body = self.post("/api/lab/ai/models/load", {"model": "m1"})
            self.assertEqual((code, body["error"]), (http, error))

    def test_failed_keeps_detail(self):
        self.r.unload.return_value = {"ok": False, "error": "failed", "detail": "boom"}
        code, body = self.post("/api/lab/ai/models/unload", {"model": "m1"})
        self.assertEqual((code, body), (502, {"ok": False, "error": "failed", "detail": "boom"}))


class Checked(Base):
    def test_checked_at_is_utc_now(self):
        from datetime import datetime, timezone
        body = lab.get_status()
        t = datetime.strptime(body["checked_at"][:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
        self.assertLess(abs((datetime.now(timezone.utc) - t).total_seconds()), 5)


class EnvSelection(unittest.TestCase):
    def test_mock_unless_prod(self):
        # Real clients only with DASHBOARD_ENV=prod; tests run without it.
        from ai import mock as ai_mock
        if lab.ENV != "prod":
            self.assertIs(lab.wrapper, ai_mock)
            self.assertIs(lab.router, ai_mock)


if __name__ == "__main__":
    unittest.main()
