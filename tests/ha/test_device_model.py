"""The device's Model field follows the detected 5K/6K rating."""

from homeassistant.const import CONF_ADDRESS
from homeassistant.helpers import device_registry as dr

from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.deye_ble.const import DOMAIN
from custom_components.deye_ble.coordinator import DeyeBleCoordinator
from custom_components.deye_ble.models import DEFAULT_MODEL_PROFILE

ADDRESS = "AA:BB:CC:DD:EE:FF"


def _setup(hass):
    entry = MockConfigEntry(domain=DOMAIN, unique_id=ADDRESS, data={CONF_ADDRESS: ADDRESS})
    entry.add_to_hass(hass)
    registry = dr.async_get(hass)
    device = registry.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, ADDRESS)},
        model=DEFAULT_MODEL_PROFILE.model,
    )
    return DeyeBleCoordinator(hass, entry), registry, device.id


async def test_model_set_from_rated_power(hass):
    coordinator, registry, device_id = _setup(hass)
    coordinator.data = {"rated_power": 5000.0, "phase_code": 1}
    coordinator.async_sync_device_info()
    assert registry.async_get(device_id).model == "SUN-5K-G05P1-EU-CM2"


async def test_shared_label_kept_when_not_confirmed(hass):
    coordinator, registry, device_id = _setup(hass)
    coordinator.data = {"rated_power": 5000.0, "phase_code": 3}  # three phase
    coordinator.async_sync_device_info()
    assert registry.async_get(device_id).model == DEFAULT_MODEL_PROFILE.model


async def test_nothing_changes_before_rated_power_is_read(hass):
    coordinator, registry, device_id = _setup(hass)
    coordinator.data = {}
    coordinator.async_sync_device_info()
    assert registry.async_get(device_id).model == DEFAULT_MODEL_PROFILE.model
