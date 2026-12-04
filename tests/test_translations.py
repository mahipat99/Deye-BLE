"""Check translations/en.json against the code (no Home Assistant needed)."""

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).parents[1] / "custom_components" / "deye_ble"
sys.path.insert(0, str(ROOT))
import const  # noqa: E402
from protocol import INVERTER_STATE_OPTIONS  # noqa: E402

EN = json.loads((ROOT / "translations" / "en.json").read_text(encoding="utf-8"))


class TranslationTests(unittest.TestCase):
    def test_every_inverter_state_has_text(self):
        states = EN["entity"]["sensor"]["inverter_state"]["state"]
        self.assertEqual(set(states), set(INVERTER_STATE_OPTIONS))

    def test_connection_mode_selector_options(self):
        options = EN["selector"][const.CONF_CONNECTION_MODE]["options"]
        self.assertEqual(set(options), {const.MODE_ON_DEMAND, const.MODE_ALWAYS_CONNECTED})

    def test_options_flow_fields_are_labelled(self):
        data = EN["options"]["step"]["init"]["data"]
        for key in (const.CONF_CONNECTION_MODE, const.CONF_POLL_INTERVAL, const.CONF_CLOUD_BREAK):
            self.assertIn(key, data)

    def test_config_flow_errors_exist(self):
        for key in ("cannot_connect", "invalid_address"):
            self.assertIn(key, EN["config"]["error"])

    def test_poll_interval_text_matches_limits(self):
        text = EN["options"]["step"]["init"]["data_description"]["poll_interval"]
        self.assertIn(f"{const.MIN_POLL_INTERVAL} to {const.MAX_POLL_INTERVAL}", text)


if __name__ == "__main__":
    unittest.main()
