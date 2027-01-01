"""Tests for ai.mock and the dev-only mock endpoint. Pre-written with task T4 (mock) and T5 (endpoint): workers must not edit.

ai.mock has the same functions as the two clients (status, start, stop, list_models, load, unload),
plus reset(scenario) and force_error(code). Transitions are evaluated against time.monotonic()
when a function is called (no threads), with durations in START_SECONDS and LOAD_SECONDS.
"""
import time
import unittest
from unittest import mock

from ai import config
from ai import mock as m
from ai import status as st

FAST = 0.3


def wait():
    time.sleep(FAST * 3)


class MockBase(unittest.TestCase):
    def setUp(self):
        for name in ("START_SECONDS", "LOAD_SECONDS"):
            p = mock.patch.object(m, name, FAST)
            p.start()
            self.addCleanup(p.stop)
        m.reset("default")
        self.addCleanup(m.reset, "default")

    def units(self):
        return m.status()["units"]

    def running(self):
        return [x for x in (m.list_models() or []) if x["state"] in ("loaded", "loading", "sleeping")]


class Defaults(MockBase):
    def test_scenarios(self):
        self.assertEqual(m.SCENARIOS, ("default", "gaming", "not_ready", "headless"))

    def test_default_scenario(self):
        raw = m.status()
        self.assertEqual(raw["units"], {"llama": "active", "comfyui@5070": "active",
                                        "comfyui@2070": "inactive", "chatterbox": "inactive",
                                        "ace-music": "inactive", "yue2-groove": "inactive"})
        self.assertEqual({g["uuid"] for g in raw["gpus"]}, {g["uuid"] for g in config.GPUS})
        run = self.running()
        self.assertEqual(len(run), 1)
        self.assertEqual(run[0]["state"], "loaded")
        self.assertEqual(run[0]["gpus"], ["5070"])
        self.assertGreaterEqual(len(m.list_models()), 3)

    def test_output_builds_a_valid_status(self):
        s = st.build_status(m.status(), m.list_models(), config, "2026-12-17T00:00:00Z")
        self.assertEqual([g["key"] for g in s["gpus"]], [g["key"] for g in config.GPUS])
        g5070 = s["gpus"][0]
        self.assertIn("llama", g5070["units"])
        self.assertIn("comfyui@5070", g5070["units"])
        self.assertLessEqual(g5070["vram_used_mib"], g5070["vram_total_mib"])

    def test_models_follow_config_keys(self):
        keys = {g["key"] for g in config.GPUS}
        for x in m.list_models():
            self.assertTrue(set(x["gpus"]) <= keys)


class Transitions(MockBase):
    def test_start(self):
        self.assertEqual(m.start("chatterbox"), {"ok": True})
        self.assertEqual(self.units()["chatterbox"], "activating")
        wait()
        self.assertEqual(self.units()["chatterbox"], "active")

    def test_stop(self):
        self.assertEqual(m.stop("comfyui@5070"), {"ok": True})
        self.assertEqual(self.units()["comfyui@5070"], "deactivating")
        wait()
        self.assertEqual(self.units()["comfyui@5070"], "inactive")

    def test_start_active_and_stop_inactive_are_ok(self):
        self.assertEqual(m.start("llama"), {"ok": True})
        self.assertEqual(m.stop("chatterbox"), {"ok": True})
        wait()
        self.assertEqual(self.units()["llama"], "active")
        self.assertEqual(self.units()["chatterbox"], "inactive")

    def test_unknown_unit(self):
        self.assertEqual(m.start("nginx")["error"], "unknown_unit")

    def test_stop_llama_hides_models(self):
        m.stop("llama")
        wait()
        self.assertIsNone(m.list_models())
        self.assertEqual(m.load("x")["error"], "llama_not_running")

    def test_load_replaces(self):
        old = self.running()[0]["id"]
        other = next(x["id"] for x in m.list_models() if x["id"] != old)
        self.assertEqual(m.load(other), {"ok": True})
        states = {x["id"]: x["state"] for x in m.list_models()}
        self.assertEqual(states[other], "loading")
        self.assertEqual(states[old], "unloaded")
        wait()
        self.assertEqual([x["id"] for x in self.running()], [other])
        self.assertEqual(self.running()[0]["state"], "loaded")

    def test_load_running_is_already_running(self):
        cur = self.running()[0]["id"]
        self.assertEqual(m.load(cur)["error"], "already_running")

    def test_load_unknown(self):
        self.assertEqual(m.load("no-such-model")["error"], "unknown_model")

    def test_unload(self):
        cur = self.running()[0]["id"]
        self.assertEqual(m.unload(cur), {"ok": True})
        self.assertEqual(self.running(), [])
        self.assertEqual(m.unload(cur), {"ok": True})  # idempotent
        self.assertEqual(m.unload("no-such-model")["error"], "unknown_model")


class Scenarios(MockBase):
    def test_not_ready(self):
        m.reset("not_ready")
        self.assertIsNone(m.status())
        self.assertEqual(m.start("llama")["error"], "not_ready")

    def test_gaming(self):
        m.reset("gaming")
        raw = m.status()
        self.assertTrue(all(v == "inactive" for v in raw["units"].values()))
        self.assertIsNone(m.list_models())
        s = st.build_status(raw, None, config, "2026-12-17T00:00:00Z")
        self.assertGreater(s["gpus"][0]["other_mib"], 0)
        self.assertEqual(s["gpus"][0]["units"], [])

    def test_unknown_scenario_raises(self):
        with self.assertRaises(ValueError):
            m.reset("nope")

    def test_force_error_once(self):
        for code in ("not_ready", "unknown_unit", "unknown_model", "llama_not_running",
                     "already_running", "busy", "failed"):
            m.reset("default")
            m.force_error(code)
            r = m.start("chatterbox")
            self.assertEqual((r["ok"], r["error"]), (False, code))
            self.assertEqual(m.start("chatterbox"), {"ok": True})

    def test_force_error_applies_to_load(self):
        m.force_error("busy")
        other = next(x["id"] for x in m.list_models() if x["state"] == "unloaded")
        self.assertEqual(m.load(other)["error"], "busy")


class ImportScenario(unittest.TestCase):
    def test_env_scenario_at_import(self):
        import os
        import subprocess
        import sys
        lab_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        code = "from ai import mock; print(mock.status() is None)"
        out = subprocess.run([sys.executable, "-c", code], cwd=lab_dir, capture_output=True, text=True,
                             env={**os.environ, "LAB_MOCK_SCENARIO": "not_ready"}, timeout=20)
        self.assertEqual(out.stdout.strip(), "True", out.stderr)


class Constants(unittest.TestCase):
    def test_timings(self):
        self.assertEqual((m.START_SECONDS, m.LOAD_SECONDS), (1.5, 2.5))


class DevEndpoint(unittest.TestCase):
    """POST /api/lab/dev/mock (T5): only when ENV != "prod"."""

    def setUp(self):
        import app as lab
        self.lab = lab
        from tests._helpers import call
        self.call = call
        for obj, name, val in ((lab, "wrapper", m), (lab, "router", m)):
            p = mock.patch.object(obj, name, val)
            p.start()
            self.addCleanup(p.stop)
        m.reset("default")
        self.addCleanup(m.reset, "default")
        lab.clear_cache()
        self.addCleanup(lab.clear_cache)

    def test_set_scenario(self):
        code, body = self.call(self.lab.app, "POST", "/api/lab/dev/mock", {"scenario": "not_ready"})
        self.assertEqual((code, body), (200, {"ok": True}))
        self.assertIs(self.lab.get_status()["reachable"], False)

    def test_force_error(self):
        code, _ = self.call(self.lab.app, "POST", "/api/lab/dev/mock", {"force_error": "busy"})
        self.assertEqual(code, 200)
        code, body = self.call(self.lab.app, "POST", "/api/lab/ai/services/chatterbox/start", {})
        self.assertEqual((code, body["error"]), (409, "busy"))

    def test_bad_input_400(self):
        for b in ({"scenario": "nope"}, {"force_error": "nope"}, {}):
            code, body = self.call(self.lab.app, "POST", "/api/lab/dev/mock", b)
            self.assertEqual(code, 400, b)

    def test_hidden_in_prod(self):
        with mock.patch.object(self.lab, "ENV", "prod"):
            code, _ = self.call(self.lab.app, "POST", "/api/lab/dev/mock", {"scenario": "gaming"})
        self.assertEqual(code, 404)


if __name__ == "__main__":
    unittest.main()
