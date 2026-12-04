# Contributing

Thank you for helping improve Deye BLE. Contributions are welcome for
protocol research, testing, and expanding compatibility with Deye
inverter and logger models.

**These captures are for read-only monitoring research only.** Never send
register-write, configuration, provisioning, reset, or firmware commands
(see [Important notes](#important-notes)).

## 1. Capture BLE information with nRF Connect (Android)

### Before connecting

The logger supports only one Bluetooth connection at a time, so close
everything else that may be connected to it:

1.  If the Deye app is connected in **Local Connect**, disconnect from the
    logger in the app before connecting with nRF Connect. The app's normal
    cloud mode does not use this Bluetooth link.
2.  If this integration is already set up for the logger, turn its
    **BLE Connection** switch **off** (this disconnects immediately), before you test.

### Find and verify the logger

1.  Open nRF Connect and find the logger in the device list.
2.  Verify that it is the correct device by checking its signal strength
    (RSSI) and comparing it with the expected nearby logger.
3.  Before connecting, tap **RAW** on the logger's entry in the list. This
    shows the raw advertising data the logger is broadcasting. Copy the raw
    values exactly as shown, without editing, and keep them for your report.
4.  Open the device details and connect.

### Copy the nRF Connect log

1.  Wait for the connection and GATT service discovery to complete.
2.  In the GATT view, for each characteristic that offers them:
    -   tap the **read** icon (single down arrow) if it supports Read, and
    -   tap the **notify/indicate** icon (triple down arrow) to enable
        notifications or indications.

    Enabling notifications writes only the standard client configuration
    descriptor. It is the only write allowed (see the warning below).
3.  Open the three-dot menu and select **Show log**.
4.  Use **Copy** or **Save/Share** to export the complete log.
5.  Include the unedited log in your contribution. It contains the
    discovered services, characteristics, their properties, and
    connection events.

**Do not send data or commands from nRF Connect.** Do not write to
characteristics, change settings, or try undocumented commands. Only capture
the connection and discovered GATT information, unless the maintainer
specifically asks for a controlled read-only test.

## 2. Capture an Android Bluetooth HCI snoop log (ADB)

An HCI snoop log records Bluetooth traffic between Android and the
logger. It can help inspect connection setup, GATT operations, MTU
negotiation, indications, raw packets, and disconnects.

### Enable HCI snoop logging on the phone

1.  Close nRF Connect and make sure nothing else (such as this integration)
    is connected to the logger.
2.  Open Android **Developer options**.
3.  Find **Enable Bluetooth HCI snoop log** and enable it. If your phone
    offers a logging level, choose **Full**.
4.  Turn Bluetooth **off**, then turn it **on** again so the setting
    takes effect.
5.  Use the **Deye app** to connect to the logger in **Local Connect** and reproduce the
    session you want to capture.
6.  Allow the Deye app to communicate with the logger long enough to
    capture the session (open the screens that show the values you want
    documented).

### Retrieve the Bluetooth log using ADB

1.  Install Android SDK Platform Tools on a computer.

2.  Enable USB debugging on the phone and connect it to the computer
    using USB.

3.  Open a terminal / Command Prompt and verify the phone is detected:

    ``` sh
    adb devices
    ```

4.  Generate the Android bug report:

    ``` sh
    adb bugreport deye_ble_log.zip
    ```

5.  Wait for the command to finish. It can take several minutes.

6.  Extract `deye_ble_log.zip` on the computer.

7.  Search inside the extracted files for the Bluetooth snoop file. A
    common path is:

    ``` text
    FS/data/misc/bluetooth/logs/
    ```

    The file is commonly named `btsnoop_hci.log`, although the path and
    filename vary by Android version and manufacturer.

8.  Include **only** the `btsnoop_hci.log` file in your contribution. If
    you cannot find it, include only the relevant extracted Bluetooth log
    files. **Do not upload the whole bug report ZIP**: it contains
    personal data about your phone, apps and accounts.

### Direct pull (Rooted device)

Some Android builds store the file at:

``` text
/data/misc/bluetooth/logs/btsnoop_hci.log
```

You can try:

``` sh
adb shell ls -l /data/misc/bluetooth/logs/
adb pull /data/misc/bluetooth/logs/btsnoop_hci.log
```

## 3. What to submit

Please attach the following to your GitHub issue or model-support
report.

### Inverter and logger details

-   Exact inverter model from its label (for example,
    `SUN-6K-G05P1-EU-CM2`).
-   Whether it is single-phase or three-phase, and on-grid or hybrid.
-   Logger model or hardware revision, if known.
-   Logger firmware and inverter control/communication firmware
    versions, if available.
-   The logger's advertised Bluetooth name. If it contains the logger's serial number, replace the last few digits with `X`, for example `AP_15551XXXXX`.

### Captured data

-   Complete nRF Connect log, including raw advertising data and all values/events captured in the Logger view. Copy or export the log directly from the app without editing it.
-   Android `btsnoop_hci.log`, if available.
-   Data/Screenshots from the Deye app showing the relevant live values while
    connected in **Local Connect**.

## Important notes
-   Redact inverter and logger serial numbers from text and screenshots before submitting.
-   Do not modify raw capture files. Serial numbers may appear inside raw packets; if this is a concern, contact the maintainer before sharing the files.
-   Leave Bluetooth addresses visible, as they are useful for our investigation.
-   Firmware versions can affect BLE behaviour and protocol compatibility. Include firmware versions whenever possible.
-   Do not assume two inverters with similar model names use the same BLE protocol.
-   Do not guess register addresses, scaling factors, phase configuration, or fault meanings. Raw evidence helps verify these safely.
-   Do not send register-write, configuration, provisioning, reset, or firmware commands. These captures are for read-only monitoring protocol research.
