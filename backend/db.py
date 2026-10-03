"""SQLite status log. No server process, just sqlite3 from the stdlib.

Only the poller thread writes here: one row per machine at startup, then one
row per state transition. Keeps SD-card writes on the Pi to a minimum.
"""
import os
import sqlite3
import time

DB_PATH = os.path.join(os.path.dirname(__file__), "dashboard.db")


def connect():
    """Open a connection for the calling thread only (check_same_thread stays on)."""
    return sqlite3.connect(DB_PATH)


def init(conn):
    """Create the table if it doesn't exist. Existing rows are left untouched."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS status_log (
            id      INTEGER PRIMARY KEY AUTOINCREMENT,
            ts      INTEGER NOT NULL,
            machine TEXT    NOT NULL,
            online  INTEGER NOT NULL
        )
        """
    )
    conn.commit()


def log_status(conn, machine, online):
    """Store one state observation (startup or transition)."""
    conn.execute(
        "INSERT INTO status_log (ts, machine, online) VALUES (?, ?, ?)",
        (int(time.time()), machine, 1 if online else 0),
    )
    conn.commit()
