"""v0.3 lab tests: battlestation's desktop state and the Start/Stop GUI actions.

Design docs/v0.3-design.md, test cases 15-20, plus the T3 contract's extras.
Fakes only: no test makes an SSH call.
"""
import os
import subprocess
import time
import unittest
from types import SimpleNamespace
from unittest import mock

import app as lab
from ai import mock as m
from ai import status as st
from ai import wrapper_client
from tests._helpers import TEST_CONFIG, call, wrapper_raw

ENV = {"LAB_BS_HOST": "dakrist@192.0.2.1", "LAB_SSH_KEY": "/k/id", "LAB_KNOWN_HOSTS": "/k/known"}
FAST = 0.3


def done(code=0, out="", err=""):
    return subprocess.CompletedProcess(args=[], returncode=code, stdout=out, stderr=err)


def raw_with_gui(value):
    r = wrapper_raw()
    r["gui"] = value
    return r


class GuiMapping(unittest.TestCase):
    """design 15"""

    def build(self, raw):
        return st.build_status(raw, None, TEST_CONFIG, "2026-12-19T00:00:00Z")

    def test_every_raw_value(self):
        table = {
            "active": "on", "reloading": "on", "inactive": "off", "activating": "starting",
            "deactivating": "stopping", "failed": "failed", "maintenance": "unknown",
            "": "unknown", "ACTIVE": "unknown", None: "unknown", 1: "unknown",
        }
        for raw, expected in table.items():
            with self.subTest(raw=raw):
                self.assertEqual(self.build(raw_with_gui(raw))["gui"], expected)

    def test_missing_key(self):
        self.assertEqual(self.build(wrapper_raw())["gui"], "unknown")

    def test_unreachable(self):
        s = self.build(None)
        self.assertIs(s["reachable"], False)
        self.assertEqual(s["gui"], "unknown")


def fake_wrapper(raw=None):
    return SimpleNamespace(
        status=mock.Mock(return_value=raw_with_gui("active") if raw is None else raw),
        start=mock.Mock(return_value={"ok": True}),
        stop=mock.Mock(return_value={"ok": True}),
        gui=mock.Mock(return_value={"ok": True}),
    )


class GuiRoute(unittest.TestCase):
    def setUp(self):
        self.w = fake_wrapper()
        self.r = SimpleNamespace(list_models=mock.Mock(return_value=[]))
        for name, val in (("wrapper", self.w), ("router", self.r), ("config", TEST_CONFIG)):
            p = mock.patch.object(lab, name, val)
            p.start()
            self.addCleanup(p.stop)
        lab.clear_cache()
        self.addCleanup(lab.clear_cache)

    def post(self, path, **kw):
        return call(lab.app, "POST", path, {}, **kw)

    def test_ok_clears_cache(self):  # design 16
        lab.get_status()
        code, body = self.post("/api/lab/gui/stop")
        self.assertEqual((code, body), (200, {"ok": True}))
        self.w.gui.assert_called_once_with("stop")
        n = self.w.status.call_count
        call(lab.app, "GET", "/api/lab/ai/status")
        self.assertEqual(self.w.status.call_count, n + 1)

    def test_unreachable_is_not_ready(self):  # design 17
        self.w.status.return_value = None
        code, body = self.post("/api/lab/gui/start")
        self.assertEqual(code, 503)
        self.assertEqual(body["error"], "not_ready")
        self.w.gui.assert_not_called()

    def test_wrapper_errors_through_route(self):  # design 18, via the real client mapping
        cases = [
            (done(2, err="usage"), 502, "failed", "wrapper has no gui command"),
            (done(1, err="sudo: a password is required"), 502, "failed", "sudo: a password is required"),
            (subprocess.TimeoutExpired(cmd="ssh", timeout=10), 502, "failed", "timeout"),
            (done(255, err="ssh: connect"), 503, "not_ready", None),
        ]
        self.w.gui = wrapper_client.gui
        for result, http, error, detail in cases:
            with self.subTest(error=error, detail=detail, http=http):
                lab.clear_cache()
                kw = {"side_effect": result} if isinstance(result, Exception) else {"return_value": result}
                with mock.patch.dict(os.environ, ENV), \
                        mock.patch("ai.wrapper_client.subprocess.run", **kw):
                    code, body = self.post("/api/lab/gui/start")
                self.assertEqual(code, http)
                self.assertEqual(body["ok"], False)
                self.assertEqual(body["error"], error)
                if detail is not None:
                    self.assertEqual(body["detail"], detail)

    def test_stderr_detail_capped(self):  # design 18
        with mock.patch.dict(os.environ, ENV), \
                mock.patch("ai.wrapper_client.subprocess.run", return_value=done(1, err="x" * 500 + "\n")):
            r = wrapper_client.gui("start")
        self.assertEqual(r, {"ok": False, "error": "failed", "detail": "x" * 200})

    def test_other_verb_is_json_404(self):  # design 19
        code, body = self.post("/api/lab/gui/reboot")
        self.assertEqual(code, 404)
        self.assertIsInstance(body, dict)
        self.assertIs(body["ok"], False)
        self.w.gui.assert_not_called()

    def test_415_without_json(self):
        code, _ = call(lab.app, "POST", "/api/lab/gui/start", b"{}", content_type="text/plain")
        self.assertEqual(code, 415)
        self.w.gui.assert_not_called()


@mock.patch.dict(os.environ, ENV)
class WrapperClientGui(unittest.TestCase):
    def test_argv(self):
        with mock.patch("ai.wrapper_client.subprocess.run", return_value=done(0)) as run:
            self.assertEqual(wrapper_client.gui("start"), {"ok": True})
        argv = run.call_args.args[0]
        self.assertEqual(argv[0], "ssh")
        self.assertEqual(argv[-3:], ["dakrist@192.0.2.1", "gui", "start"])
        self.assertEqual(run.call_args.kwargs.get("timeout"), wrapper_client.ACTION_TIMEOUT)

    def test_bad_verb_no_subprocess(self):
        with mock.patch("ai.wrapper_client.subprocess.run") as run:
            self.assertEqual(wrapper_client.gui("reboot"),
                             {"ok": False, "error": "failed", "detail": "bad verb"})
        run.assert_not_called()

    def test_mapping(self):
        cases = [
            (done(0), {"ok": True}),
            (done(2, err="usage"), {"ok": False, "error": "failed", "detail": "wrapper has no gui command"}),
            (done(255), {"ok": False, "error": "not_ready"}),
            (done(1, err="  boom \n"), {"ok": False, "error": "failed", "detail": "boom"}),
        ]
        for result, expected in cases:
            with self.subTest(expected=expected), \
                    mock.patch("ai.wrapper_client.subprocess.run", return_value=result):
                self.assertEqual(wrapper_client.gui("stop"), expected)

    def test_exceptions(self):
        with mock.patch("ai.wrapper_client.subprocess.run",
                        side_effect=subprocess.TimeoutExpired(cmd="ssh", timeout=10)):
            self.assertEqual(wrapper_client.gui("start"), {"ok": False, "error": "failed", "detail": "timeout"})
        with mock.patch("ai.wrapper_client.subprocess.run", side_effect=OSError("no ssh")):
            self.assertEqual(wrapper_client.gui("start"), {"ok": False, "error": "failed", "detail": "no ssh"})


class MockGui(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(m, "START_SECONDS", FAST)
        p.start()
        self.addCleanup(p.stop)
        m.reset("default")
        self.addCleanup(m.reset, "default")

    def desktop_procs(self):
        first = next(g for g in m.status()["gpus"] if g["uuid"] == m.config.GPUS[0]["uuid"])
        return [p for p in first["processes"] if p["unit"] is None and p["used_mib"] == m.DESKTOP_MIB]

    def test_headless_scenario(self):  # design 20
        m.reset("headless")
        raw = m.status()
        self.assertEqual(raw["gui"], "inactive")
        self.assertEqual(self.desktop_procs(), [])
        self.assertEqual(st.build_status(raw, None, m.config, "t")["gui"], "off")
        # otherwise equals default: llama + ComfyUI 5070 active, one 5070 model loaded
        self.assertEqual(raw["units"]["llama"], "active")
        self.assertEqual(raw["units"]["comfyui@5070"], "active")
        self.assertEqual([x["id"] for x in m.list_models() if x["state"] == "loaded"], ["qwen3-14b-q4"])

        self.assertEqual(m.gui("start"), {"ok": True})
        self.assertEqual(m.status()["gui"], "activating")
        time.sleep(FAST * 3)
        self.assertEqual(m.status()["gui"], "active")
        self.assertEqual(len(self.desktop_procs()), 1)

    def test_default_gui_active_and_stop(self):
        self.assertEqual(m.status()["gui"], "active")
        self.assertEqual(len(self.desktop_procs()), 1)
        self.assertEqual(m.gui("stop"), {"ok": True})
        self.assertEqual(m.status()["gui"], "deactivating")
        self.assertEqual(len(self.desktop_procs()), 1)
        time.sleep(FAST * 3)
        self.assertEqual(m.status()["gui"], "inactive")
        self.assertEqual(self.desktop_procs(), [])

    def test_gaming_starts_active(self):
        m.reset("gaming")
        self.assertEqual(m.status()["gui"], "active")

    def test_start_when_active_is_noop(self):
        self.assertEqual(m.gui("start"), {"ok": True})
        self.assertEqual(m.status()["gui"], "active")

    def test_bad_verb(self):
        self.assertEqual(m.gui("reboot"), {"ok": False, "error": "failed", "detail": "bad verb"})

    def test_force_error(self):
        m.reset("headless")
        m.force_error("busy")
        self.assertEqual(m.gui("start"), {"ok": False, "error": "busy"})
        self.assertEqual(m.status()["gui"], "inactive")

    def test_not_ready(self):
        m.reset("not_ready")
        self.assertEqual(m.gui("start"), {"ok": False, "error": "not_ready"})


if __name__ == "__main__":
    unittest.main()
