"""Fixtures for the Home Assistant tests."""

import sys
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).parents[2]))


@pytest.fixture(autouse=True)
def _enable(enable_custom_integrations):
    """Let Home Assistant load custom_components/deye_ble."""


@pytest.fixture(autouse=True)
def _no_setup():
    """Config flow tests must not set the integration up for real."""
    with patch("custom_components.deye_ble.async_setup_entry", return_value=True):
        yield


@pytest.fixture(autouse=True)
def _mock_bluetooth_setup():
    """Prevent real Bluetooth hardware initialization during tests."""
    with patch("homeassistant.components.bluetooth.async_setup", return_value=True):
        yield