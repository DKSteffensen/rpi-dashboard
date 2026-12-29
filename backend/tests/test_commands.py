"""The real (prod) commands, with subprocess.run patched: nothing is ever executed.

commands.py is loaded a second time under another name with DASHBOARD_ENV=prod, so
the `commands` module the other tests share stays in mock mode.
"""
import importlib.util
import os
import subprocess
import unittest
from unittest import mock

PATH = os.path.join(os.path.dirname(__file__), "..", "commands.py")


def load_real_commands():
    spec = importlib.util.spec_from_file_location("commands_prod_under_test", PATH)
    module = importlib.util.module_from_spec(spec)
    with mock.patch.dict(os.environ, {"DASHBOARD_ENV": "prod"}):
        spec.loader.exec_module(module)
    return module


class RealCommandsTest(unittest.TestCase):
    def setUp(self):
        self.commands = load_real_commands()
        self.assertEqual(self.commands.ENV, "prod")
        # The module gets a stand-in for subprocess, so a mistake here can't run anything.
        self.sub = mock.Mock(DEVNULL=subprocess.DEVNULL)
        self.commands.subprocess = self.sub

    def test_shutdown_sends_exactly_the_command_the_locked_ssh_key_accepts(self):
        # authorized_keys on both machines compares the command to these strings.
        # Changing one means changing authorized_keys by hand on that machine too.
        for key, target, command in (
            ("p53", "root@192.168.0.199", "poweroff"),
            ("bs", "dakrist@192.168.0.168", "sudo poweroff"),
        ):
            with self.subTest(key=key):
                self.sub.run.reset_mock()
                self.commands.shutdown(key)
                self.sub.run.assert_called_once_with(
                    ["ssh", "-o", "ConnectTimeout=5", target, command], timeout=10, check=True
                )

    def test_shutdown_failure_reaches_the_caller(self):
        self.sub.run.side_effect = subprocess.CalledProcessError(255, ["ssh"])
        with self.assertRaises(subprocess.CalledProcessError):
            self.commands.shutdown("bs")

    def test_probe_is_true_only_for_an_answered_ping(self):
        self.sub.run.return_value = mock.Mock(returncode=0)
        self.assertIs(self.commands.probe("bs"), True)
        self.assertEqual(self.sub.run.call_args.args[0][-1], "192.168.0.168")
        self.sub.run.return_value = mock.Mock(returncode=1)
        self.assertIs(self.commands.probe("bs"), False)
        self.sub.run.side_effect = subprocess.TimeoutExpired(["ping"], 3)
        self.assertIs(self.commands.probe("bs"), False)


if __name__ == "__main__":
    unittest.main()
