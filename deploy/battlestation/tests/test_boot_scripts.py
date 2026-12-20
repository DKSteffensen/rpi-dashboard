"""Tests for boot-mode, dashboard-gui and the root files (v0.3 design 11, 12; T2 contract).

The scripts run as subprocesses with stub curl/systemctl/python3 in a temp
DASHBOARD_BIN_DIR and the marker in a temp DASHBOARD_MARKER. No test calls a
real systemctl, sudo or curl. The unit files and the sudoers line are compared
with the text in docs/v0.3-design.md, so the two can't drift.
"""
import json
import os
import re
import shlex
import stat
import subprocess
import sys
import tempfile
import textwrap
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BS = os.path.dirname(HERE)
DESIGN = os.path.join(BS, "..", "..", "docs", "v0.3-design.md")
BOOT_MODE = os.path.join(BS, "boot-mode")
GUI = os.path.join(BS, "dashboard-gui")

# Stubs log their argv and read their behaviour from stub.json next to them.
STUB = textwrap.dedent('''\
    #!{py}
    import json, os, sys
    name = os.path.basename(sys.argv[0])
    here = os.path.dirname(os.path.abspath(sys.argv[0]))
    with open(os.path.join(here, "stub.json")) as f:
        cfg = json.load(f)
    with open(cfg["log"], "a") as f:
        f.write(json.dumps({{"name": name, "argv": sys.argv[1:]}}) + "\\n")
    if name == "curl":
        out = sys.argv[sys.argv.index("-o") + 1]
        with open(os.path.join(here, "curl-o"), "w") as f:
            f.write(out)
        with open(out, "w") as f:
            f.write(cfg.get("body", ""))
        sys.stdout.write(cfg.get("http", "200"))
        sys.exit(cfg.get("curl_exit", 0))
    if name == "systemctl":
        verb = "reset-failed" if "reset-failed" in sys.argv else "isolate"
        sys.exit(cfg.get(verb + "_exit", 0))
    sys.exit(0)
''')
PY_PASSTHROUGH = '#!/bin/sh\nexec {py} "$@"\n'

HEADLESS = '{"ok":true,"mode":"headless"}'


def design_text():
    with open(DESIGN) as f:
        return f.read()


def design_curl_args():
    m = re.search(r"One `curl` call: `([^`]*)`", design_text())
    return shlex.split(m.group(1))


class ScriptBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        d = self.tmp.name
        self.bin = os.path.join(d, "bin")
        os.makedirs(self.bin)
        self.marker = os.path.join(d, "run", "dashboard-headless")
        os.makedirs(os.path.dirname(self.marker))
        self.log = os.path.join(d, "log")
        open(self.log, "w").close()
        for name in ("curl", "systemctl"):
            self.write_bin(name, STUB.format(py=sys.executable))
        self.write_bin("python3", PY_PASSTHROUGH.format(py=shlex.quote(sys.executable)))
        self.cfg({})

    def write_bin(self, name, text):
        p = os.path.join(self.bin, name)
        with open(p, "w") as f:
            f.write(text)
        os.chmod(p, os.stat(p).st_mode | stat.S_IEXEC)

    def cfg(self, cfg):
        with open(os.path.join(self.bin, "stub.json"), "w") as f:
            json.dump({"log": self.log, **cfg}, f)

    def run_script(self, script, *args):
        env = {"PATH": "/usr/bin:/bin", "DASHBOARD_BIN_DIR": self.bin, "DASHBOARD_MARKER": self.marker,
               "TMPDIR": self.tmp.name}
        return subprocess.run(["/bin/sh", script, *args], env=env, capture_output=True, text=True, timeout=20)

    def calls(self):
        with open(self.log) as f:
            return [json.loads(line) for line in f if line.strip()]

    def leave_marker(self):
        open(self.marker, "w").close()


class BootMode(ScriptBase):
    """design 11"""

    def boot(self, *args, **cfg):
        self.cfg(cfg)
        r = self.run_script(BOOT_MODE, *args)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r

    def test_headless_answer_writes_marker(self):
        r = self.boot(body=HEADLESS)
        self.assertTrue(os.path.exists(self.marker))
        self.assertEqual(r.stdout.strip(), "boot-mode: headless")

    def test_desktop_answer(self):
        r = self.boot(body='{"ok":true,"mode":"desktop"}')
        self.assertFalse(os.path.exists(self.marker))
        self.assertEqual(r.stdout.strip(), "boot-mode: desktop (answer desktop)")

    def test_http_500_with_headless_body(self):
        r = self.boot(body=HEADLESS, http="500")
        self.assertFalse(os.path.exists(self.marker))
        self.assertEqual(r.stdout.strip(), "boot-mode: desktop (http 500)")

    def test_curl_exit_28(self):
        r = self.boot(body="", http="000", curl_exit=28)
        self.assertFalse(os.path.exists(self.marker))
        self.assertEqual(r.stdout.strip(), "boot-mode: desktop (curl exit 28)")

    def test_bodies_without_marker(self):
        bodies = ['{"mode":"HEADLESS"}', '{"ok":true,"mode":"headless "}', "not json",
                  '{"ok":false,"mode":"headless"}', '{"mode":"headless"}', '{"ok":1,"mode":"headless"}',
                  '{"ok":"true","mode":"headless"}', '["headless"]', '"headless"', "",
                  '{"ok":true,"mode":"HEADLESS"}']
        for body in bodies:
            with self.subTest(body=body):
                r = self.boot(body=body)
                self.assertFalse(os.path.exists(self.marker))
                self.assertEqual(r.stdout.strip(), "boot-mode: desktop (answer desktop)")

    def test_extra_keys_ignored(self):
        self.boot(body='{"ok":true,"mode":"headless","x":1}')
        self.assertTrue(os.path.exists(self.marker))

    def test_leftover_marker_removed(self):
        for cfg in ({"body": '{"ok":true,"mode":"desktop"}'}, {"body": HEADLESS, "http": "502"},
                    {"curl_exit": 7, "http": "000"}, {"body": "garbage"}):
            with self.subTest(cfg=cfg):
                self.leave_marker()
                self.boot(**cfg)
                self.assertFalse(os.path.exists(self.marker))

    def test_dry_run(self):
        r = self.boot("--dry-run", body=HEADLESS)
        self.assertFalse(os.path.exists(self.marker))
        self.assertEqual(r.stdout.strip(), "boot-mode: headless [dry run]")
        self.assertEqual(len([c for c in self.calls() if c["name"] == "curl"]), 1)  # still asks the Pi
        r = self.boot("--dry-run", body='{"ok":true,"mode":"desktop"}')
        self.assertEqual(r.stdout.strip(), "boot-mode: desktop (answer desktop) [dry run]")

    def test_dry_run_leaves_marker_alone(self):
        # Review finding 3: a dry run neither writes nor removes the marker.
        self.leave_marker()
        r = self.boot("--dry-run", body='{"ok":true,"mode":"desktop"}')
        self.assertTrue(os.path.exists(self.marker))
        self.assertTrue(r.stdout.strip().endswith("[dry run]"))

    def test_other_argument_is_like_none(self):
        r = self.boot("--bogus", body=HEADLESS)
        self.assertTrue(os.path.exists(self.marker))
        self.assertEqual(r.stdout.strip(), "boot-mode: headless")

    def test_exact_curl_arguments_and_tmpfile_removed(self):
        self.boot(body=HEADLESS)
        curl = [c for c in self.calls() if c["name"] == "curl"]
        self.assertEqual(len(curl), 1)
        argv = list(curl[0]["argv"])
        i = argv.index("-o")
        out = argv[i + 1]
        argv[i + 1] = "<tmpfile>"
        self.assertEqual(argv, design_curl_args())
        self.assertNotIn("-k", argv)
        self.assertFalse(os.path.exists(out), "temp file left behind")

    def test_missing_curl(self):
        os.remove(os.path.join(self.bin, "curl"))
        r = self.boot()
        self.assertFalse(os.path.exists(self.marker))
        self.assertIn("desktop (", r.stdout)

    def test_missing_python(self):
        os.remove(os.path.join(self.bin, "python3"))
        r = self.boot(body=HEADLESS)
        self.assertFalse(os.path.exists(self.marker))
        self.assertIn("desktop (", r.stdout)


class DashboardGui(ScriptBase):
    """design 12"""

    def systemctl_calls(self):
        return [c["argv"] for c in self.calls() if c["name"] == "systemctl"]

    def test_start(self):
        self.leave_marker()
        r = self.run_script(GUI, "start")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(os.path.exists(self.marker))
        self.assertEqual(self.systemctl_calls(), [["reset-failed", "plasmalogin.service"],
                                                  ["--no-block", "isolate", "graphical.target"]])

    def test_start_ignores_reset_failed_error(self):
        self.cfg({"reset-failed_exit": 1})
        r = self.run_script(GUI, "start")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.systemctl_calls()[-1], ["--no-block", "isolate", "graphical.target"])

    def test_isolate_exit_code_passed_through(self):
        self.cfg({"isolate_exit": 4})
        self.assertEqual(self.run_script(GUI, "start").returncode, 4)
        self.assertEqual(self.run_script(GUI, "stop").returncode, 4)

    def test_stop(self):
        self.leave_marker()
        r = self.run_script(GUI, "stop")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.systemctl_calls(), [["--no-block", "isolate", "multi-user.target"]])

    def test_rejects_everything_else(self):
        for args in ([], ["restart"], ["start", "now"], ["start", "x"], ["stop; reboot"], ["START"],
                     [""], ["stop", "stop"], ["--help"]):
            with self.subTest(args=args):
                self.leave_marker()
                open(self.log, "w").close()
                r = self.run_script(GUI, *args)
                self.assertEqual(r.returncode, 2)
                self.assertIn("usage", r.stderr)
                self.assertEqual(self.calls(), [])
                self.assertTrue(os.path.exists(self.marker))


class RootFiles(unittest.TestCase):
    """The unit files and the sudoers file equal the frozen design text."""

    def design_blocks(self):
        m = re.search(r"Unit contracts \(exact\):\s*```ini\n(.*?)```", design_text(), re.S)
        blocks = {}
        name = None
        for line in m.group(1).splitlines():
            if line.startswith("# /etc/"):
                name = line[2:]
                blocks[name] = []
            elif line.strip():
                blocks[name].append(line)
        return blocks

    @staticmethod
    def content_lines(path):
        with open(path) as f:
            return [line.rstrip("\n") for line in f if line.strip() and not line.startswith("#")]

    def test_unit_files(self):
        files = {
            "/etc/systemd/system/dashboard-boot-mode.service": "dashboard-boot-mode.service",
            "/etc/systemd/system/dashboard-boot-done.service": "dashboard-boot-done.service",
            "/etc/systemd/system/plasmalogin.service.d/dashboard-headless.conf": "plasmalogin-headless.conf",
        }
        blocks = self.design_blocks()
        self.assertEqual(set(blocks), set(files))
        for installed, repo in files.items():
            with self.subTest(file=repo):
                self.assertEqual(self.content_lines(os.path.join(BS, repo)), blocks[installed])
                with open(os.path.join(BS, repo)) as f:
                    self.assertNotIn("[Install]", f.read())

    def test_sudoers(self):
        line = next(re.findall(r"`([^`]*)`", row)[-1] for row in design_text().splitlines()
                    if "`sudoers-dashboard-gui`" in row)
        with open(os.path.join(BS, "sudoers-dashboard-gui")) as f:
            self.assertEqual(f.read(), line + "\n")

    def test_scripts_executable(self):
        for name in ("boot-mode", "dashboard-gui"):
            with self.subTest(name=name):
                self.assertTrue(os.stat(os.path.join(BS, name)).st_mode & stat.S_IXUSR)


if __name__ == "__main__":
    unittest.main()
