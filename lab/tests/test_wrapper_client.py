"""Tests for ai.wrapper_client. Pre-written with task T2: workers must not edit.

subprocess.run is patched as ai.wrapper_client.subprocess.run, so the module must
`import subprocess` and call `subprocess.run(...)`.
"""
import json
import os
import subprocess
import unittest
from unittest import mock

from ai import wrapper_client
from tests._helpers import wrapper_raw

ENV = {"LAB_BS_HOST": "dakrist@192.0.2.1", "LAB_SSH_KEY": "/k/id", "LAB_KNOWN_HOSTS": "/k/known"}


def done(code=0, out="", err=""):
    return subprocess.CompletedProcess(args=[], returncode=code, stdout=out, stderr=err)


@mock.patch.dict(os.environ, ENV)
class Status(unittest.TestCase):
    def test_ok_returns_parsed_dict(self):
        with mock.patch("ai.wrapper_client.subprocess.run", return_value=done(0, json.dumps(wrapper_raw()))) as run:
            self.assertEqual(wrapper_client.status(), wrapper_raw())
        argv = run.call_args.args[0]
        self.assertEqual(argv[0], "ssh")
        self.assertEqual(argv[-2:], ["dakrist@192.0.2.1", "status"])
        joined = " ".join(argv)
        for opt in ("BatchMode=yes", "ConnectTimeout=3", "StrictHostKeyChecking=yes",
                    "UserKnownHostsFile=/k/known"):
            self.assertIn(opt, joined)
        self.assertIn("-i", argv)
        self.assertEqual(argv[argv.index("-i") + 1], "/k/id")
        self.assertEqual(run.call_args.kwargs.get("timeout"), 6)

    def test_timeout_returns_none(self):
        # design test 1 (client part)
        with mock.patch("ai.wrapper_client.subprocess.run",
                        side_effect=subprocess.TimeoutExpired(cmd="ssh", timeout=6)):
            self.assertIsNone(wrapper_client.status())

    def test_ssh_error_returns_none(self):
        with mock.patch("ai.wrapper_client.subprocess.run", return_value=done(255, "", "no route")):
            self.assertIsNone(wrapper_client.status())

    def test_oserror_returns_none(self):
        with mock.patch("ai.wrapper_client.subprocess.run", side_effect=FileNotFoundError("ssh")):
            self.assertIsNone(wrapper_client.status())

    def test_nonzero_exit_with_json_returns_none(self):
        with mock.patch("ai.wrapper_client.subprocess.run", return_value=done(1, json.dumps(wrapper_raw()))):
            self.assertIsNone(wrapper_client.status())

    def test_invalid_json_returns_none(self):
        # design test 25
        for out in ("not json", "[1,2]", json.dumps({"gpus": []}), ""):
            with mock.patch("ai.wrapper_client.subprocess.run", return_value=done(0, out)):
                self.assertIsNone(wrapper_client.status(), out)


@mock.patch.dict(os.environ, ENV)
class Actions(unittest.TestCase):
    def test_start_ok(self):
        with mock.patch("ai.wrapper_client.subprocess.run", return_value=done(0)) as run:
            self.assertEqual(wrapper_client.start("comfyui@5070"), {"ok": True})
        argv = run.call_args.args[0]
        self.assertEqual(argv[-3:], ["dakrist@192.0.2.1", "start", "comfyui@5070"])
        self.assertEqual(run.call_args.kwargs.get("timeout"), 10)

    def test_stop_ok(self):
        with mock.patch("ai.wrapper_client.subprocess.run", return_value=done(0)) as run:
            self.assertEqual(wrapper_client.stop("llama"), {"ok": True})
        self.assertEqual(run.call_args.args[0][-2:], ["stop", "llama"])

    def test_unknown_unit_never_calls_ssh(self):
        with mock.patch("ai.wrapper_client.subprocess.run") as run:
            r = wrapper_client.start("nginx")
        self.assertEqual(r["ok"], False)
        self.assertEqual(r["error"], "unknown_unit")
        run.assert_not_called()

    def test_exit_2_is_unknown_unit(self):
        # design test 21 (first half)
        with mock.patch("ai.wrapper_client.subprocess.run", return_value=done(2, "", "bad")):
            r = wrapper_client.start("chatterbox")
        self.assertEqual((r["ok"], r["error"]), (False, "unknown_unit"))

    def test_exit_1_is_failed_with_detail(self):
        with mock.patch("ai.wrapper_client.subprocess.run", return_value=done(1, "", "  Unit failed.\n")):
            r = wrapper_client.stop("chatterbox")
        self.assertEqual((r["ok"], r["error"], r["detail"]), (False, "failed", "Unit failed."))

    def test_exit_255_is_not_ready(self):
        with mock.patch("ai.wrapper_client.subprocess.run", return_value=done(255, "", "Connection refused")):
            r = wrapper_client.start("llama")
        self.assertEqual((r["ok"], r["error"]), (False, "not_ready"))

    def test_timeout_is_failed_timeout(self):
        # design test 21 (second half)
        with mock.patch("ai.wrapper_client.subprocess.run",
                        side_effect=subprocess.TimeoutExpired(cmd="ssh", timeout=10)):
            r = wrapper_client.start("llama")
        self.assertEqual((r["ok"], r["error"], r["detail"]), (False, "failed", "timeout"))

    def test_oserror_is_failed(self):
        with mock.patch("ai.wrapper_client.subprocess.run", side_effect=FileNotFoundError("ssh")):
            r = wrapper_client.stop("llama")
        self.assertEqual((r["ok"], r["error"]), (False, "failed"))

    def test_detail_is_capped(self):
        with mock.patch("ai.wrapper_client.subprocess.run", return_value=done(1, "", "x" * 1000)):
            r = wrapper_client.start("llama")
        self.assertLessEqual(len(r["detail"]), 200)


if __name__ == "__main__":
    unittest.main()
