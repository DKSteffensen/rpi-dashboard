"""Web apps (Chatterbox, ACE Music, YuE2): readiness, Open link, conflicts, and the mock's version of them."""
import time
import unittest
from unittest import mock

from ai import config
from ai import mock as m
from ai import status as st

T = "2027-01-01T00:00:00Z"
FAST = 0.5


def service(raw, unit):
    return next(s for s in st.build_status(raw, None, config, T)["services"] if s["id"] == unit)


def raw(state="active", readiness="ready", host="bs.example.ts.net"):
    return {"gpus": [], "units": {"ace-music": state}, "readiness": {"ace-music": readiness}, "host": host}


class Status(unittest.TestCase):
    def test_ready_has_url(self):
        self.assertEqual(service(raw(), "ace-music"), {
            "id": "ace-music", "label": "ACE Music", "gpu": "5070", "state": "active", "readiness": "ready",
            "url": "https://bs.example.ts.net:23765/", "conflicts": ["yue2-groove"]})

    def test_chatterbox_is_plain_http_and_stops_nothing(self):
        r = {"gpus": [], "units": {"chatterbox": "active"}, "readiness": {"chatterbox": "ready"}, "host": "bs.example.ts.net"}
        s = service(r, "chatterbox")
        self.assertEqual((s["url"], s["conflicts"]), ("http://bs.example.ts.net:8004/", []))
        s = service({**r, "readiness": {"chatterbox": "warming"}}, "chatterbox")
        self.assertEqual((s["readiness"], s["url"]), ("warming", None))

    def test_no_url_until_ready(self):
        for r in ("warming", "failed"):
            s = service(raw(readiness=r), "ace-music")
            self.assertEqual((s["readiness"], s["url"]), (r, None))

    def test_readiness_only_counts_while_active(self):
        for state in ("inactive", "activating", "deactivating", "failed"):
            s = service(raw(state=state), "ace-music")
            self.assertEqual((s["readiness"], s["url"]), (None, None), state)

    def test_bad_host_gives_no_url(self):
        for host in (None, "", 5, "evil.example/x", "a b.net", "x.net:1", "x.net\n", "localhost"):
            s = service(raw(host=host), "ace-music")
            self.assertEqual((s["readiness"], s["url"]), ("ready", None), host)

    def test_older_wrapper_and_unreachable(self):
        for r in ({"gpus": [], "units": {"ace-music": "active"}}, None):
            s = service(r, "ace-music")
            self.assertEqual((s["readiness"], s["url"]), (None, None))

    def test_malformed_readiness_does_not_break_the_status(self):
        for bad in (["x"], "ready", 5, {"ace-music": ["ready"]}):
            s = service({**raw(), "readiness": bad}, "ace-music")
            self.assertEqual((s["state"], s["readiness"], s["url"]), ("active", None, None), bad)

    def test_other_services_keep_their_shape(self):
        self.assertEqual(set(service(raw(), "comfyui@2070")), {"id", "label", "gpu", "state"})

    def test_conflicts_are_mutual_and_known(self):
        by_id = {u["id"]: u for u in config.UNITS}
        for u in config.UNITS:
            for other in u.get("conflicts", ()):
                self.assertIn(u["id"], by_id[other]["conflicts"])


class Mock(unittest.TestCase):
    def setUp(self):
        for name in ("START_SECONDS", "WARM_SECONDS"):
            p = mock.patch.object(m, name, FAST)
            p.start()
            self.addCleanup(p.stop)
        m.reset("default")
        self.addCleanup(m.reset, "default")

    def test_ace_warms_up_then_ready(self):
        m.start("ace-music")
        self.assertEqual(service(m.status(), "ace-music")["state"], "activating")
        time.sleep(FAST * 1.4)
        s = service(m.status(), "ace-music")
        self.assertEqual((s["state"], s["readiness"], s["url"]), ("active", "warming", None))
        time.sleep(FAST * 1.4)
        s = service(m.status(), "ace-music")
        self.assertEqual(s["readiness"], "ready")
        self.assertTrue(s["url"])

    def test_starting_one_stops_the_other(self):
        m.start("yue2-groove")
        time.sleep(FAST * 1.5)
        m.start("ace-music")
        self.assertEqual(m.status()["units"]["yue2-groove"], "deactivating")
        time.sleep(FAST * 1.5)
        u = m.status()["units"]
        self.assertEqual((u["ace-music"], u["yue2-groove"]), ("active", "inactive"))


if __name__ == "__main__":
    unittest.main()
