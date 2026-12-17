"""HTTP client for the llama.cpp router. The only module that knows its API (design Artifact 1-3).

Never raises: list_models() returns None on any error, load/unload return an ActionResult.
"""
import json
import logging
import os
import socket
import urllib.error
import urllib.request

from ai import config

log = logging.getLogger("lab")

LIST_TIMEOUT = 2
LOAD_TIMEOUT = 60
UNLOAD_TIMEOUT = 30

_STATES = {"loaded": "loaded", "loading": "loading", "sleeping": "sleeping", "unloaded": "unloaded",
           "downloading": "unloaded", "incomplete": "unloaded", "downloaded": "unloaded"}


def _base():
    return os.environ.get("LAB_ROUTER_URL", "http://192.168.0.168:8001").rstrip("/")


def list_models():
    try:
        with urllib.request.urlopen(_base() + "/models", timeout=LIST_TIMEOUT) as res:
            data = json.loads(res.read().decode("utf-8"))
        entries = data.get("data") if isinstance(data, dict) else None
        if not isinstance(entries, list):
            log.warning("router list: no data list")
            return None
        keys = [g["key"] for g in config.GPUS]
        out = []
        for e in entries:
            if not isinstance(e, dict) or e.get("source") != "preset" or e.get("id") == "default":
                continue
            st = e.get("status")
            if not isinstance(st, dict):
                out.append({"id": e.get("id"), "gpus": list(keys), "state": "unknown", "ctx": None})
                continue
            out.append({"id": e.get("id"), "gpus": _gpus(st.get("args")), "state": _state(st), "ctx": _ctx(st.get("args"))})
        return out
    except Exception as e:
        log.warning("router list: %s", e)
        return None


def _state(st):
    if st.get("failed") is True:
        return "failed"
    return _STATES.get(st.get("value"), "unknown")


def _flag_int(args, names):
    """Integer value of the first exact flag in names (`--flag value` or `--flag=value`); None if absent or not an int."""
    if not isinstance(args, list):
        return None
    for i, a in enumerate(args):
        if not isinstance(a, str):
            continue
        tok = a.strip()
        low = tok.lower()
        raw = None
        if low in names:
            raw = args[i + 1] if i + 1 < len(args) else None
        elif "=" in low and low.split("=", 1)[0] in names:
            raw = tok.split("=", 1)[1]
        if raw is None:
            continue
        try:
            return int(str(raw).strip())
        except ValueError:
            return None
    return None


def _ctx(args):
    """Context tokens one request can use: `--ctx-size` divided over `--parallel` slots. None if unknown or 0 (model default)."""
    total = _flag_int(args, ("--ctx-size", "-c"))
    if total is None or total <= 0:
        return None
    slots = _flag_int(args, ("--parallel", "-np"))
    return total // slots if slots and slots > 1 else total


def _gpus(args):
    """GPU keys from the exact --device flag; no flag means every configured GPU."""
    value = None
    if isinstance(args, list):
        for i, a in enumerate(args):
            if not isinstance(a, str):
                continue
            tok = a.strip()
            low = tok.lower()
            if low == "--device":
                if i + 1 < len(args) and isinstance(args[i + 1], str):
                    value = args[i + 1]
                break
            if low.startswith("--device="):
                value = tok.split("=", 1)[1]
                break
    if value is None:
        return [g["key"] for g in config.GPUS]
    names = {p.strip().lower() for p in value.split(",") if p.strip()}
    if "none" in names:
        return []
    return [g["key"] for g in config.GPUS if f"cuda{g['cuda']}" in names]


def load(model_id):
    return _post("/models/load", model_id, LOAD_TIMEOUT, unload=False)


def unload(model_id):
    return _post("/models/unload?wait=1", model_id, UNLOAD_TIMEOUT, unload=True)


def _post(path, model_id, timeout, unload):
    what = ("unload " if unload else "load ") + str(model_id)
    req = urllib.request.Request(
        _base() + path,
        data=json.dumps({"model": model_id}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            res.read()
        return {"ok": True}
    except urllib.error.HTTPError as e:
        result = _map_http_error(e, unload)
    except Exception as e:
        result = _map_exception(e)
    if not result["ok"]:
        log.warning("router %s: %s %s", what, result["error"], result.get("detail", ""))
    return result


def _map_http_error(e, unload):
    message = ""
    try:
        body = json.loads(e.read().decode("utf-8", "replace"))
        message = str(body["error"]["message"])
    except Exception:
        pass
    if "is not found" in message or (e.code == 404 and not unload):
        return {"ok": False, "error": "unknown_model"}
    if "is already running" in message:
        return {"ok": False, "error": "already_running"}
    if "model limit reached" in message:
        return {"ok": False, "error": "busy"}
    if unload and "is not running" in message:
        return {"ok": True}
    return {"ok": False, "error": "failed", "detail": (message or f"HTTP {e.code}")[:200]}


def _map_exception(e):
    reason = e.reason if isinstance(e, urllib.error.URLError) else e
    if isinstance(reason, ConnectionRefusedError):
        return {"ok": False, "error": "llama_not_running"}
    if isinstance(reason, (TimeoutError, socket.timeout)) or "timed out" in str(reason):
        return {"ok": False, "error": "failed", "detail": "timeout"}
    return {"ok": False, "error": "failed", "detail": str(reason)[:200] or type(e).__name__}
