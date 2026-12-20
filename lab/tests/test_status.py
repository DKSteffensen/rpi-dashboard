"""Tests for ai.status.build_status (pure). Pre-written with task T1: workers must not edit."""
import unittest

from ai import status
from tests._helpers import TEST_CONFIG, wrapper_raw

T = "2026-12-17T00:00:00Z"
MODELS = [{"id": "m1", "gpus": ["5070"], "state": "loaded"}]


class BuildStatus(unittest.TestCase):
    def test_unreachable_shape(self):
        # design test 1 (the shape part): wrapper failed -> None
        s = status.build_status(None, None, TEST_CONFIG, T)
        self.assertEqual(s["reachable"], False)
        self.assertEqual(s["checked_at"], T)
        self.assertEqual(s["gpus"], [])
        self.assertIsNone(s["models"])
        self.assertEqual([x["id"] for x in s["services"]],
                         ["llama", "comfyui@5070", "comfyui@2070", "chatterbox"])
        self.assertTrue(all(x["state"] == "unknown" for x in s["services"]))

    def test_unreachable_ignores_models(self):
        s = status.build_status(None, MODELS, TEST_CONFIG, T)
        self.assertIsNone(s["models"])

    def test_reachable_full(self):
        s = status.build_status(wrapper_raw(), MODELS, TEST_CONFIG, T)
        self.assertEqual(s["reachable"], True)
        self.assertEqual(s["models"], MODELS)
        self.assertEqual(set(s), {"reachable", "checked_at", "gpus", "services", "models", "gui"})
        self.assertEqual(s["services"][0], {"id": "llama", "label": "llama router", "gpu": None, "state": "active"})
        self.assertEqual(s["services"][1], {"id": "comfyui@5070", "label": "ComfyUI 5070", "gpu": "5070", "state": "inactive"})
        g = s["gpus"][0]
        self.assertEqual(g, {"key": "5070", "name": "RTX 5070", "vram_used_mib": 9000,
                             "vram_total_mib": 12227, "units": ["llama"], "other_mib": 0})
        self.assertEqual(s["gpus"][1]["key"], "2070")
        self.assertEqual(s["gpus"][1]["units"], [])

    def test_gpus_follow_config_order_and_uuid(self):
        raw = wrapper_raw()
        raw["gpus"].reverse()
        s = status.build_status(raw, None, TEST_CONFIG, T)
        self.assertEqual([g["key"] for g in s["gpus"]], ["5070", "2070"])

    def test_unknown_uuid_dropped_and_missing_gpu_left_out(self):
        raw = wrapper_raw()
        raw["gpus"][1]["uuid"] = "GPU-zzzz"
        s = status.build_status(raw, None, TEST_CONFIG, T)
        self.assertEqual([g["key"] for g in s["gpus"]], ["5070"])

    def test_nvidia_failed_gives_empty_gpus_but_services(self):
        s = status.build_status(wrapper_raw(gpus=[]), None, TEST_CONFIG, T)
        self.assertEqual(s["reachable"], True)
        self.assertEqual(s["gpus"], [])
        self.assertEqual(s["services"][0]["state"], "active")

    def test_other_mib_for_non_whitelisted(self):
        # design test 8
        raw = wrapper_raw()
        raw["gpus"][0]["processes"] = [
            {"pid": 1, "used_mib": 3555, "unit": None},
            {"pid": 2, "used_mib": 100, "unit": None},
            {"pid": 3, "used_mib": 6000, "unit": "comfyui@5070"},
        ]
        s = status.build_status(raw, None, TEST_CONFIG, T)
        self.assertEqual(s["gpus"][0]["other_mib"], 3655)
        self.assertEqual(s["gpus"][0]["units"], ["comfyui@5070"])

    def test_unit_not_in_whitelist_counts_as_other(self):
        raw = wrapper_raw()
        raw["gpus"][0]["processes"] = [{"pid": 1, "used_mib": 50, "unit": "nginx"}]
        s = status.build_status(raw, None, TEST_CONFIG, T)
        self.assertEqual(s["gpus"][0]["units"], [])
        self.assertEqual(s["gpus"][0]["other_mib"], 50)

    def test_units_deduplicated_in_whitelist_order(self):
        raw = wrapper_raw()
        raw["gpus"][0]["processes"] = [
            {"pid": 1, "used_mib": 10, "unit": "comfyui@5070"},
            {"pid": 2, "used_mib": 10, "unit": "llama"},
            {"pid": 3, "used_mib": 10, "unit": "llama"},
        ]
        s = status.build_status(raw, None, TEST_CONFIG, T)
        self.assertEqual(s["gpus"][0]["units"], ["llama", "comfyui@5070"])

    def test_unit_states_mapped(self):
        raw = wrapper_raw(units={"llama": "activating", "comfyui@5070": "failed",
                                 "comfyui@2070": "reloading"})  # chatterbox missing
        s = status.build_status(raw, None, TEST_CONFIG, T)
        self.assertEqual([x["state"] for x in s["services"]],
                         ["activating", "failed", "unknown", "unknown"])

    def test_models_none_passes_through(self):
        s = status.build_status(wrapper_raw(), None, TEST_CONFIG, T)
        self.assertIsNone(s["models"])


if __name__ == "__main__":
    unittest.main()
