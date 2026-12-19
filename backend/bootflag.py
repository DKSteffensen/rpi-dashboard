"""Boot flag: remembers a headless wake for BOOT_FLAG_TTL seconds (v0.3).

In memory only (never SQLite, never disk): a Pi app restart forgets every flag,
which means a desktop boot. `now` is always passed in (routes use
time.monotonic()), so the module has no clock of its own.
"""
import threading

BOOT_FLAG_TTL = 120  # seconds a headless wake stays valid

_flags = {}  # key -> monotonic time the headless wake was accepted
_lock = threading.Lock()


def set_mode(key, mode, now):
    """"headless" stores `now` for `key`; "desktop" deletes the entry."""
    with _lock:
        if mode == "headless":
            _flags[key] = now
        else:
            _flags.pop(key, None)


def claim(key, now):
    """Take and delete the flag. "headless" only if it existed and is at most BOOT_FLAG_TTL old."""
    with _lock:
        stored = _flags.pop(key, None)
    if stored is not None and now - stored <= BOOT_FLAG_TTL:
        return "headless"
    return "desktop"
