"""SQLite status-logging. Ingen server-process — bare sqlite3 fra stdlib."""
import os
import sqlite3
import time

DB_PATH = os.path.join(os.path.dirname(__file__), "dashboard.db")


def _conn():
    return sqlite3.connect(DB_PATH)


def init():
    """Opret tabellen hvis den ikke findes. Kaldes ved opstart."""
    with _conn() as c:
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS status_log (
                id      INTEGER PRIMARY KEY AUTOINCREMENT,
                ts      INTEGER NOT NULL,
                machine TEXT    NOT NULL,
                online  INTEGER NOT NULL
            )
            """
        )


def log_status(machine, online):
    """Gem ét status-datapunkt (kaldes ved hvert poll)."""
    with _conn() as c:
        c.execute(
            "INSERT INTO status_log (ts, machine, online) VALUES (?, ?, ?)",
            (int(time.time()), machine, 1 if online else 0),
        )
