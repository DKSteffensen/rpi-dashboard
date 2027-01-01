"""ai-wrapper: the music apps' readiness, queued starts and the tailnet name.

Same stubs as test_wrapper.py, plus a stub `tailscale` and a small local web server
standing in for the apps (WRAPPER_APP_PORT).
"""
import http.server
import json
import os
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest

WRAPPER = os.path.join(os.path.dirname(__file__), "..", "ai-wrapper")
STUB = """#!{py}
import json, os, sys
here = os.path.dirname(os.path.abspath(sys.argv[0]))
name = os.path.basename(sys.argv[0])
cfg = json.load(open(os.path.join(here, "stub.json")))
open(os.path.join(here, "log"), "a").write(name + "\\n")
if name == "tailscale":
    print(cfg["tailscale"])
elif name == "systemctl" and "--value" in sys.argv:
    print("active")
elif name == "systemctl":
    print("\\n\\n".join("Id=%s\\nActiveState=%s\\nJob=%s" % (a, *cfg["units"].get(a[:-8], ["inactive", ""]))
                      for a in sys.argv if a.endswith(".service")))
"""


class Music(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.bin = tmp.name
        for name in ("systemctl", "nvidia-smi", "tailscale"):
            p = os.path.join(self.bin, name)
            with open(p, "w") as f:
                f.write(STUB.format(py=sys.executable))
            os.chmod(p, os.stat(p).st_mode | stat.S_IEXEC)
        self.answer = (200, b'{"readiness": "ready"}')
        self.trickle = False
        self.paths = []
        test = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                test.paths.append(self.path)
                if test.trickle:  # a byte now and then, so no single read times out
                    try:
                        for c in b"HTTP/1.0 200 OK\r\nX: " + b"x" * 40:
                            self.wfile.write(bytes([c]))
                            time.sleep(0.2)
                    except OSError:
                        pass
                    return
                self.send_response(test.answer[0])
                self.end_headers()
                self.wfile.write(test.answer[1])

            def log_message(self, *a):
                pass

        srv = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        self.port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)

    def status(self, units, tailscale='{"Self": {"DNSName": "bs.example.ts.net."}}', port=None):
        with open(os.path.join(self.bin, "stub.json"), "w") as f:
            json.dump({"units": units, "tailscale": tailscale}, f)
        env = {"PATH": "/usr/bin:/bin", "WRAPPER_BIN_DIR": self.bin, "SSH_ORIGINAL_COMMAND": "status",
               "WRAPPER_APP_PORT": str(port or self.port)}
        r = subprocess.run([sys.executable, "-I", WRAPPER], env=env, capture_output=True, text=True, timeout=20)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def log(self):
        with open(os.path.join(self.bin, "log")) as f:
            return f.read().split()

    def test_ace_readiness(self):
        for answer, expected in (((200, b'{"readiness": "ready"}'), "ready"),
                                 ((200, b'{"readiness": "warming"}'), "warming"),
                                 ((200, b'{"readiness": "failed"}'), "failed"),
                                 ((200, b'{"readiness": "cold"}'), "ready"),
                                 ((200, b'{"readiness": "profiling"}'), "ready"),
                                 ((503, b"{}"), "warming"),
                                 ((200, b'{"readiness": ["x"]}'), None), ((200, b'{"readiness": {}}'), None),
                                 ((200, b'{"readiness": "new"}'), None), ((200, b"{}"), None),
                                 ((200, b"[]"), None), ((200, b"not json"), None),
                                 ((200, b"\xff\xfe\xfa"), None)):
            with self.subTest(answer=answer):
                self.answer = answer
                out = self.status({"ace-music": ["active", ""]})
                self.assertEqual(out["readiness"], {"ace-music": expected} if expected else {})
                self.assertEqual(out["host"], "bs.example.ts.net" if expected == "ready" else None)
                self.assertEqual(self.paths[-1], "/api/info")

    def test_yue2_ready_when_listening(self):
        # Accepts but never answers, like a server busy with a song.
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            s.listen()
            out = self.status({"yue2-groove": ["active", ""]}, port=s.getsockname()[1])
        self.assertEqual(out["readiness"], {"yue2-groove": "ready"})

    def test_slow_app_is_not_called_warming_and_keeps_to_the_limit(self):
        with socket.socket() as s:  # accepts, never answers
            s.bind(("127.0.0.1", 0))
            s.listen()
            self.assertEqual(self.status({"ace-music": ["active", ""]}, port=s.getsockname()[1])["readiness"], {})
        self.trickle = True
        t = time.monotonic()
        self.assertEqual(self.status({"ace-music": ["active", ""]})["readiness"], {})
        self.assertLess(time.monotonic() - t, 3)

    def test_chatterbox_ready_when_listening(self):
        self.assertEqual(self.status({"chatterbox": ["active", ""]})["readiness"], {"chatterbox": "ready"})
        self.assertEqual(self.paths, [])  # no page is fetched

    def test_not_listening_yet_is_warming(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            free = s.getsockname()[1]
        for unit in ("yue2-groove", "chatterbox"):
            self.assertEqual(self.status({unit: ["active", ""]}, port=free)["readiness"], {unit: "warming"})

    def test_host(self):
        self.assertEqual(self.status({"ace-music": ["active", ""]})["host"], "bs.example.ts.net")
        for bad in ("", "nope", "{}", '{"Self": null}', '{"Self": {"DNSName": ""}}', "[]"):
            self.assertIsNone(self.status({"ace-music": ["active", ""]}, tailscale=bad)["host"], bad)

    def test_nothing_asked_while_stopped(self):
        out = self.status({"ace-music": ["inactive", ""], "yue2-groove": ["deactivating", "7"]})
        self.assertEqual((out["readiness"], out["host"], self.paths), ({}, None, []))
        self.assertNotIn("tailscale", self.log())

    def test_queued_start_is_activating(self):
        out = self.status({"ace-music": ["inactive", "1592"], "yue2-groove": ["deactivating", "1619"],
                           "llama": ["inactive", "0"], "chatterbox": ["failed", "9"]})
        self.assertEqual((out["units"]["ace-music"], out["units"]["yue2-groove"], out["units"]["llama"],
                          out["units"]["chatterbox"]), ("activating", "deactivating", "inactive", "activating"))


if __name__ == "__main__":
    unittest.main()
