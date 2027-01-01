"""The page itself must be revalidated, or a phone keeps the previous version after a deploy."""
import unittest
from email.utils import formatdate

from tests.test_boot_api import call  # noqa: F401  sets DASHBOARD_ENV=dev before importing app

import app


def get(path, **environ):
    got = {}

    def start_response(status, headers, exc_info=None):
        got["status"], got["headers"] = int(status.split()[0]), {k.lower(): v for k, v in headers}

    out = app.app({"REQUEST_METHOD": "GET", "PATH_INFO": path, "SERVER_NAME": "t", "SERVER_PORT": "80",
                   "SERVER_PROTOCOL": "HTTP/1.1", "wsgi.url_scheme": "http", **environ}, start_response)
    if hasattr(out, "close"):
        out.close()
    return got["status"], got["headers"]


class Caching(unittest.TestCase):
    def test_page_is_revalidated(self):
        for path in ("/", "/index.html"):
            status, headers = get(path)
            self.assertEqual((status, headers["cache-control"]), (200, "no-cache"), path)

    def test_unchanged_page_is_a_304_that_still_says_so(self):
        status, headers = get("/", HTTP_IF_MODIFIED_SINCE=formatdate(4102444800, usegmt=True))
        self.assertEqual((status, headers["cache-control"]), (304, "no-cache"))


if __name__ == "__main__":
    unittest.main()
