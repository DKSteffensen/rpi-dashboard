"""SSH to the battlestation forced-command wrapper (design Artifact 2). Never raises."""
import json
import logging
import os
import subprocess

from ai import config

log = logging.getLogger("lab")

STATUS_TIMEOUT = 6
ACTION_TIMEOUT = 10


def _argv(*words):
    return [
        "ssh",
        "-i", os.environ.get("LAB_SSH_KEY", ""),
        "-o", "BatchMode=yes",
        "-o", "ConnectTimeout=3",
        "-o", "StrictHostKeyChecking=yes",
        "-o", "UserKnownHostsFile=" + os.environ.get("LAB_KNOWN_HOSTS", ""),
        os.environ.get("LAB_BS_HOST", ""),
        *words,
    ]


def status():
    """The wrapper's raw status dict, or None if it didn't answer with valid JSON."""
    try:
        r = subprocess.run(_argv("status"), capture_output=True, text=True, timeout=STATUS_TIMEOUT)
        if r.returncode != 0:
            log.warning("wrapper status: exit %s: %s", r.returncode, (r.stderr or "").strip()[:200])
            return None
        data = json.loads(r.stdout)
        if isinstance(data, dict) and isinstance(data.get("gpus"), list) and isinstance(data.get("units"), dict):
            return data
        log.warning("wrapper status: unexpected JSON shape")
    except subprocess.TimeoutExpired:
        log.warning("wrapper status: timeout")
    except Exception as e:
        log.warning("wrapper status: %s", e)
    return None


def start(unit):
    return _action("start", unit)


def stop(unit):
    return _action("stop", unit)


def _action(verb, unit):
    if unit not in [u["id"] for u in config.UNITS]:
        return {"ok": False, "error": "unknown_unit"}
    try:
        r = subprocess.run(_argv(verb, unit), capture_output=True, text=True, timeout=ACTION_TIMEOUT)
    except subprocess.TimeoutExpired:
        log.warning("wrapper %s %s: timeout", verb, unit)
        return {"ok": False, "error": "failed", "detail": "timeout"}
    except Exception as e:
        log.warning("wrapper %s %s: %s", verb, unit, e)
        return {"ok": False, "error": "failed", "detail": str(e)[:200]}
    if r.returncode == 0:
        return {"ok": True}
    detail = (r.stderr or "").strip()[:200]
    log.warning("wrapper %s %s: exit %s: %s", verb, unit, r.returncode, detail)
    if r.returncode == 2:
        return {"ok": False, "error": "unknown_unit"}
    if r.returncode == 255:
        return {"ok": False, "error": "not_ready"}
    return {"ok": False, "error": "failed", "detail": detail}


def gui(verb):
    """Start or stop battlestation's desktop (v0.3 design Artifact 3 C). Never raises.

    Its own exit-code mapping: exit 2 here means an older wrapper without `gui`,
    not an unknown unit, so it doesn't reuse _action.
    """
    if verb not in ("start", "stop"):
        return {"ok": False, "error": "failed", "detail": "bad verb"}
    try:
        r = subprocess.run(_argv("gui", verb), capture_output=True, text=True, timeout=ACTION_TIMEOUT)
    except subprocess.TimeoutExpired:
        log.warning("wrapper gui %s: timeout", verb)
        return {"ok": False, "error": "failed", "detail": "timeout"}
    except Exception as e:
        log.warning("wrapper gui %s: %s", verb, e)
        return {"ok": False, "error": "failed", "detail": str(e)[:200]}
    if r.returncode == 0:
        return {"ok": True}
    detail = (r.stderr or "").strip()[:200]
    log.warning("wrapper gui %s: exit %s: %s", verb, r.returncode, detail)
    if r.returncode == 2:
        return {"ok": False, "error": "failed", "detail": "wrapper has no gui command"}
    if r.returncode == 255:
        return {"ok": False, "error": "not_ready"}
    return {"ok": False, "error": "failed", "detail": detail}
