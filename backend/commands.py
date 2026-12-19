"""Machine commands: probe (status), Wake-on-LAN and SSH shutdown.

Runs on the Pi. All calls are short and fault-tolerant; nothing here may hang
a request because a machine is offline. With DASHBOARD_ENV=dev the
implementations are swapped for the in-memory simulation in mock.py.
"""
import os
import subprocess

ENV = "dev" if os.environ.get("DASHBOARD_ENV") == "dev" else "prod"

# Source of truth for the machines. Keys (p53/bs) are used in API routes and the DB.
MACHINES = {
    "p53": {
        "name": "P53",
        "ip": "192.168.0.199",
        "mac": "98:FA:9B:D8:1C:27",
        "ssh_user": "root",
        "shutdown_cmd": "poweroff",
        "headless": False,
    },
    "bs": {
        "name": "Battlestation",
        "ip": "192.168.0.168",
        "mac": "04:92:26:BE:4A:E3",
        "ssh_user": "dakrist",
        "shutdown_cmd": "sudo poweroff",
        "headless": True,  # supports a headless power-on (v0.3)
    },
}


def probe(key):
    """True if the machine answers one ping within 1 s."""
    try:
        result = subprocess.run(
            ["ping", "-c1", "-W1", MACHINES[key]["ip"]],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=3,
        )
        return result.returncode == 0
    except Exception:
        return False


def wake(key):
    """Send a WoL magic packet. Raises on failure (caught in app.py)."""
    mac = MACHINES[key]["mac"]
    subprocess.run(["wakeonlan", mac], timeout=5, check=True)


def shutdown(key):
    """Shut the machine down over SSH. Raises on failure (caught in app.py)."""
    m = MACHINES[key]
    target = "{}@{}".format(m["ssh_user"], m["ip"])
    subprocess.run(
        ["ssh", "-o", "ConnectTimeout=5", target, m["shutdown_cmd"]],
        timeout=10,
        check=True,
    )


# The one place dev mode is decided: swap in the simulation.
if ENV == "dev":
    from mock import probe, shutdown, wake  # noqa: E402,F401,F811
