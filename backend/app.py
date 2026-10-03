import os

from bottle import Bottle, HTTPError, response, static_file

import commands
import db

app = Bottle()
DIST = os.path.join(os.path.dirname(__file__), "..", "frontend", "dist")

db.init()


# ---- API ----------------------------------------------------------------

@app.route("/api/health")
def health():
    return {"ok": True, "env": commands.ENV}


@app.route("/api/status")
def status():
    """{ "p53": {"online": bool, "name": ...}, "bs": {...} }"""
    result = {}
    for key, m in commands.MACHINES.items():
        online = commands.ping(m["ip"])
        db.log_status(key, online)
        result[key] = {"online": online, "name": m["name"]}
    return result


@app.post("/api/wake/<key>")
def wake(key):
    if key not in commands.MACHINES:
        raise HTTPError(404, "ukendt maskine")
    try:
        commands.wake(key)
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
    app.run(host="0.0.0.0", port=5000, debug=False)
