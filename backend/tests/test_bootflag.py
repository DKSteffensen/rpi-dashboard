"""Tests for backend/bootflag.py (v0.3 design Artifact 3 A)."""
import unittest

import bootflag


class BootFlagTest(unittest.TestCase):
    def setUp(self):
        bootflag._flags.clear()

    def test_claim_without_flag_is_desktop(self):  # design 1
        self.assertEqual(bootflag.claim("bs", 1000.0), "desktop")

    def test_headless_within_ttl_then_consumed(self):  # design 2
        bootflag.set_mode("bs", "headless", 1000.0)
        self.assertEqual(bootflag.claim("bs", 1060.0), "headless")
        self.assertEqual(bootflag.claim("bs", 1061.0), "desktop")

    def test_headless_expired(self):  # design 3
        bootflag.set_mode("bs", "headless", 1000.0)
        self.assertEqual(bootflag.claim("bs", 1121.0), "desktop")

    def test_desktop_clears_headless(self):  # design 4
        bootflag.set_mode("bs", "headless", 1000.0)
        bootflag.set_mode("bs", "desktop", 1001.0)
        self.assertEqual(bootflag.claim("bs", 1002.0), "desktop")

    def test_claim_at_exactly_ttl_is_headless(self):
        self.assertEqual(bootflag.BOOT_FLAG_TTL, 120)
        bootflag.set_mode("bs", "headless", 1000.0)
        self.assertEqual(bootflag.claim("bs", 1120.0), "headless")

    def test_keys_are_independent(self):
        bootflag.set_mode("bs", "headless", 1000.0)
        bootflag.set_mode("p53", "headless", 1000.0)
        self.assertEqual(bootflag.claim("p53", 1001.0), "headless")
        self.assertEqual(bootflag.claim("bs", 1001.0), "headless")
        bootflag.set_mode("bs", "headless", 1000.0)
        bootflag.set_mode("p53", "desktop", 1000.0)
        self.assertEqual(bootflag.claim("bs", 1001.0), "headless")


if __name__ == "__main__":
    unittest.main()
