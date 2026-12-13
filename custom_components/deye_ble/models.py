"""Model profiles for Deye BLE inverters.

Only add a profile once its register map has been confirmed on real hardware.
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class DeyeModelProfile:
    """Register map and hardware capabilities for one inverter family."""

    model: str
    phases: int
    mppt_count: int
    # (block id, first register, register count)
    read_blocks: tuple[tuple[int, int, int], ...]
    # Blocks holding static or slowly changing data.
    slow_blocks: frozenset[int] = frozenset()
    # Blocks only read while a meter is connected.
    meter_blocks: frozenset[int] = frozenset()
    # The temperature block is only read when 0x0012 (low byte) equals this.
    temperature_block: int = 6
    temperature_phase_code: int = 1


SUN_5K_6K_G05P1_EU_CM2 = DeyeModelProfile(
    # Family 5406. The 5K and 6K share commands, registers and scaling; only
    # rated power (0x0010) differs.
    model="SUN-5K/6K-G05P1-EU-CM2",
    phases=1,
    mppt_count=2,
    read_blocks=(
        (7, 0x0000, 8),  # serial, protocol version
        (1, 0x006D, 4),  # PV1 / PV2 voltage and current
        (2, 0x0049, 21),  # grid
        (8, 0x000C, 13),  # firmware, rated power, clock
        (4, 0x003B, 6),  # state and generation energy
        (6, 0x005A, 1),  # single-phase radiator temperature
        (5, 0x0065, 6),  # warning and fault bitfields
        (9, 0x00E4, 1),  # meter type; must precede block 3
        (3, 0x00C6, 13),  # meter
    ),
    slow_blocks=frozenset({7, 8, 9}),
    meter_blocks=frozenset({3}),
)

DEFAULT_MODEL_PROFILE = SUN_5K_6K_G05P1_EU_CM2

# Confirmed single-phase models of this profile, by rated power in W (0x0010).
# Only sets the device's Model field.
SINGLE_PHASE_MODELS_BY_RATED_POWER = {
    5000: "SUN-5K-G05P1-EU-CM2",
    6000: "SUN-6K-G05P1-EU-CM2",
}


def detect_model(
    profile: DeyeModelProfile, rated_power: float | None, phase_code: int | None
) -> str:
    """Return the model for the device page, or the profile's shared label.

    A specific model is only used when the inverter reports single phase
    (0x0012 low byte 1) and a listed rated power.
    """
    if phase_code == 1 and rated_power in SINGLE_PHASE_MODELS_BY_RATED_POWER:
        return SINGLE_PHASE_MODELS_BY_RATED_POWER[rated_power]
    return profile.model
