"""Background status poller: the only thing that probes machines.

One daemon thread keeps an in-memory cache that /api/status reads. Request
threads only call snapshot() and burst(), which take the lock. Assumes one
process: under a multi-process server every worker would run its own poller and
cache.

Scheduling uses time.monotonic(); the Pi has no RTC and its wall clock jumps
when NTP syncs after boot. Only checked_at (shown to clients) is wall-clock.
"""
import logging
import os
import threading
import time

import db

INTERVAL = 10.0        # normal seconds between probes of a machine
BURST_INTERVAL = 2.0   # seconds between probes right after wake/shutdown
BURST_DURATION = 90.0  # how long burst mode lasts
FAILS_FOR_DOWN = 2     # consecutive failed probes before a machine counts as down

log = logging.getLogger("poller")


class Poller:
    def __init__(self, probe, keys):
        self._probe = probe
        self._keys = list(keys)
        self._lock = threading.Lock()  # guards everything below
        self._wake = threading.Event()
        self._cache = {}  # key -> {"online": bool, "checked_at": unix seconds}
        self._fails = {k: 0 for k in self._keys}
        now = time.monotonic()
        self._next_due = {k: now for k in self._keys}
        self._burst_until = {k: 0.0 for k in self._keys}

    # ---- public ----------------------------------------------------------

    def start(self):
        """Poll once synchronously so the cache is never empty, then start the thread."""
        self.poll_once()
        threading.Thread(target=self._run, name="poller", daemon=True).start()
        log.info("poller started (pid %d)", os.getpid())

    def poll_once(self):
        for key in self._keys:
            self._check(key)
            self._reschedule(key)

    def snapshot(self):
        with self._lock:
            return {k: dict(v) for k, v in self._cache.items()}

    def burst(self, key):
        """Probe `key` every BURST_INTERVAL for BURST_DURATION, starting now."""
        with self._lock:
            now = time.monotonic()
            self._burst_until[key] = now + BURST_DURATION
            self._next_due[key] = now
        self._wake.set()
        log.info("burst %s for %ds", key, BURST_DURATION)

    # ---- internals -------------------------------------------------------

    def _check(self, key):
        """Probe one machine and apply the flap rule. Returns (online, changed)."""
        ok = self._probe(key)  # never under the lock: may take up to a few seconds
        log.debug("probe %s -> %s", key, ok)
        with self._lock:
            prev = self._cache.get(key)
            if ok:
                self._fails[key] = 0
                online = True
            else:
                self._fails[key] += 1
                # First observation is taken as-is; afterwards down needs N fails in a row.
                if prev is None or self._fails[key] >= FAILS_FOR_DOWN:
                    online = False
                else:
                    online = prev["online"]
            self._cache[key] = {"online": online, "checked_at": int(time.time())}
        changed = prev is not None and prev["online"] != online
        if changed:
            log.info("%s is now %s", key, "online" if online else "offline")
        return online, changed

    def _due_keys(self):
        now = time.monotonic()
        with self._lock:
            return [k for k in self._keys if self._next_due[k] <= now]

    def _reschedule(self, key):
        now = time.monotonic()
        with self._lock:
            bursting = self._burst_until[key] > now
            self._next_due[key] = now + (BURST_INTERVAL if bursting else INTERVAL)

    def _seconds_until_next(self):
        with self._lock:
            return max(0.0, min(self._next_due.values()) - time.monotonic())

    def _run(self):
        # The connection lives in this thread only; nothing else touches the DB.
        # A broken DB must not stop polling, so the cache keeps updating without it.
        try:
            conn = db.connect()
            db.init(conn)
            for key, state in self.snapshot().items():  # first observation, from start()
                db.log_status(conn, key, state["online"])
        except Exception:
            log.exception("status log unavailable; polling continues without it")
            conn = None
        while True:
            for key in self._due_keys():
                try:
                    online, changed = self._check(key)
                    if changed and conn is not None:
                        db.log_status(conn, key, online)
                except Exception:
                    log.exception("poll of %s failed", key)
                self._reschedule(key)
            self._wake.wait(self._seconds_until_next())
            # burst() updates next_due before set(), so clearing here loses nothing.
            self._wake.clear()
