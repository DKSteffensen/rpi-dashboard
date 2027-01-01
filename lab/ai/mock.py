"""In-memory stand-in for wrapper_client and router_client (design Artifact 4 "Mock").

Used whenever DASHBOARD_ENV isn't "prod". No threads: transitions are applied lazily
against time.monotonic() at the start of every call. One lock guards all state.
"""
import os
import threading
import time

from ai import config

START_SECONDS = 1.5
LOAD_SECONDS = 2.5
WARM_SECONDS = 6.0  # ACE Music: active, but still loading its models
SCENARIOS = ("default", "gaming", "not_ready", "headless")
ERRORS = ("not_ready", "unknown_unit", "unknown_model", "llama_not_running", "already_running", "busy", "failed")

# Model id -> VRAM in MiB per GPU key. Ids look like the router's presets.
MODELS = {
    "qwen3-14b-q4": {"5070": 7800},
    "gemma3-4b-q8": {"2070": 4200},
    "qwen3-30b-a3b-q4": {"5070": 7000, "2070": 3600},
}
# Model id -> context tokens per request (what the router's --ctx-size gives).
CTX = {"qwen3-14b-q4": 32768, "gemma3-4b-q8": 16384, "qwen3-30b-a3b-q4": 65536}
# VRAM per unit while it runs (llama's comes from the loaded model).
UNIT_MIB = {"comfyui@5070": 2300, "comfyui@2070": 2400, "chatterbox": 1500, "ace-music": 6200,
            "yue2-groove": 0}  # YuE2 holds nothing until a song runs
HOST = "battlestation.example.ts.net"  # made up: Open links lead nowhere in mock mode
DESKTOP_MIB = 310  # non-whitelisted: desktop compositor on the 5070
GAME_MIB = 6200  # non-whitelisted: a game, in the "gaming" scenario

_lock = threading.Lock()
_s = {}


def reset(scenario):
    if scenario not in SCENARIOS:
        raise ValueError(f"unknown scenario: {scenario}")
    with _lock:
        _s.clear()
        _s["not_ready"] = scenario == "not_ready"
        _s["gaming"] = scenario == "gaming"
        _s["force"] = None
        _s["warm_at"] = 0.0  # when ACE Music is ready
        # unit -> [state, target, deadline]
        _s["units"] = {u["id"]: ["inactive", None, None] for u in config.UNITS}
        # model id -> [state, deadline]
        _s["models"] = {m: ["unloaded", None] for m in MODELS}
        # display-manager.service: [state, target, deadline], like a unit
        _s["gui"] = ["inactive" if scenario == "headless" else "active", None, None]
        if scenario != "gaming":
            _s["units"]["llama"][0] = "active"
            _s["units"]["comfyui@5070"][0] = "active"
            _s["models"]["qwen3-14b-q4"][0] = "loaded"


def force_error(code):
    if code not in ERRORS:
        raise ValueError(f"unknown error code: {code}")
    with _lock:
        _s["force"] = code


def _apply(now):
    for u in [*_s["units"].values(), _s["gui"]]:
        if u[2] is not None and now >= u[2]:
            if u is _s["units"]["ace-music"] and u[1] == "active":
                _s["warm_at"] = u[2] + WARM_SECONDS
            u[0], u[1], u[2] = u[1], None, None
    if _s["units"]["llama"][0] != "active":
        for m in _s["models"].values():
            m[0], m[1] = "unloaded", None
    for m in _s["models"].values():
        if m[0] == "loading" and now >= m[1]:
            m[0], m[1] = "loaded", None


def _gate():
    """Common checks for every action. Returns an ActionResult to answer with, or None."""
    _apply(time.monotonic())
    if _s["force"]:
        code, _s["force"] = _s["force"], None
        return {"ok": False, "error": code}
    if _s["not_ready"]:
        return {"ok": False, "error": "not_ready"}
    return None


def status():
    with _lock:
        _apply(time.monotonic())
        if _s["not_ready"]:
            return None
        procs = {g["key"]: [] for g in config.GPUS}
        pid = 1000
        for unit, (state, _, _) in _s["units"].items():
            if state not in ("active", "deactivating"):
                continue
            if unit == "llama":
                for mid, (mstate, _) in _s["models"].items():
                    if mstate in ("loaded", "loading"):
                        for key, mib in MODELS[mid].items():
                            procs[key].append({"pid": pid, "used_mib": mib, "unit": "llama"})
            elif UNIT_MIB[unit]:
                gpu = next(u["gpu"] for u in config.UNITS if u["id"] == unit)
                procs[gpu].append({"pid": pid, "used_mib": UNIT_MIB[unit], "unit": unit})
            pid += 1
        first = config.GPUS[0]["key"]
        if _s["gui"][0] in ("active", "deactivating"):
            procs[first].append({"pid": 900, "used_mib": DESKTOP_MIB, "unit": None})
        if _s["gaming"]:
            procs[first].append({"pid": 901, "used_mib": GAME_MIB, "unit": None})
        totals = {"5070": 12227, "2070": 8192}
        gpus = []
        for g in config.GPUS:
            total = totals.get(g["key"], 8192)
            used = min(total, sum(p["used_mib"] for p in procs[g["key"]]))
            gpus.append({"uuid": g["uuid"], "name": "NVIDIA GeForce " + g["name"],
                         "memory_used_mib": used, "memory_total_mib": total, "processes": procs[g["key"]]})
        ready = {u["id"]: "ready" for u in config.UNITS if "port" in u and _s["units"][u["id"]][0] == "active"}
        if "ace-music" in ready and time.monotonic() < _s["warm_at"]:
            ready["ace-music"] = "warming"
        return {"gpus": gpus, "units": {u: v[0] for u, v in _s["units"].items()}, "gui": _s["gui"][0],
                "readiness": ready, "host": HOST if ready else None}


def start(unit):
    return _unit_action(unit, "active", "activating")


def stop(unit):
    return _unit_action(unit, "inactive", "deactivating")


def gui(verb):
    """Start or stop the mock desktop, like a unit action (v0.3)."""
    if verb == "start":
        return _transition(lambda: _s["gui"], "active", "activating")
    if verb == "stop":
        return _transition(lambda: _s["gui"], "inactive", "deactivating")
    return {"ok": False, "error": "failed", "detail": "bad verb"}


def _transition(get, target, between):
    with _lock:
        r = _gate()
        if r:
            return r
        u = get()
        if u[0] == target or u[1] == target:
            return {"ok": True}
        u[0], u[1], u[2] = between, target, time.monotonic() + START_SECONDS
        return {"ok": True}


def _unit_action(unit, target, between):
    with _lock:
        r = _gate()
        if r:
            return r
        if unit not in _s["units"]:
            return {"ok": False, "error": "unknown_unit"}
        u = _s["units"][unit]
        if u[0] == target or u[1] == target:
            return {"ok": True}
        until = time.monotonic() + START_SECONDS
        u[0], u[1], u[2] = between, target, until
        if target == "active":  # like Conflicts= in the real units
            for other in next(c for c in config.UNITS if c["id"] == unit).get("conflicts", ()):
                o = _s["units"][other]
                if "active" in (o[0], o[1]):
                    o[0], o[1], o[2] = "deactivating", "inactive", until
        return {"ok": True}


def list_models():
    with _lock:
        _apply(time.monotonic())
        if _s["not_ready"] or _s["units"]["llama"][0] != "active":
            return None
        return [{"id": mid, "gpus": [g["key"] for g in config.GPUS if g["key"] in MODELS[mid]], "state": st,
                 "ctx": CTX[mid]}
                for mid, (st, _) in _s["models"].items()]


def load(model_id):
    with _lock:
        r = _gate()
        if r:
            return r
        if _s["units"]["llama"][0] != "active":
            return {"ok": False, "error": "llama_not_running"}
        if model_id not in _s["models"]:
            return {"ok": False, "error": "unknown_model"}
        if _s["models"][model_id][0] in ("loaded", "loading", "sleeping"):
            return {"ok": False, "error": "already_running"}
        for m in _s["models"].values():
            m[0], m[1] = "unloaded", None
        _s["models"][model_id] = ["loading", time.monotonic() + LOAD_SECONDS]
        return {"ok": True}


def unload(model_id):
    with _lock:
        r = _gate()
        if r:
            return r
        if _s["units"]["llama"][0] != "active":
            return {"ok": False, "error": "llama_not_running"}
        if model_id not in _s["models"]:
            return {"ok": False, "error": "unknown_model"}
        _s["models"][model_id] = ["unloaded", None]
        return {"ok": True}


reset(os.environ.get("LAB_MOCK_SCENARIO", "default"))
