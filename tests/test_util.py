"""Tests for the Home Assistant independent helpers."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "custom_components" / "deye_ble"))
import const  # noqa: E402
from util import backoff_delay, is_logger_name, normalize_address  # noqa: E402
from models import DEFAULT_MODEL_PROFILE, detect_model  # noqa: E402


class DetectModelTests(unittest.TestCase):
    def test_confirmed_single_phase_models(self):
        self.assertEqual(detect_model(DEFAULT_MODEL_PROFILE, 5000.0, 1), "SUN-5K-G05P1-EU-CM2")
        self.assertEqual(detect_model(DEFAULT_MODEL_PROFILE, 6000.0, 1), "SUN-6K-G05P1-EU-CM2")

    def test_falls_back_to_profile_label(self):
        shared = DEFAULT_MODEL_PROFILE.model
        for rated, phase in ((5000.0, 3), (3600.0, 1), (None, 1), (6000.0, None)):
            self.assertEqual(detect_model(DEFAULT_MODEL_PROFILE, rated, phase), shared)


class LoggerNameTests(unittest.TestCase):
    def test_logger_names(self):
        for name in ("AP_1555192191", "D264239B87"):
            self.assertTrue(is_logger_name(name), name)

    def test_other_names(self):
        for name in ("", "DESKTOP-PC", "D12", "Pixel 8", "AP-1234"):
            self.assertFalse(is_logger_name(name), name)


class NormalizeAddressTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(normalize_address("aa:bb:cc:dd:ee:ff"), "AA:BB:CC:DD:EE:FF")
        self.assertEqual(normalize_address(" AA-BB-CC-DD-EE-FF "), "AA:BB:CC:DD:EE:FF")

    def test_invalid(self):
        for value in ("", "AA:BB:CC:DD:EE", "AA:BB:CC:DD:EE:GG", "AABBCCDDEEFF",
                      "AA:BB:CC:DD:EE:FF:00"):
            self.assertIsNone(normalize_address(value), value)


class BackoffTests(unittest.TestCase):
    def test_no_delay_before_threshold(self):
        for failures in range(const.BLOCK_BACKOFF_AFTER):
            self.assertEqual(
                backoff_delay(failures, const.BLOCK_BACKOFF_AFTER, 60, 1800), 0
            )

    def test_doubles_then_caps(self):
        after = const.BLOCK_BACKOFF_AFTER
        self.assertEqual(backoff_delay(after, after, 60, 1800), 60)
        self.assertEqual(backoff_delay(after + 1, after, 60, 1800), 120)
        self.assertEqual(backoff_delay(after + 2, after, 60, 1800), 240)
        self.assertEqual(backoff_delay(after + 20, after, 60, 1800), 1800)


class ConstantTests(unittest.TestCase):
    def test_poll_interval_limits(self):
        self.assertEqual(const.MIN_POLL_INTERVAL, 30)
        self.assertLessEqual(const.MIN_POLL_INTERVAL, const.DEFAULT_POLL_INTERVAL)
        self.assertLessEqual(const.DEFAULT_POLL_INTERVAL, const.MAX_POLL_INTERVAL)

    def test_backoff_is_slower_than_polling(self):
        self.assertGreater(const.BLOCK_BACKOFF_BASE, const.MIN_POLL_INTERVAL)


if __name__ == "__main__":
    unittest.main()
