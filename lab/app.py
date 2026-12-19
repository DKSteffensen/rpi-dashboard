"""Lab app on CT 194: AI panel API under /api/lab (design docs/v0.2-design.md, Artifacts 2-4)."""
import json
import logging
import os
import socketserver
import subprocess
import threading
import time
import wsgiref.simple_server
from datetime import datetime, timezone

from bottle import Bottle, HTTPResponse, request, response

from ai import config, status

ENV = "prod" if os.environ.get("DASHBOARD_ENV") == "prod" else "dev"

if ENV == "prod":
    from ai import router_client as router
    from ai import wrapper_client as wrapper
else:
    from ai import mock as router
    from ai import mock as wrapper

logging.basicConfig(
    level=logging.DEBUG if ENV == "dev" else logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger("lab")

app = Bottle()

CACHE_SECONDS = 2.0
HTTP_BY_ERROR = {
    "unknown_unit": 400, "unknown_model": 400,
    "llama_not_running": 409, "already_running": 409, "busy": 409,
    "not_ready": 503, "failed": 502,
}


def read_commit() -> str:
    """Full hash of the checked-out commit, read once at startup ("unknown" on any failure)."""
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=os.path.dirname(os.path.abspath(__file__)),
            capture_output=True, text=True, timeout=5, check=True,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    return out if len(out) == 40 else "unknown"


COMMIT = read_commit()


# ---- Status cache (Artifact 3 B) -----------------------------------------

_lock = threading.Lock()  # one fetch at a time (held during SSH)
_store_lock = threading.Lock()  # guards _cache/_generation for compare-and-store vs clear_cache()
_cache = None  # (monotonic time of the fetch, status dict)
_generation = 0  # bumped by clear_cache(); a fetch only caches if it hasn't changed


def _fresh():
    c = _cache
    if c is not None and time.monotonic() - c[0] < CACHE_SECONDS:
        return c[1]
    return None


def get_status():
    global _cache
    cached = _fresh()
    if cached is not None:
        return cached
    with _lock:
        cached = _fresh()  # a waiter gets the result of the fetch it waited for
        if cached is not None:
            return cached
        gen = _generation
        checked_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        raw = _safe(wrapper.status)
        models = None
        if raw is not None and (raw.get("units") or {}).get("llama") == "active":
            models = _safe(router.list_models)
        s = status.build_status(raw, models, config, checked_at)
        # Age counts from the end of the fetch, so a slow SSH call doesn't leave
        # waiters on the lock with an already-stale cache (one more SSH call each).
        with _store_lock:
            if gen == _generation:
                _cache = (time.monotonic(), s)
        return s


def clear_cache():
    global _cache, _generation
    with _store_lock:
        _cache = None
        _generation += 1


def _safe(fn):
    try:
        return fn()
    except Exception as e:  # clients shouldn't raise; a bug in one must not break /status
        log.warning("%s raised: %s", getattr(fn, "__name__", fn), e)
        return None


# ---- JSON everywhere ------------------------------------------------------

def _json(status_code, body):
    return HTTPResponse(body=json.dumps(body), status=status_code, headers={"Content-Type": "application/json"})


@app.hook("before_request")
def require_json_content_type():
    """CSRF guard: POSTs must be application/json (a charset suffix is fine)."""
    if request.method != "POST":
        return
    mime = (request.content_type or "").split(";")[0].strip().lower()
    if mime != "application/json":
        raise _json(415, {"ok": False, "error": "failed", "detail": "content-type"})


def _error_page(err):
    response.content_type = "application/json"
    return json.dumps({"ok": False, "error": "failed", "detail": f"HTTP {err.status_code}"})


for _code in (404, 405, 500):
    app.error(_code)(_error_page)


def _result(r):
    if r.get("ok") is True:
        return {"ok": True}
    return _json(HTTP_BY_ERROR.get(r.get("error"), 502), r)


def _run(what, fn, arg):
    try:
        r = fn(arg)
        if not isinstance(r, dict):
            raise TypeError(f"bad result {r!r}")
    except Exception as e:
        r = {"ok": False, "error": "failed", "detail": str(e)[:200] or type(e).__name__}
    clear_cache()
    if r.get("ok") is True:
        log.info("%s %s: ok", what, arg)
    else:
        log.warning("%s %s: %s %s", what, arg, r.get("error"), r.get("detail", ""))
    return _result(r)


# ---- Routes --------------------------------------------------------------

@app.get("/api/lab/health")
def health():
    return {"ok": True, "env": ENV, "commit": COMMIT}


@app.get("/api/lab/ai/status")
def ai_status():
    return get_status()


@app.post("/api/lab/ai/services/<unit>/<verb:re:start|stop>")
def service_action(unit, verb):
    if unit not in [u["id"] for u in config.UNITS]:
        return _json(400, {"ok": False, "error": "unknown_unit"})
    if not get_status()["reachable"]:
        return _json(503, {"ok": False, "error": "not_ready"})
    return _run(verb, getattr(wrapper, verb), unit)


@app.post("/api/lab/ai/models/<verb:re:load|unload>")
def model_action(verb):
    model = _body().get("model")
    if not isinstance(model, str) or not model:
        return _json(400, {"ok": False, "error": "unknown_model"})
    s = get_status()
    if not s["reachable"]:
        return _json(503, {"ok": False, "error": "not_ready"})
    llama = next((x["state"] for x in s["services"] if x["id"] == "llama"), "unknown")
    if llama != "active":
        return _json(409, {"ok": False, "error": "llama_not_running"})
    return _run(verb, getattr(router, verb), model)


@app.post("/api/lab/gui/<verb:re:start|stop>")
def gui_action(verb):
    """Start or stop battlestation's desktop (v0.3)."""
    if not get_status()["reachable"]:
        return _json(503, {"ok": False, "error": "not_ready"})
    return _run("gui", wrapper.gui, verb)


@app.post("/api/lab/dev/mock")
def dev_mock():
    if ENV == "prod":
        return _json(404, {"ok": False, "error": "failed", "detail": "HTTP 404"})
    from ai import mock as ai_mock
    body = _body()
    try:
        if isinstance(body.get("scenario"), str):
            ai_mock.reset(body["scenario"])
        elif isinstance(body.get("force_error"), str):
            ai_mock.force_error(body["force_error"])
        else:
            raise ValueError("need scenario or force_error")
    except ValueError as e:
        return _json(400, {"ok": False, "error": "failed", "detail": str(e)})
    clear_cache()
    log.info("dev mock: %s", body)
    return {"ok": True}


def _body():
    """The request body as a dict ({} if it isn't a JSON object)."""
    try:
        data = json.loads(request.body.read() or b"null")
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


class ThreadingWSGIServer(socketserver.ThreadingMixIn, wsgiref.simple_server.WSGIServer):
    daemon_threads = True


if __name__ == "__main__":
    # One process with threads: a slow SSH call doesn't block other requests.
    # quiet silences the per-request access log outside dev; our log lines still reach journald.
    app.run(
        server="wsgiref",
        server_class=ThreadingWSGIServer,
        host=os.environ.get("LAB_HOST", "127.0.0.1"),
        port=int(os.environ.get("LAB_PORT", "5100")),
        quiet=ENV != "dev",
        debug=False,
    )
