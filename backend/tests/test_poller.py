"""Poller tests: flap rule, scheduling, status log. Fake clock and fake probe, no real pings."""
import os
import sqlite3
import tempfile
import threading
import unittest
from unittest import mock

import db
import poller as poller_module
from poller import BURST_DURATION, BURST_INTERVAL, INTERVAL, Poller


class Clock:
    """Stands in for the time module inside poller.py."""

    def __init__(self):
        self.now = 1000.0

    def monotonic(self):
        return self.now

    def time(self):
        return 1_700_000_000 + self.now


class StopLoop(BaseException):
    """Ends Poller._run from the outside (it only catches Exception)."""


class PollerTest(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        mock.patch.object(poller_module, "time", self.clock).start()
        self.addCleanup(mock.patch.stopall)
        self.up = {"a": True, "b": False}
        self.probed = []
        self.poller = Poller(self.probe, ["a", "b"])

    def probe(self, key):
        self.probed.append(key)
        answer = self.up[key]
        if isinstance(answer, Exception):
            raise answer
        return answer

    def online(self, key="a"):
        return self.poller.snapshot()[key]["online"]

    # ---- flap rule

    def test_first_observation_is_taken_as_is(self):
        self.poller.poll_once()
        self.assertEqual((self.online("a"), self.online("b")), (True, False))

    def test_down_needs_two_failed_probes_in_a_row(self):
        self.poller.poll_once()
        self.up["a"] = False
        self.assertEqual(self.poller._check("a"), (True, False))
        self.assertEqual(self.poller._check("a"), (False, True))
        self.assertEqual(self.poller._check("a"), (False, False))

    def test_an_answer_between_two_failures_resets_the_count(self):
        self.poller.poll_once()
        for up in (False, True, False):
            self.up["a"] = up
            self.poller._check("a")
        self.assertIs(self.online(), True)

    def test_up_needs_one_answer(self):
        self.poller.poll_once()
        self.up["b"] = True
        self.assertEqual(self.poller._check("b"), (True, True))

    # ---- cache

    def test_checked_at_follows_every_probe(self):
        self.poller.poll_once()
        before = self.poller.snapshot()["a"]["checked_at"]
        self.clock.now += 10
        self.poller._check("a")
        self.assertEqual(self.poller.snapshot()["a"]["checked_at"], before + 10)

    def test_snapshot_is_a_copy(self):
        self.poller.poll_once()
        self.poller.snapshot()["a"]["online"] = "changed by caller"
        self.assertIs(self.online(), True)

    def test_snapshot_and_burst_do_not_wait_for_a_slow_probe(self):
        self.poller.poll_once()
        probing, release = threading.Event(), threading.Event()

        def slow(_key):
            probing.set()
            release.wait(5)
            return True

        self.poller._probe = slow
        checker = threading.Thread(target=self.poller._check, args=("a",), daemon=True)
        checker.start()
        self.addCleanup(checker.join, 5)
        self.addCleanup(release.set)
        self.assertTrue(probing.wait(5))

        def read():
            self.poller.snapshot()
            self.poller.burst("a")

        reader = threading.Thread(target=read, daemon=True)
        reader.start()
        reader.join(2)
        self.assertFalse(reader.is_alive(), "snapshot/burst waited for the probe")

    # ---- scheduling

    def test_normal_interval(self):
        self.poller.poll_once()
        self.assertEqual(self.poller._due_keys(), [])
        self.assertEqual(self.poller._seconds_until_next(), INTERVAL)
        self.clock.now += INTERVAL
        self.assertEqual(self.poller._due_keys(), ["a", "b"])

    def test_burst_probes_that_machine_now_and_often_until_it_ends(self):
        self.poller.poll_once()
        self.poller.burst("a")
        self.assertEqual(self.poller._due_keys(), ["a"])
        self.assertTrue(self.poller._wake.is_set())
        self.poller._reschedule("a")
        self.assertEqual(self.poller._seconds_until_next(), BURST_INTERVAL)
        self.clock.now += BURST_DURATION
        self.poller._reschedule("a")
        self.poller._reschedule("b")
        self.assertEqual(self.poller._seconds_until_next(), INTERVAL)

    # ---- the thread's loop, run here with a fake wait()

    def run_loop(self, steps):
        """Run Poller._run; steps[i]() runs in place of the i-th wait, then the loop ends."""
        steps = iter(steps)

        def wait(seconds):
            step = next(steps, None)
            if step is None:
                raise StopLoop
            self.clock.now += seconds
            step()

        self.poller._wake = mock.Mock()
        self.poller._wake.wait.side_effect = wait
        with self.assertRaises(StopLoop):
            self.poller._run()

    def use_temp_db(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = os.path.join(directory.name, "test.db")
        mock.patch.object(db, "DB_PATH", path).start()
        return path

    def test_log_gets_startup_rows_and_then_only_transitions(self):
        path = self.use_temp_db()
        self.poller.poll_once()
        nothing = lambda: None  # noqa: E731
        self.run_loop([nothing, lambda: self.up.update(a=False), nothing, nothing, nothing])
        conn = sqlite3.connect(path)
        self.addCleanup(conn.close)
        rows = conn.execute("SELECT machine, online FROM status_log ORDER BY id").fetchall()
        self.assertEqual(rows, [("a", 1), ("b", 0), ("a", 0)])

    def test_a_broken_db_does_not_stop_polling(self):
        self.poller.poll_once()
        with mock.patch.object(db, "connect", side_effect=sqlite3.OperationalError("disk full")):
            with self.assertLogs("poller", "ERROR"):
                self.run_loop([lambda: self.up.update(b=True)])
        self.assertIs(self.online("b"), True)

    def test_a_raising_probe_does_not_stop_the_other_machine(self):
        self.use_temp_db()
        self.poller.poll_once()
        self.probed.clear()
        self.up["a"] = RuntimeError("probe broke")
        with self.assertLogs("poller", "ERROR"):
            self.run_loop([lambda: None])
        self.assertEqual(self.probed, ["a", "b"])


if __name__ == "__main__":
    unittest.main()
