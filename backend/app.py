import logging
import os

from bottle import Bottle, HTTPError, response, static_file

import commands
import db
from poller import Poller

logging.basicConfig(
    level=logging.DEBUG if commands.ENV == "dev" else logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

app = Bottle()
DIST = os.path.join(os.path.dirname(__file__), "..", "frontend", "dist")
poller = Poller(commands.probe, commands.MACHINES)

db.init()


# ---- API ----------------------------------------------------------------

@app.route("/api/health")
def health():
    return {"ok": True, "env": commands.ENV}


@app.route("/api/status")
def status():
    """{ "p53": {"online": bool, "name": ..., "checked_at": unix}, "bs": {...} }

    Reads the poller's cache only; never probes.
    """
    snap = poller.snapshot()
    return {
        key: {"online": snap[key]["online"], "name": m["name"], "checked_at": snap[key]["checked_at"]}
        for key, m in commands.MACHINES.items()
    }


@app.post("/api/wake/<key>")
def wake(key):
    if key not in commands.MACHINES:
        raise HTTPError(404, "ukendt maskine")
    try:
        commands.wake(key)
        poller.burst(key)
        return {"ok": True}
    except Exception as e:
        response.status = 500
        return {"ok": False, "error": str(e)}


@app.post("/api/shutdown/<key>")
def shutdown(key):
    if key not in commands.MACHINES:
        raise HTTPError(404, "ukendt maskine")
    try:
        commands.shutdown(key)
        poller.burst(key)
        return {"ok": True}
    except Exception as e:
        response.status = 500
        return {"ok": False, "error": str(e)}


# ---- Statiske filer (frontend build) ------------------------------------

@app.route("/")
def index():
    return static_file("index.html", root=DIST)


@app.route("/assets/<filepath:path>")
def assets(filepath):
    """Vite lægger sine bundles her efter React-konvertering."""
    return static_file(filepath, root=os.path.join(DIST, "assets"))


@app.route("/<filename>")
def root_files(filename):
    """Top-niveau filer som favicon.ico / vite.svg. Matcher ikke /api/* (flere segmenter)."""
    return static_file(filename, root=DIST)


if __name__ == "__main__":
    reloader = commands.ENV == "dev"
    # With the reloader, Bottle re-runs this script in a child (BOTTLE_CHILD=true)
    # that serves; the parent only watches files. Start the poller in the server only.
    if not reloader or os.environ.get("BOTTLE_CHILD"):
        poller.start()
    app.run(host="0.0.0.0", port=5000, debug=False, reloader=reloader)
