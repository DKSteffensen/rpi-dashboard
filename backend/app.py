import json
import logging
import os
import socketserver
import subprocess
import threading
import time
import wsgiref.simple_server

from bottle import Bottle, HTTPError, HTTPResponse, request, response, static_file

import bootflag
import commands
from poller import Poller

logging.basicConfig(
    level=logging.DEBUG if commands.ENV == "dev" else logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

log = logging.getLogger("app")
app = Bottle()
DIST = os.path.join(os.path.dirname(__file__), "..", "frontend", "dist")
# Ask the server every time (a 304 when unchanged). Without it a phone may keep showing the old
# index.html, and with it the old bundle, after a deploy. Files in assets/ have hashed names.
REVALIDATE = {"Cache-Control": "no-cache"}
poller = Poller(commands.probe, commands.MACHINES)
# Requests run in threads. Wake and shutdown of the same machine still run one at a
# time, so a failing wake can't clear the boot flag of a later one. Status and the
# boot claim never take these locks: they must answer while a shutdown is slow.
_action_locks = {key: threading.Lock() for key in commands.MACHINES}


def read_commit() -> str:
    """Full hash of the checked-out commit, read once at startup ("unknown" on any failure)."""
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=os.path.dirname(os.path.abspath(__file__)),
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    return out if len(out) == 40 else "unknown"


COMMIT = read_commit()


# ---- CSRF guard ---------------------------------------------------------

@app.hook("before_request")
def require_json_content_type():
    """Reject POSTs that aren't application/json (a charset suffix is fine).

    A cross-site HTML form can't send that content type without a CORS
    preflight, so this blocks simple cross-site POSTs for every endpoint.
    """
    if request.method != "POST":
        return
    mime = request.content_type.split(";")[0].strip().lower()
    if mime != "application/json":
        raise HTTPResponse(
            body=json.dumps({"ok": False, "error": "Content-Type must be application/json"}),
            status=415,
            headers={"Content-Type": "application/json"},
        )


# ---- API ----------------------------------------------------------------

@app.route("/api/health")
def health():
    return {"ok": True, "env": commands.ENV, "commit": COMMIT}


@app.route("/api/status")
def status():
    """{ "p53": {"online": bool, "name": ..., "ip": ..., "checked_at": unix}, "bs": {...} }

    Reads the poller's cache only; never probes. The machines (and their order)
    come from commands.MACHINES, which is the only place they are defined.
    """
    snap = poller.snapshot()
    return {
        key: {
            "online": snap[key]["online"],
            "name": m["name"],
            "ip": m["ip"],
            "checked_at": snap[key]["checked_at"],
            "headless": m["headless"],
        }
        for key, m in commands.MACHINES.items()
    }


def _read_body():
    """(ok, value): the request body as JSON. Empty counts as {}.

    Never uses request.json (Bottle answers bad JSON with an HTML 400).
    """
    raw = request.body.read().strip()
    if not raw:
        return True, {}
    try:
        return True, json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        return False, None


def _json_error(status, error):
    return HTTPResponse(
        body=json.dumps({"ok": False, "error": error}),
        status=status,
        headers={"Content-Type": "application/json"},
    )


@app.post("/api/wake/<key>")
def wake(key):
    """Body: empty | {} | {"mode": "desktop"|"headless"}. No mode = desktop."""
    if key not in commands.MACHINES:
        raise HTTPError(404, "unknown machine")
    ok, body = _read_body()
    if not ok or not isinstance(body, dict):
        return _json_error(400, "bad mode")
    mode = body.get("mode", "desktop")
    if mode not in ("desktop", "headless"):
        return _json_error(400, "bad mode")
    if mode == "headless" and not commands.MACHINES[key]["headless"]:
        return _json_error(400, "headless not supported")
    with _action_locks[key]:
        now = time.monotonic()
        # The flag is set before the WoL packet, so a fast boot can't miss it.
        bootflag.set_mode(key, mode, now)
        try:
            commands.wake(key)
        except Exception as e:
            bootflag.set_mode(key, "desktop", now)
            response.status = 500
            return {"ok": False, "error": str(e)}
        poller.burst(key)
        return {"ok": True}


@app.post("/api/boot/<key>")
def boot(key):
    """Battlestation's one boot-time question: desktop or headless? Body is ignored."""
    if key not in commands.MACHINES:
        raise HTTPError(404, "unknown machine")
    _read_body()  # invalid JSON is ignored
    mode = bootflag.claim(key, time.monotonic())
    log.info("boot claim %s: %s", key, mode)
    return {"ok": True, "mode": mode}


@app.post("/api/shutdown/<key>")
def shutdown(key):
    if key not in commands.MACHINES:
        raise HTTPError(404, "unknown machine")
    with _action_locks[key]:
        try:
            commands.shutdown(key)
            poller.burst(key)
            return {"ok": True}
        except Exception as e:
            response.status = 500
            return {"ok": False, "error": str(e)}


# ---- Static files (frontend build) -------------------------------------

@app.route("/")
def index():
    return static_file("index.html", root=DIST, headers=REVALIDATE)


@app.route("/assets/<filepath:path>")
def assets(filepath):
    """Vite puts its bundles (JS, CSS, fonts) here."""
    return static_file(filepath, root=os.path.join(DIST, "assets"))


@app.route("/<filename>")
def root_files(filename):
    """Top-level files such as favicon.ico / vite.svg. Doesn't match /api/* (more segments)."""
    return static_file(filename, root=DIST, headers=REVALIDATE)


class ThreadingWSGIServer(socketserver.ThreadingMixIn, wsgiref.simple_server.WSGIServer):
    daemon_threads = True


def main():
    reloader = commands.ENV == "dev"
    # With the reloader, Bottle re-runs this script in a child (BOTTLE_CHILD=true)
    # that serves; the parent only watches files. Start the poller in the server only.
    if not reloader or os.environ.get("BOTTLE_CHILD"):
        poller.start()
    # quiet only silences the per-request access log (about 12k journald lines a day);
    # tracebacks and our own logging lines are unaffected.
    # Default: loopback only, Caddy on the same machine is the entry point.
    # Staging on p53/dashboard sets DASHBOARD_HOST=0.0.0.0 so Caddy on the Pi
    # can reach it over the LAN.
    # One process with threads: a slow SSH shutdown doesn't block other requests.
    app.run(
        server="wsgiref",
        server_class=ThreadingWSGIServer,
        host=os.environ.get("DASHBOARD_HOST", "127.0.0.1"),
        port=int(os.environ.get("DASHBOARD_PORT", "5000")),
        debug=False,
        reloader=reloader,
        quiet=commands.ENV != "dev",
    )


if __name__ == "__main__":
    main()
