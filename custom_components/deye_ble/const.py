"""Constants for the Deye BLE integration."""

DOMAIN = "deye_ble"

CONF_DEVICE_NAME = "device_name"
CONF_CONNECTION_MODE = "connection_mode"
CONF_POLL_INTERVAL = "poll_interval"
CONF_CLOUD_BREAK = "cloud_break"

MODE_ON_DEMAND = "on_demand"
MODE_ALWAYS_CONNECTED = "always_connected"

DEFAULT_POLL_INTERVAL = 60
MIN_POLL_INTERVAL = 30
MAX_POLL_INTERVAL = 300

# Always Connected mode: every CLOUD_BREAK minutes (0 = never) the Bluetooth
# link is released for CLOUD_BREAK_SECONDS so the stick can reach the cloud.
DEFAULT_CLOUD_BREAK = 0
MIN_CLOUD_BREAK = 0
MAX_CLOUD_BREAK = 1440
CLOUD_BREAK_SECONDS = 60

# Pause between requests and how long to wait for a reply.
REQUEST_GAP = 0.6
RESPONSE_TIMEOUT = 5.0

# Static or slow blocks (serial, firmware, rated power, clock, meter detection)
# are read on the first poll and then only this often (seconds).
SLOW_BLOCK_INTERVAL = 600

# A block that fails while other blocks of the same cycle succeed (for example a
# register the firmware does not support) is retried less and less often. Poll
# Now ignores the back-off.
BLOCK_BACKOFF_AFTER = 3  # consecutive failures before backing off
BLOCK_BACKOFF_BASE = 60  # seconds, doubling per further failure
BLOCK_BACKOFF_MAX = 1800  # seconds

# The inverter is treated as offline (asleep or out of range) after this many
# poll cycles in a row without a single valid reply. If nothing has answered
# since startup, the first failed cycle is enough.
OFFLINE_AFTER_FAILED_CYCLES = 3

# While offline, in Standby or turned off, poll no more often than this (seconds).
IDLE_POLL_INTERVAL = 300
IDLE_STATES = ("standby", "turn_off")

# Offline behaviour of the live values. Production values read as zero because
# nothing is being produced. Grid and temperature readings cannot be known and
# become unavailable. Everything else keeps its last known value.
ZERO_WHEN_OFFLINE = frozenset(
    {
        "pv1_voltage",
        "pv1_current",
        "pv1_power",
        "pv2_voltage",
        "pv2_current",
        "pv2_power",
        "pv_power",
        "grid_current_a",
        "grid_output_power",
    }
)
UNAVAILABLE_WHEN_OFFLINE = frozenset(
    {
        "grid_voltage_a",
        "grid_frequency",
        "power_factor",
        "dc_temperature",
        "load_power",
        "meter_power",
    }
)

# Values kept across Home Assistant restarts so they are still shown at night.
PERSISTED_KEYS = frozenset(
    {
        "daily_generation",
        "total_generation",
        "daily_load_energy",
        "total_load_energy",
        "daily_export_energy",
        "total_export_energy",
        "daily_import_energy",
        "total_import_energy",
        "rated_power",
        "serial_number",
        "protocol_version",
        "control_firmware",
        "communication_firmware",
        "safety_type",
        "model_profile",
        "phase_code",
        "meter_code",
        "meter_type",
    }
)

STORAGE_VERSION = 1

# Known GATT layouts. A logger exposes one of these services; its request/reply
# channels are tried in the order listed.
#   Service FEE7 (loggers named AP_<serial>):
#     1. FEC7 (write) + FED6 (indicate): what the Deye app's 5406 local-mode
#        reader uses (confirmed in the decompiled app).
#     2. FED4 (write + notify): the logger's AT channel. Observed working on real
#        hardware, so it stays as a fallback.
#   Service 0922 (loggers named D<serial>):
#     FEC7 (write) + FED8 (notify). Row 3 of the app's UUID table; confirmed on
#     a SUN-5K-G05P1-EU-CM2. Same AT+INVDATA protocol, replies have no 0000 pad.
# A channel that answers a read is remembered and used from then on.
SERVICE_CHANNELS = (
    (
        "0000fee7-0000-1000-8000-00805f9b34fb",
        (
            (
                "0000fec7-0000-1000-8000-00805f9b34fb",
                "0000fed6-0000-1000-8000-00805f9b34fb",
            ),
            (
                "0000fed4-0000-1000-8000-00805f9b34fb",
                "0000fed4-0000-1000-8000-00805f9b34fb",
            ),
        ),
    ),
    (
        "00000922-0000-1000-8000-00805f9b34fb",
        (
            (
                "0000fec7-0000-1000-8000-00805f9b34fb",
                "0000fed8-0000-1000-8000-00805f9b34fb",
            ),
        ),
    ),
)
CHANNEL_CANDIDATES = tuple(
    pair for _service, pairs in SERVICE_CHANNELS for pair in pairs
)

# After a timeout the stick may still send the reply late. Wait this long and
# discard anything that arrives, so a late reply cannot be taken for the answer
# to the next request (several blocks have the same register count).
STALE_REPLY_SETTLE = 1.5

MANUFACTURER = "Deye"
DEVICE_NAME = "Deye Inverter"
DEFAULT_LOGGER_NAME = "Deye inverter"
