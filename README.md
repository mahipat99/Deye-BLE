# Deye BLE for Home Assistant

<img src="https://raw.githubusercontent.com/mahipat99/Deye-BLE/main/custom_components/deye_ble/brand/icon.png" alt="Deye BLE logo" width="96">

A read-only Home Assistant integration for **Deye solar inverters**. It talks locally to the inverter's Wi-Fi/BLE logger over Bluetooth Low Energy. No cloud account is needed, only a Bluetooth adapter or an ESPHome Bluetooth proxy within range of the logger.

> Unofficial project, not affiliated with Deye. It has been tested only on the inverters listed under [Supported hardware](#supported-hardware).

## Features

- PV1 / PV2 voltage, current and power, plus total PV power
- Grid voltage, current, frequency, output power and power factor
- Daily and total generation energy
- Inverter state, warning and fault codes, with a description for each active fault
- Radiator (IGBT) temperature, firmware versions, rated power
- Optional meter power and load, import and export energy (needs a Deye meter, disabled by default)
- **BLE Connection** switch, **Automatic Polling** switch and **Poll Now** button
- Values survive a Home Assistant restart, so energy totals are still shown at night
- Downloadable, redacted diagnostics

## Requirements

- Home Assistant 2025.8.0 or newer with the **Bluetooth** integration working. A local adapter or an ESPHome Bluetooth proxy works; it must be *connectable*.
- The logger must be in range. Its Bluetooth name is `AP_` followed by the logger serial number, or a 10-character name starting with `D` (for example `D264XXXXXX`).
- No pairing, password or encryption is needed on the tested loggers.

## Installation

### HACS (custom repository)

[![Open your Home Assistant instance and open this repository in the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=mahipat99&repository=Deye-BLE&category=integration)

Use the button above to open this repository in HACS, or add it manually:

1. In HACS open the three-dot menu and choose **Custom repositories**.
2. Add `https://github.com/mahipat99/Deye-BLE` with category **Integration**.
3. Search for **Deye BLE**, download it, and restart Home Assistant.
4. Go to **Settings → Devices & services**. A discovered logger shows up automatically; otherwise choose **Add integration → Deye BLE**, or use this button after the restart:

   [![Open your Home Assistant instance and start setting up the Deye BLE integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=deye_ble)

### Manual

Copy `custom_components/deye_ble` into `config/custom_components/`, restart Home Assistant and add the integration as above.

When you add the integration it connects once to confirm that a Deye Bluetooth service and a usable write/notify characteristic pair are present: `FEE7` with `FEC7`/`FED6` or `FED4`, or `0922` with `FEC7`/`FED8` (loggers named `D<serial>`).

**The logger accepts only one Bluetooth connection at a time.** The Deye app's **Local Connect** also works over Bluetooth, so while the app is connected in Local Connect the integration cannot connect, and while the integration is connected the app cannot use Local Connect. Disconnect or close the app (and any Bluetooth tool such as nRF Connect) before adding or using the integration. The app's normal **cloud mode** does not use this Bluetooth link, so it is not affected.

## Controls

| Entity | What it does |
|---|---|
| **BLE Connection** (switch) | Master switch. OFF disconnects immediately, turns Automatic Polling OFF and blocks all Bluetooth use, including Poll Now. ON only *allows* Bluetooth; it does not turn polling back on. |
| **Automatic Polling** (switch) | OFF stops scheduled reads. Poll Now still works while BLE Connection is ON. In Always Connected mode the link stays open. Turning it ON while BLE Connection is OFF is refused. |
| **Poll Now** (button) | Reads every register block once. Unavailable while BLE Connection is OFF, and refused during a cloud upload break. |
| **BLE Connected** (diagnostic) | Whether a Bluetooth link is open right now. |

Both switches keep their state across restarts and stay available while the inverter is asleep.

## Configuration

Open the integration and choose **Configure**.

| Setting | Default | Meaning |
|---|---|---|
| Connection mode | Connect on Demand | **Connect on Demand** connects for each poll and disconnects afterwards. **Always Connected** keeps the link open. |
| Polling interval | 60 s | Time between automatic polls, 30 to 300 s. A shorter value saved by an older version is raised to 30 s. |
| Cloud upload break | 0 (off) | *Always Connected only.* Every this many minutes (0 to 1440) the link is released for 60 seconds so the logger can upload to the Deye cloud. |

In Connect on Demand mode the link is already free between polls, so the cloud upload break is not needed. While a break is running, scheduled polls are skipped and Poll Now is refused.

## When the inverter is asleep

The inverter and its logger power down at night. After three poll cycles in a row with no answer (the first one, if nothing has answered since Home Assistant started) the integration treats the inverter as offline:

| Values | While offline |
|---|---|
| Daily and total energy (generation, load, import, export), rated power, firmware, serial | Keep their last known value, also across restarts |
| PV voltage, current and power, grid current, grid output power | Show 0 |
| Grid voltage, frequency, power factor, radiator temperature, meter power and load power | Unavailable |
| Inverter State | **Offline** |

Polling also slows to every 5 minutes (or your interval if it is longer) while the inverter is offline, in **Standby** or **Turn Off**. It returns to your interval as soon as the inverter reports another state. Expect up to 5 minutes of delay in picking up the inverter at sunrise.

A Bluetooth outage in daylight looks the same as an asleep inverter, so PV power shows 0 until the link is back.

## How polling works

- Registers are read one block at a time with 0.6 s between requests.
- Serial, firmware, rated power, clock and meter detection are slow data: read on the first poll and then every 10 minutes. **Poll Now** reads everything.
- If no meter is connected, the meter block is skipped. Meter sensors are disabled by default; enable them in the entity settings if you have a Chint or Eastron meter.
- If a poll gets no answer to its first request, the cycle stops instead of waiting for every block to time out.
- A block that keeps failing while other blocks in the same cycle succeed (for example a register this firmware does not support) is backed off: after 3 failures in a row it is retried after 60 s, then 120 s, 240 s and so on up to 30 minutes. A successful read resets it, and **Poll Now** always tries it. Diagnostics show `block_failures` and a `backoff` status per block.
- Connections pass a callback to `bleak-retry-connector`, so a retry can move to another Bluetooth adapter or proxy that currently has the better signal.

## Entities

- **Sensors:** PV1/PV2 voltage, current and power, PV power, grid values, power factor, daily/total generation, radiator temperature, inverter state, fault and warning codes.
- **Diagnostic:** warning and fault registers, firmware versions, rated power, meter type, BLE RSSI (see the RSSI note under Limitations), BLE Connected.
- **Inverter State** is an enum sensor with the values `standby`, `self_check`, `normal`, `alarm`, `failure`, `turn_off`, `unknown` (a state code this integration does not know) and `offline` (no answer from the inverter). Home Assistant shows translated text. Automations should use the lower-case values; older versions used the display text (`Normal`, `Turn Off`), so update any automation that compares against it.
- **Fault Codes / Warning Codes** show `OK` or a list such as `F01, F32`. Home Assistant limits a state to 255 characters, so a very long list ends with `(+N more)`. The Fault Codes attributes always list every active fault.
- **Safety Type** is shown the way the Deye app shows it, as 4 hexadecimal characters (for example `0007`).
- **Disabled by default:** serial number, protocol version, safety type, model profile, inverter clock, last successful update, and the meter sensors.

Notes:

- PV power is not a register on the inverter; it is calculated as voltage × current.
- Radiator temperature follows the Deye app: register `0x0012` (low byte only) selects the temperature register. Value `1` (single phase) reads `0x005A`; any other value (for example `3`, three phase, which would use `0x005B`) is not supported by this profile, so the temperature sensor is left empty and a warning is logged. The `0x0012` high byte is not decoded.
- **Model Profile** is a fixed description of the validated profile (2 MPPT, single phase). It is not read from the inverter.
- The `SUN-6K-G05P1-EU-CM2` profile is single-phase with 2 MPPT trackers. PV1 uses registers `0x006D`/`0x006E` and PV2 uses `0x006F`/`0x0070`, each scaled by 0.1.
- Daily and total **load** energy come from the separate meter block and are not the same as generation energy.
- Warnings are decoded as `W01`–`W32` (registers `0x0065`–`0x0066`) and faults as `F01`–`F64` (`0x0067`–`0x006A`), numbered sequentially. The bit order is confirmed from the Deye app's own decoding: bit 0 (the least significant bit) of each register is its lowest code, so bit 0 of `0x0067` is F01 and bit 15 of `0x006A` is F64. Warning descriptions are not available, so warnings show as codes only.
- The **Fault Codes** sensor lists active codes. Its attributes add a description and, where known, some advice.
  - The **F01–F64** descriptions are verified against the SUN-6K-G05P1-EU-CM2 manual's fault table. The text of F01–F09 cannot be extracted from the PDF as text, so those were checked on the page itself.
  - The advice text is supplementary and is not part of the manual table.
  - The raw fault-register sensors are there for checking.

## Diagnostics and logging

Use the device's **Download diagnostics** action. The Bluetooth address, logger name and serial numbers are redacted. For more detail, enable debug logging (commands, raw notifications, per-block results) and review the logs before sharing them:

```yaml
logger:
  default: warning
  logs:
    custom_components.deye_ble: debug
```

## Protocol summary

Observed on real hardware. See `protocol.py`.

- GATT service `0xFEE7` (loggers named `AP_<serial>`). Two request/reply channels are supported and tried in this order:
  1. Write `0xFEC7`, replies as indications on `0xFED6`. This is what the Deye app's local reader uses.
  2. `0xFED4` for both writing and notifications. This is the logger's AT channel. It was the first channel seen working on real hardware and is kept as a fallback.
- GATT service `0x0922` (loggers named `D<serial>`, advertised together with manufacturer ID `0x0922`, which is how Home Assistant discovers them): write `0xFEC7`, replies as notifications on `0xFED8`. Same commands and replies as above. The other characteristics on this service (`FED6`, `FED5`, `FFF4`, `FFF3`) are not used.
- The logger answers one command per write; extra commands in the same write are ignored.
- The channel that answers is remembered. If a connection gets no answer at all before any channel has worked, the next available channel is tried on the following poll.
- After a timeout the integration waits 1.5 s and discards anything that arrives. Replies do not include a register address and several blocks have the same register count, so a late reply must never be taken for the next answer.
- Request: `AT+INVDATA=<len>,<Modbus RTU frame as uppercase hex>\n`, slave `01`, function `03`, CRC16 low byte first. `<len>` is `8` for reads.
- Reply: notification `+ok=<Modbus response hex>0000`. The trailing `0000` is padding and is optional: loggers named `D<serial>` end the reply at the CRC. Replies are sliced by the Modbus byte count and the CRC is checked. Errors start with `+err`.
- The family code can be read with `AT+DTYPE\n`. Supported inverters answer `+ok=21510,21510` (`0x5406`).
- Registers are big-endian 16-bit words. 32-bit values store the **low word first**.
- Example: reading registers 3 to 7 sends `AT+INVDATA=8,01030003000575C9`.

## Supported hardware

| Inverter model | Phase | MPPT | Logger | Status |
|---|---:|---:|---|---|
| SUN-6K-G05P1-EU-CM2 | Single-phase | 2 | `AP_<serial>`, service `FEE7` | Tested |
| SUN-5K-G05P1-EU-CM2 | Single-phase | 2 | `D<serial>`, service `0922` | Tested |

Both report family `5406` and use the same commands, registers and scaling.

Thanks to Ashok for testing the SUN-5K-G05P1-EU-CM2 and sharing the captures that made this support possible.

Other models need their own confirmed register map and live test data. Reports and diagnostics from other Deye models are welcome at the [issue tracker](https://github.com/mahipat99/Deye-BLE/issues). See [CONTRIBUTING.md](CONTRIBUTING.md) for how to capture the BLE data that is needed.

## Limitations

- Read-only. The integration never sends write or provisioning commands (Wi-Fi setup, data mode, register writes).
- Only the models listed above are supported.
- The logger allows one Bluetooth connection at a time, so the Deye app in Local Connect and this integration cannot be connected at the same time. Cloud mode in the app is unaffected.
- Meter values only exist with a Chint or Eastron meter connected.
- **BLE RSSI is only live in Connect on Demand mode.** RSSI comes from Bluetooth advertisements, and the logger stops advertising while a link is open. In **Always Connected** mode the RSSI sensor therefore shows the last value seen before the connection was made (or the last advertisement received), not a live reading, and it will not follow later changes in signal quality. The diagnostics field `last_rssi_time` shows when it was last updated. For a live signal reading, use Connect on Demand mode.

## License

Released under the [MIT License](LICENSE).
