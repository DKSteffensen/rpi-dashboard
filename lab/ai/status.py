"""Assemble an AiStatus from the wrapper's raw status and the router's models. Pure: no I/O."""
import re

UNIT_STATES = ("active", "inactive", "activating", "deactivating", "failed")
# display-manager.service ActiveState -> GuiState (v0.3 design Artifact 1); anything else is "unknown".
GUI_STATES = {"active": "on", "reloading": "on", "inactive": "off", "activating": "starting",
              "deactivating": "stopping", "failed": "failed"}
READINESS = ("ready", "warming", "failed")
HOST = re.compile(r"[a-z0-9-]+(\.[a-z0-9-]+)+", re.IGNORECASE)


def build_status(wrapper_raw, models, config, checked_at):
    """wrapper_raw None means the wrapper didn't answer: reachable False, everything unknown."""
    if wrapper_raw is None:
        return {
            "reachable": False,
            "checked_at": checked_at,
            "gpus": [],
            "services": [_service(u, "unknown") for u in config.UNITS],
            "models": None,
            "gui": "unknown",
        }

    raw_units = wrapper_raw.get("units") or {}
    services = []
    for u in config.UNITS:
        state = raw_units.get(u["id"])
        services.append(_service(u, state if state in UNIT_STATES else "unknown", wrapper_raw))

    unit_ids = [u["id"] for u in config.UNITS]
    by_uuid = {g.get("uuid"): g for g in wrapper_raw.get("gpus") or []}
    gpus = []
    for cfg in config.GPUS:
        raw = by_uuid.get(cfg["uuid"])
        if raw is None:
            continue
        holders = set()
        other = 0
        for p in raw.get("processes") or []:
            unit = p.get("unit")
            if unit in unit_ids:
                holders.add(unit)
            else:
                other += p.get("used_mib") or 0
        gpus.append({
            "key": cfg["key"],
            "name": cfg["name"],
            "vram_used_mib": raw.get("memory_used_mib"),
            "vram_total_mib": raw.get("memory_total_mib"),
            "units": [u for u in unit_ids if u in holders],
            "other_mib": other,
        })

    gui = wrapper_raw.get("gui")
    gui = GUI_STATES.get(gui, "unknown") if isinstance(gui, str) else "unknown"
    return {"reachable": True, "checked_at": checked_at, "gpus": gpus, "services": services, "models": models,
            "gui": gui}


def _service(unit, state, raw=None):
    s = {"id": unit["id"], "label": unit["label"], "gpu": unit["gpu"], "state": state}
    if "port" not in unit:
        return s
    # Web apps only: is the app usable yet, where to open it, and what a start would stop.
    said = (raw or {}).get("readiness")
    readiness = said.get(unit["id"]) if state == "active" and isinstance(said, dict) else None
    s["readiness"] = readiness if readiness in READINESS else None
    host = (raw or {}).get("host")
    usable = s["readiness"] == "ready" and isinstance(host, str) and HOST.fullmatch(host)
    s["url"] = f"{unit.get('scheme', 'https')}://{host}:{unit['port']}/" if usable else None
    s["conflicts"] = list(unit.get("conflicts", ()))
    return s
