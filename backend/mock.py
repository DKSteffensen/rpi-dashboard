"""In-memory machine simulation for DASHBOARD_ENV=dev. Nothing leaves the process.

Same interface as commands.probe / wake / shutdown, keyed by machine id.
Wake and shutdown take effect after MOCK_DELAY seconds, like real hardware,
so burst polling and flap protection can be observed locally.
"""
import threading
import time

MOCK_DELAY = 6.0

_lock = threading.Lock()
_online = {}   # key -> bool; unknown keys are offline
_pending = {}  # key -> (target state, monotonic time it takes effect)

print("DASHBOARD_ENV=dev: machine commands are mocked")


def probe(key):
    with _lock:
        pending = _pending.get(key)
        if pending and time.monotonic() >= pending[1]:
            _online[key] = pending[0]
            del _pending[key]
        return _online.get(key, False)


def _schedule(key, target):
    with _lock:
        _pending[key] = (target, time.monotonic() + MOCK_DELAY)


def wake(key):
    _schedule(key, True)


def shutdown(key):
    _schedule(key, False)
