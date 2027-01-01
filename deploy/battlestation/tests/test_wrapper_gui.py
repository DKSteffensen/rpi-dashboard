"""Tests for the ai-wrapper's v0.3 additions: `gui` in status, `gui start|stop` (design 13).

Reuses the v0.2 stubs from test_wrapper.py and adds a `sudo` stub. No real
systemctl or sudo is called.
"""
import json
import os
import stat
import subprocess
import sys
import tempfile
import textwrap
import unittest

from . import test_wrapper as v2

SUDO_STUB = textwrap.dedent('''\
    #!{py}
    import json, os, sys
    with open(os.path.join(os.path.dirname(os.path.abspath(sys.argv[0])), "stub.json")) as f:
        cfg = json.load(f)
    with open(cfg["log"], "a") as f:
        f.write(json.dumps({{"name": "sudo", "argv": sys.argv[1:]}}) + "\\n")
    if cfg.get("sudo_err"):
        print(cfg["sudo_err"], file=sys.stderr)
    sys.exit(cfg.get("sudo_exit", 0))
''')


class WrapperGui(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        d = self.tmp.name
        self.bin = os.path.join(d, "bin")
        self.proc = os.path.join(d, "proc")
        os.makedirs(self.bin)
        for pid, text in v2.CGROUPS.items():
            os.makedirs(os.path.join(self.proc, str(pid)))
            with open(os.path.join(self.proc, str(pid), "cgroup"), "w") as f:
                f.write(text)
        for name, text in (("systemctl", v2.STUB), ("nvidia-smi", v2.STUB), ("sudo", SUDO_STUB)):
            p = os.path.join(self.bin, name)
            with open(p, "w") as f:
                f.write(text.format(py=sys.executable))
            os.chmod(p, os.stat(p).st_mode | stat.S_IEXEC)
        self.log = os.path.join(d, "log")
        open(self.log, "w").close()

    def run_wrapper(self, command, **cfg):
        full = {"log": self.log, "gpus": v2.GPUS, "apps": v2.APPS, "units": v2.UNITS, **cfg}
        with open(os.path.join(self.bin, "stub.json"), "w") as f:
            json.dump(full, f)
        env = {"PATH": "/usr/bin:/bin", "HOME": self.tmp.name,
               "WRAPPER_BIN_DIR": self.bin, "WRAPPER_PROC_ROOT": self.proc}
        if command is not None:
            env["SSH_ORIGINAL_COMMAND"] = command
        return subprocess.run([sys.executable, "-I", v2.WRAPPER], env=env, capture_output=True,
                              text=True, timeout=20)

    def calls(self, name=None):
        with open(self.log) as f:
            out = [json.loads(line) for line in f if line.strip()]
        return [c for c in out if name is None or c["name"] == name]

    def test_status_includes_gui(self):  # design 13
        r = self.run_wrapper("status", gui="inactive")
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertEqual(out["gui"], "inactive")
        self.assertEqual(out["units"], v2.UNITS)
        gui_calls = [c["argv"] for c in self.calls("systemctl") if "--value" in c["argv"]]
        self.assertEqual(gui_calls, [["show", "-p", "ActiveState", "--value", "display-manager.service"]])
        self.assertNotIn("--user", gui_calls[0])

    def test_status_key_order(self):
        r = self.run_wrapper("status")
        self.assertEqual(list(json.loads(r.stdout)), ["gpus", "units", "gui", "readiness", "host"])
        self.assertEqual(json.loads(r.stdout)["gui"], "active")

    def test_gui_query_comes_after_the_gpu_queries(self):
        self.run_wrapper("status")
        is_gui = ["--value" in c["argv"] for c in self.calls()]
        self.assertEqual(is_gui.count(True), 1)
        self.assertIs(is_gui[-1], True)

    def test_status_gui_failure(self):  # design 13
        ok = json.loads(self.run_wrapper("status").stdout)
        r = self.run_wrapper("status", gui_fail=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertEqual(out["gui"], "unknown")
        self.assertEqual(out["gpus"], ok["gpus"])
        self.assertEqual(out["units"], ok["units"])

    def test_status_gui_empty_is_unknown(self):
        out = json.loads(self.run_wrapper("status", gui="").stdout)
        self.assertEqual(out["gui"], "unknown")

    def test_gui_start_and_stop(self):  # design 13
        for verb in ("start", "stop"):
            with self.subTest(verb=verb):
                open(self.log, "w").close()
                r = self.run_wrapper(f"gui {verb}")
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual([c["argv"] for c in self.calls()],
                                 [["-n", "/usr/local/sbin/dashboard-gui", verb]])

    def test_gui_sudo_failure(self):
        r = self.run_wrapper("gui start", sudo_exit=1, sudo_err="sudo: a password is required")
        self.assertEqual(r.returncode, 1)
        self.assertIn("sudo: a password is required", r.stderr)

    def test_gui_failure_without_stderr(self):
        r = self.run_wrapper("gui stop", sudo_exit=3)
        self.assertEqual(r.returncode, 1)
        self.assertIn("gui stop: exit 3", r.stderr)

    def test_gui_rejects(self):  # design 13
        for cmd in ("gui reboot", "gui", "gui start x", "gui START", "gui restart", "gui stop; reboot",
                    "gui start start"):
            with self.subTest(cmd=cmd):
                open(self.log, "w").close()
                r = self.run_wrapper(cmd)
                self.assertEqual(r.returncode, 2)
                self.assertEqual(self.calls(), [])

    def test_usage_mentions_gui(self):
        r = self.run_wrapper("nope")
        self.assertEqual(r.returncode, 2)
        self.assertIn("gui start", r.stderr)


if __name__ == "__main__":
    unittest.main()
