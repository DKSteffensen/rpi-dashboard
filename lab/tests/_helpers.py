"""Shared helpers for the lab tests. Pre-written with the task contracts: workers must not edit."""
import io
import json
import types


def call(app, method, path, body=None, content_type="application/json"):
    """Call a Bottle (WSGI) app in-process. Returns (status_code, parsed_json_or_text)."""
    raw = b"" if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode())
    path_only, _, query = path.partition("?")
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path_only,
        "QUERY_STRING": query,
        "SERVER_NAME": "test",
        "SERVER_PORT": "80",
        "SERVER_PROTOCOL": "HTTP/1.1",
        "wsgi.version": (1, 0),
        "wsgi.url_scheme": "http",
        "wsgi.input": io.BytesIO(raw),
        "wsgi.errors": io.StringIO(),
        "wsgi.multithread": True,
        "wsgi.multiprocess": False,
        "wsgi.run_once": False,
        "CONTENT_LENGTH": str(len(raw)),
    }
    if content_type is not None:
        environ["CONTENT_TYPE"] = content_type
    captured = {}

    def start_response(status, headers, exc_info=None):
        captured["status"] = int(status.split()[0])
        captured["headers"] = dict(headers)

    out = b"".join(app(environ, start_response))
    text = out.decode("utf-8", "replace")
    try:
        return captured["status"], json.loads(text)
    except ValueError:
        return captured["status"], text


TEST_CONFIG = types.SimpleNamespace(
    GPUS=[
        {"key": "5070", "name": "RTX 5070", "uuid": "GPU-aaaa", "cuda": 0},
        {"key": "2070", "name": "RTX 2070", "uuid": "GPU-bbbb", "cuda": 1},
    ],
    UNITS=[
        {"id": "llama", "label": "llama router", "gpu": None},
        {"id": "comfyui@5070", "label": "ComfyUI 5070", "gpu": "5070"},
        {"id": "comfyui@2070", "label": "ComfyUI 2070", "gpu": "2070"},
        {"id": "chatterbox", "label": "Chatterbox", "gpu": "2070"},
    ],
)


def wrapper_raw(units=None, gpus=None):
    """A wrapper `status` payload in the shape the wrapper prints."""
    if units is None:
        units = {"llama": "active", "comfyui@5070": "inactive", "comfyui@2070": "inactive", "chatterbox": "inactive"}
    if gpus is None:
        gpus = [
            {"uuid": "GPU-aaaa", "name": "NVIDIA GeForce RTX 5070", "memory_used_mib": 9000,
             "memory_total_mib": 12227, "processes": [{"pid": 100, "used_mib": 8500, "unit": "llama"}]},
            {"uuid": "GPU-bbbb", "name": "NVIDIA GeForce RTX 2070", "memory_used_mib": 300,
             "memory_total_mib": 8192, "processes": []},
        ]
    return {"gpus": gpus, "units": units}
