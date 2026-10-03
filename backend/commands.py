"""Maskine-kommandoer: ping (status), Wake-on-LAN og SSH shutdown.

Kører på Pi'en. Alle kald er korte og fejl-tolerante — frontend skal aldrig
hænge fordi en maskine er offline.
"""
import os
import subprocess

# DASHBOARD_ENV=dev: maskinerne simuleres i hukommelsen, ingen subprocess kaldes.
ENV = "dev" if os.environ.get("DASHBOARD_ENV") == "dev" else "prod"

# Kilde til sandhed for de to maskiner. Nøglerne (p53/bs) bruges i API-routes.
MACHINES = {
    "p53": {
        "name": "P53",
        "ip": "192.168.0.199",
        "mac": "98:FA:9B:D8:1C:27",
        "ssh_user": "root",
        "shutdown_cmd": "poweroff",
    },
    "bs": {
        "name": "Battlestation",
        "ip": "192.168.0.168",
        "mac": "04:92:26:BE:4A:E3",
        "ssh_user": "dakrist",
        "shutdown_cmd": "sudo poweroff",
    },
}


# Simuleret tilstand (kun dev): key -> online
_mock_online = {key: False for key in MACHINES}

if ENV == "dev":
    print("DASHBOARD_ENV=dev: machine commands are mocked")


def ping(ip):
    """True hvis maskinen svarer på én ping inden for 2 sek."""
    if ENV == "dev":
        return any(
            _mock_online[key] for key, m in MACHINES.items() if m["ip"] == ip
        )
    try:
        result = subprocess.run(
            ["ping", "-c1", "-W2", ip],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
        )
        return result.returncode == 0
    except Exception:
        return False


def wake(key):
    """Send WoL magic packet. Kaster ved fejl (fanges i app.py)."""
    if ENV == "dev":
        _mock_online[key] = True
        return
    mac = MACHINES[key]["mac"]
    subprocess.run(["wakeonlan", mac], timeout=5, check=True)


def shutdown(key):
    """Luk maskinen ned via SSH. Kaster ved fejl (fanges i app.py)."""
    if ENV == "dev":
        _mock_online[key] = False
        return
    m = MACHINES[key]
    target = "{}@{}".format(m["ssh_user"], m["ip"])
    subprocess.run(
        ["ssh", "-o", "ConnectTimeout=5", target, m["shutdown_cmd"]],
        timeout=10,
        check=True,
    )
