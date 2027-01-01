"""Tests for deploy/battlestation/ai-wrapper (forced-command wrapper). Pre-written with task T6: workers must not edit.

Run: python3 -m unittest discover -s deploy/battlestation/tests
The wrapper is run as a subprocess with stub `systemctl` and `nvidia-smi` in WRAPPER_BIN_DIR
and a fake /proc in WRAPPER_PROC_ROOT.
"""
import json
import os
import stat
import subprocess
import sys
import tempfile
import textwrap
import unittest

WRAPPER = os.path.join(os.path.dirname(__file__), "..", "ai-wrapper")

# The stubs read their settings from stub.json next to them, not from the environment,
# so the wrapper is free to give its children a clean environment.
STUB = textwrap.dedent('''\
    #!{py}
    import json, os, sys
    name = os.path.basename(sys.argv[0])
    with open(os.path.join(os.path.dirname(os.path.abspath(sys.argv[0])), "stub.json")) as f:
        cfg = json.load(f)
    with open(cfg["log"], "a") as f:
        f.write(json.dumps({{"name": name, "argv": sys.argv[1:],
                            "xdg": os.environ.get("XDG_RUNTIME_DIR"),
                            "dbus": os.environ.get("DBUS_SESSION_BUS_ADDRESS")}}) + "\\n")
    if name == "nvidia-smi":
        if cfg.get("nvidia_fail"):
            sys.exit(9)
        if any("query-gpu" in a for a in sys.argv):
            print(cfg["gpus"])
        else:
            print(cfg.get("apps", ""))
        sys.exit(0)
    # systemctl
    if "--value" in sys.argv:
        if cfg.get("gui_fail"):
            sys.exit(1)
        print(cfg.get("gui", "active"))
        sys.exit(0)
    if cfg.get("systemctl_fail") and ("start" in sys.argv or "stop" in sys.argv):
        print("Job failed: boom", file=sys.stderr)
        sys.exit(1)
    if "show" in sys.argv:
        if cfg.get("show_fail"):
            sys.exit(1)
        # Like `systemctl show -p Id -p ActiveState a.service b.service`: one block per unit.
        blocks = []
        for a in sys.argv:
            if a.endswith(".service"):
                blocks.append("Id=" + a + "\\nActiveState=" + cfg["units"].get(a[:-len(".service")], "inactive"))
        print("\\n\\n".join(blocks))
    sys.exit(0)
''')

GPUS = ("GPU-aaaa, NVIDIA GeForce RTX 5070, 9000, 12227\n"
        "GPU-bbbb, NVIDIA GeForce RTX 2070 SUPER, 25, 8192")
APPS = ("100, GPU-aaaa, 8500\n"
        "200, GPU-aaaa, 3555\n"
        "300, GPU-bbbb, 9\n"
        "400, GPU-bbbb, 12")
CGROUPS = {
    100: "0::/user.slice/user-1000.slice/user@1000.service/app.slice/llama.service\n",
    200: "0::/user.slice/user-1000.slice/user@1000.service/app.slice/app-steam-app238960-3813.scope\n",
    300: "0::/user.slice/user-1000.slice/user@1000.service/session.slice/plasma-kwin_wayland.service\n",
    # 400 has no /proc entry (exited)
}
UNITS = {"llama": "active", "comfyui@5070": "inactive", "comfyui@2070": "activating", "chatterbox": "failed",
         "ace-music": "inactive", "yue2-groove": "inactive"}


class Wrapper(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        d = self.tmp.name
        self.bin = os.path.join(d, "bin")
        self.proc = os.path.join(d, "proc")
        os.makedirs(self.bin)
        for pid, text in CGROUPS.items():
            os.makedirs(os.path.join(self.proc, str(pid)))
            with open(os.path.join(self.proc, str(pid), "cgroup"), "w") as f:
                f.write(text)
        for name in ("systemctl", "nvidia-smi"):
            p = os.path.join(self.bin, name)
            with open(p, "w") as f:
                f.write(STUB.format(py=sys.executable))
            os.chmod(p, os.stat(p).st_mode | stat.S_IEXEC)
        self.log = os.path.join(d, "log")
        open(self.log, "w").close()

    def run_wrapper(self, command, nvidia_fail=False, systemctl_fail=False, show_fail=False):
        cfg = {"log": self.log, "gpus": GPUS, "apps": APPS, "units": UNITS,
               "nvidia_fail": nvidia_fail, "systemctl_fail": systemctl_fail, "show_fail": show_fail}
        with open(os.path.join(self.bin, "stub.json"), "w") as f:
            json.dump(cfg, f)
        env = {"PATH": "/usr/bin:/bin", "HOME": self.tmp.name,
               "WRAPPER_BIN_DIR": self.bin, "WRAPPER_PROC_ROOT": self.proc}
        if command is not None:
            env["SSH_ORIGINAL_COMMAND"] = command
        return subprocess.run([sys.executable, "-I", WRAPPER], env=env, capture_output=True,
                              text=True, timeout=20)

    def calls(self):
        with open(self.log) as f:
            return [json.loads(line) for line in f if line.strip()]

    def test_status(self):
        r = self.run_wrapper("status")
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertEqual(out["units"], UNITS)
        self.assertEqual([g["uuid"] for g in out["gpus"]], ["GPU-aaaa", "GPU-bbbb"])
        g0 = out["gpus"][0]
        self.assertEqual((g0["name"], g0["memory_used_mib"], g0["memory_total_mib"]),
                         ("NVIDIA GeForce RTX 5070", 9000, 12227))
        self.assertEqual(g0["processes"], [{"pid": 100, "used_mib": 8500, "unit": "llama"},
                                           {"pid": 200, "used_mib": 3555, "unit": None}])
        self.assertEqual(out["gpus"][1]["processes"], [{"pid": 300, "used_mib": 9, "unit": None},
                                                      {"pid": 400, "used_mib": 12, "unit": None}])
        systemctl = [c for c in self.calls() if c["name"] == "systemctl" and "--user" in c["argv"]]
        self.assertEqual(len(systemctl), 1)  # all units in one call
        self.assertEqual(systemctl[0]["argv"], ["--user", "show", "-p", "Id", "-p", "ActiveState", "-p", "Job",
                                                "llama.service", "comfyui@5070.service",
                                                "comfyui@2070.service", "chatterbox.service",
                                                "ace-music.service", "yue2-groove.service"])
        for c in systemctl:
            self.assertIn("--user", c["argv"])
            self.assertEqual(c["xdg"], f"/run/user/{os.getuid()}")
            self.assertEqual(c["dbus"], f"unix:path=/run/user/{os.getuid()}/bus")

    def test_template_unit_from_cgroup(self):
        with open(os.path.join(self.proc, "200", "cgroup"), "w") as f:
            f.write("0::/user.slice/user-1000.slice/user@1000.service/app.slice/comfyui@5070.service\n")
        out = json.loads(self.run_wrapper("status").stdout)
        self.assertEqual(out["gpus"][0]["processes"][1]["unit"], "comfyui@5070")

    def test_status_nvidia_failure(self):
        r = self.run_wrapper("status", nvidia_fail=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertEqual(out["gpus"], [])
        self.assertEqual(out["units"], UNITS)

    def test_status_systemctl_failure(self):
        r = self.run_wrapper("status", show_fail=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertEqual(out["units"], {u: "unknown" for u in UNITS})
        self.assertEqual(len(out["gpus"]), 2)

    def test_start_and_stop(self):
        for verb, unit in (("start", "comfyui@5070"), ("stop", "llama")):
            open(self.log, "w").close()
            r = self.run_wrapper(f"{verb} {unit}")
            self.assertEqual(r.returncode, 0, r.stderr)
            c = [c for c in self.calls() if c["name"] == "systemctl"]
            self.assertEqual(len(c), 1)
            self.assertEqual(c[0]["argv"], ["--user", "--no-block", verb, f"{unit}.service"])
            self.assertEqual(c[0]["xdg"], f"/run/user/{os.getuid()}")
            self.assertEqual(c[0]["dbus"], f"unix:path=/run/user/{os.getuid()}/bus")

    def test_systemctl_failure_exit_1(self):
        r = self.run_wrapper("start chatterbox", systemctl_fail=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn("boom", r.stderr)

    def test_rejects_everything_else(self):
        # design test 26
        bad = ["start nginx", "start llama; rm -rf ~", "status extra", "", "   ", "STATUS",
               "start", "stop comfyui@", "start comfyui@5070.service", "start ../llama",
               "start $(id)", "logs llama", "start llama llama", "start\tllama\textra"]
        for cmd in bad:
            open(self.log, "w").close()
            r = self.run_wrapper(cmd)
            self.assertEqual(r.returncode, 2, repr(cmd))
            self.assertEqual(self.calls(), [], repr(cmd))
        r = self.run_wrapper(None)  # no SSH_ORIGINAL_COMMAND at all
        self.assertEqual(r.returncode, 2)
        self.assertEqual(self.calls(), [])

    def test_extra_whitespace_is_fine(self):
        r = self.run_wrapper("  start   llama  ")
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
