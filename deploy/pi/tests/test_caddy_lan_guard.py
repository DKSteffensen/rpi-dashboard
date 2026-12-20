"""Tests for deploy/pi/caddy-lan-guard.py (v0.3 design Artifact 2 "Pi Caddy: LAN guard", T5).

The fixture has the shape of the real /etc/caddy/Caddyfile on the Pi (2026-12-19).
The script runs as a subprocess, as it will on the Pi.
"""
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "caddy-lan-guard.py")

# Mixed indentation on purpose: the real file has it.
FIXTURE = textwrap.dedent("""\
    dashboard.dakrist.dev {
            handle /api/lab/* {
                    reverse_proxy 192.168.0.194:5100
            }
        tls {
            dns cloudflare {env.CF_API_TOKEN}
        }
        reverse_proxy 127.0.0.1:5000
    }

    test.dashboard.dakrist.dev {
            handle /api/lab/* {
                    reverse_proxy 192.168.0.194:5101
            }
        tls {
            dns cloudflare {env.CF_API_TOKEN}
        }
        reverse_proxy 192.168.0.194:5000
    }
""")

EXPECTED = textwrap.dedent("""\
    dashboard.dakrist.dev {
    \ttls {
    \t\tdns cloudflare {env.CF_API_TOKEN}
    \t}
    \troute {
    \t\t@lan_blocked {
    \t\t\tnot remote_ip 100.64.0.0/10 fd7a:115c:a1e0::/48 127.0.0.1/8 ::1
    \t\t\tnot {
    \t\t\t\tremote_ip 192.168.0.168
    \t\t\t\tmethod POST
    \t\t\t\tpath /api/boot/bs
    \t\t\t}
    \t\t}
    \t\trespond @lan_blocked 403
    \t\thandle /api/lab/* {
    \t\t\treverse_proxy 192.168.0.194:5100
    \t\t}
    \t\treverse_proxy 127.0.0.1:5000
    \t}
    }

    test.dashboard.dakrist.dev {
    \ttls {
    \t\tdns cloudflare {env.CF_API_TOKEN}
    \t}
    \troute {
    \t\t@lan_blocked {
    \t\t\tnot remote_ip 100.64.0.0/10 fd7a:115c:a1e0::/48 127.0.0.1/8 ::1
    \t\t}
    \t\trespond @lan_blocked 403
    \t\thandle /api/lab/* {
    \t\t\treverse_proxy 192.168.0.194:5101
    \t\t}
    \t\treverse_proxy 192.168.0.194:5000
    \t}
    }
""")


class Guard(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def write(self, text, name="Caddyfile"):
        p = os.path.join(self.tmp.name, name)
        with open(p, "w") as f:
            f.write(text)
        return p

    def run_guard(self, *args):
        return subprocess.run([sys.executable, "-I", SCRIPT, *args], capture_output=True, text=True, timeout=20)

    def dry(self, text):
        return self.run_guard("--dry-run", self.write(text))

    def assert_refused(self, text, why=""):
        src = self.write(text)
        out = os.path.join(self.tmp.name, "out")
        r = self.run_guard(src, out)
        self.assertEqual(r.returncode, 1, (why, r.stdout, r.stderr))
        self.assertFalse(os.path.exists(out), why)
        self.assertTrue(r.stderr.strip(), why)
        with open(src) as f:
            self.assertEqual(f.read(), text, why)
        return r

    def test_dry_run_gives_artifact_2_shape(self):
        r = self.dry(FIXTURE)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, EXPECTED)

    def test_prod_has_exception_staging_not(self):
        out = self.dry(FIXTURE).stdout
        prod, staging = out.split("\n\n", 1)
        self.assertIn("path /api/boot/bs", prod)
        self.assertIn("remote_ip 192.168.0.168", prod)
        self.assertNotIn("/api/boot/bs", staging)
        self.assertNotIn("192.168.0.168", staging)

    def test_writes_output_and_leaves_input(self):
        src = self.write(FIXTURE)
        before = os.stat(src)
        out = os.path.join(self.tmp.name, "Caddyfile.new")
        r = self.run_guard(src, out)
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(out) as f:
            self.assertEqual(f.read(), EXPECTED)
        with open(src) as f:
            self.assertEqual(f.read(), FIXTURE)
        self.assertEqual(os.stat(src).st_mtime_ns, before.st_mtime_ns)

    def test_refuses_same_input_and_output(self):
        src = self.write(FIXTURE)
        r = self.run_guard(src, src)
        self.assertEqual(r.returncode, 1)
        with open(src) as f:
            self.assertEqual(f.read(), FIXTURE)

    def test_second_run_refuses(self):
        r = self.assert_refused(EXPECTED, "second run")
        self.assertIn("lan_blocked", r.stderr)

    def test_unknown_directive_refuses(self):
        self.assert_refused(FIXTURE.replace("    reverse_proxy 127.0.0.1:5000\n",
                                            "    frobnicate on\n    reverse_proxy 127.0.0.1:5000\n"), "unknown")

    def test_missing_site_refuses(self):
        prod_only = FIXTURE.split("\n\n")[0] + "\n"
        self.assert_refused(prod_only, "missing site")

    def test_extra_site_refuses(self):
        self.assert_refused(FIXTURE + "\nother.example {\n\trespond 200\n}\n", "extra site")

    def test_unexpected_shapes_refuse(self):
        cases = {
            "global options": "{\n\temail a@b.c\n}\n\n" + FIXTURE,
            "import": FIXTURE.replace("    reverse_proxy 127.0.0.1:5000\n", "    import common\n"),
            "snippet": "(common) {\n\tencode gzip\n}\n\n" + FIXTURE,
            "route already": FIXTURE.replace("    reverse_proxy 127.0.0.1:5000\n",
                                             "    route {\n        reverse_proxy 127.0.0.1:5000\n    }\n"),
            "two addresses": FIXTURE.replace("dashboard.dakrist.dev {", "dashboard.dakrist.dev, x.dev {", 1),
            "unbalanced": FIXTURE + "}\n",
        }
        for why, text in cases.items():
            with self.subTest(why=why):
                self.assert_refused(text, why)

    def test_order_differing_from_caddy_refuses(self):
        # At site level Caddy runs handle before reverse_proxy whatever the file says;
        # inside route the written order would win, so a different file order is refused.
        swapped = FIXTURE.replace(
            "        handle /api/lab/* {\n                reverse_proxy 192.168.0.194:5100\n        }\n"
            "    tls {\n        dns cloudflare {env.CF_API_TOKEN}\n    }\n    reverse_proxy 127.0.0.1:5000\n",
            "    tls {\n        dns cloudflare {env.CF_API_TOKEN}\n    }\n    reverse_proxy 127.0.0.1:5000\n"
            "        handle /api/lab/* {\n                reverse_proxy 192.168.0.194:5100\n        }\n")
        self.assertNotEqual(swapped, FIXTURE)
        self.assert_refused(swapped, "order")

    def test_two_handlers_of_one_directive_refuse(self):
        two = FIXTURE.replace("    reverse_proxy 127.0.0.1:5000\n",
                              "    handle /api/x/* {\n        respond 404\n    }\n    reverse_proxy 127.0.0.1:5000\n", 1)
        self.assert_refused(two, "two handle blocks")

    def test_scheme_in_address_refuses(self):
        self.assert_refused(FIXTURE.replace("dashboard.dakrist.dev {", "https://dashboard.dakrist.dev {", 1), "scheme")

    def test_caddy_order_rewrite_before_try_files(self):
        head = "dashboard.dakrist.dev {\n"
        ok = FIXTURE.replace(head, head + "    rewrite /x /y\n    try_files {path} /\n", 1)
        self.assertEqual(self.dry(ok).returncode, 0)
        self.assert_refused(FIXTURE.replace(head, head + "    try_files {path} /\n    rewrite /x /y\n", 1),
                            "try_files before rewrite")

    def test_site_options_stay_outside(self):
        with_log = FIXTURE.replace("    reverse_proxy 127.0.0.1:5000\n", "    log\n    reverse_proxy 127.0.0.1:5000\n", 1)
        r = self.dry(with_log)
        self.assertEqual(r.returncode, 0, r.stderr)
        prod = r.stdout.split("\n\n")[0]
        self.assertLess(prod.index("\tlog\n"), prod.index("\troute {"))
        self.assertNotIn("\t\tlog", prod)

    def test_encode_goes_inside(self):
        with_enc = FIXTURE.replace("        handle /api/lab/* {\n                reverse_proxy 192.168.0.194:5100",
                                   "    encode gzip\n        handle /api/lab/* {\n                reverse_proxy 192.168.0.194:5100", 1)
        r = self.dry(with_enc)
        self.assertEqual(r.returncode, 0, r.stderr)
        prod = r.stdout.split("\n\n")[0]
        self.assertLess(prod.index("respond @lan_blocked 403"), prod.index("\t\tencode gzip"))
        self.assertLess(prod.index("\t\tencode gzip"), prod.index("\t\thandle /api/lab/*"))


if __name__ == "__main__":
    unittest.main()
