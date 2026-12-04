"""Fault descriptions for fault bits F01-F64 (single-phase on-grid fault list).

Bit order: confirmed from the Deye app's own decoding. Registers 0x0067-0x006A hold
F01-F64 in order, and bit 0 (the least significant bit) of each register is its
lowest code (0x0067 bit 0 = F01 ... 0x006A bit 15 = F64).

Descriptions: F01-F64 are verified against the SUN-6K-G05P1-EU-CM2 manual's fault
table. (The text of F01-F09 cannot be extracted from the PDF as text, so they were
checked on the page itself.)

Each entry is (description, advice). Advice is supplementary text that is not part
of the manual table and is empty when none is known.
"""

FAULTS: dict[str, tuple[str, str]] = {
    "F01": ("DC input polarity reverse fault", "Check the polarity of the PV string connections."),
    "F02": ('DC insulation impedance permanent fault', "Check the inverter's earth/ground connection."),
    "F03": ("DC leakage current fault", ""),
    "F04": ("Ground fault GFDI", "Check the PV output wiring."),
    "F05": ("Read the memory error", "Memory read failed. Restart the inverter; contact your installer or Deye service if it returns."),
    "F06": ("Write the memory error", "Memory write failed. Restart the inverter; contact your installer or Deye service if it returns."),
    "F07": ("GFDI blown fuse", ""),
    "F08": ("GFDI grounding touch failure", ""),
    "F09": ("IGBT damaged by excessive drop voltage", ""),
    "F10": ("Auxiliary switch power supply failure", ""),
    "F11": ("AC main contactor errors", ""),
    "F12": ("AC auxiliary contactor errors", ""),
    "F13": ("Working mode changed / Grid mode changed", ""),
    "F14": ("DC firmware over current", ""),
    "F15": ("AC firmware over current", "The internal AC current sensing or its wiring may be faulty. Restart the inverter; contact your installer or Deye service if it returns."),
    "F16": ("GFCI (RCD) AC leakage current fault", "Leakage current above the limit. Check the PV array and DC wiring for insulation faults. Restart the inverter; contact your installer or Deye service if it returns."),
    "F17": ("Three phase current, over-current fault", ""),
    "F18": ("AC over current fault of hardware", "Hardware AC overcurrent. Check the AC current sensing circuit and its wiring. Restart the inverter; contact your installer or Deye service if it returns."),
    "F19": ("All hardware failure synthesis", "General hardware fault; can appear when a Wi-Fi plug-in is fitted. Restart the inverter; contact your installer or Deye service if it returns."),
    "F20": ("DC over current fault of the hardware", ""),
    "F21": ("DC leakage flow fault", ""),
    "F22": ("Crash stop (if there is a stop button)", "Contact your installer."),
    "F23": ("AC leakage current is transient over current", "Sudden leakage current spike. Check the PV array and DC wiring for insulation faults. Restart the inverter; contact your installer or Deye service if it returns."),
    "F24": ("DC insulation impedance failure", "Insulation resistance too low. Check the grounding of the PV frames and inverter, and the AC/DC cables and terminals for damaged insulation or shorts to earth. Restart the inverter; contact your installer or Deye service if it returns."),
    "F25": ("DC feedback fault", ""),
    "F26": ("The DC busbar is unbalanced", ""),
    "F27": ("DC end insulation error", ""),
    "F28": ("Inverter 1 DC high fault", ""),
    "F29": ("AC load switch failure", ""),
    "F30": ("AC main contactor failure", "Check the AC relays and their drive circuit. Restart the inverter; contact your installer or Deye service if it returns."),
    "F31": ("DC boost soft start", ""),
    "F32": ("Inverter 2 DC high fault", ""),
    "F33": ("AC over current", "The AC current sensor or its circuit may be faulty; also check that the inverter type setting is correct."),
    "F34": ("AC current over load", ""),
    "F35": ("No AC grid", "No grid detected. Check the grid voltage and the AC connector. Restart the inverter; contact your installer or Deye service if it returns."),
    "F36": ("AC grid phase error", ""),
    "F37": ("AC three-phase voltage unbalance failure", ""),
    "F38": ("AC three-phase current unbalance failure", ""),
    "F39": ("AC over current (one cycle)", "Check the AC current sensor and its circuit. Restart the inverter; contact your installer or Deye service if it returns."),
    "F40": ("DC over current", ""),
    "F41": ("AC Line W,U over voltage", "Check the AC voltage protection settings, the AC cable gauge and the voltage difference between the inverter display and the meter."),
    "F42": ("AC Line W,U low voltage", "Check the AC voltage protection settings and that the AC cables are firmly connected."),
    "F43": ("AC Line V,W over voltage", ""),
    "F44": ("AC Line V,W low voltage", ""),
    "F45": ("AC Line U,V over voltage", ""),
    "F46": ("AC Line U,V low voltage", ""),
    "F47": ("AC Over frequency", "Check the frequency protection settings."),
    "F48": ("AC lower frequency", "Check the frequency protection settings."),
    "F49": ("U phase grid current DC component over current", ""),
    "F50": ("V phase grid current DC component over current", ""),
    "F51": ("W phase grid current DC component over current", ""),
    "F52": ("AC inductor A, phase current DC current high", ""),
    "F53": ("AC inductor B, phase current DC current high", ""),
    "F54": ("AC inductor C, phase current DC current high", ""),
    "F55": ("DC busbar voltage is too high", "Check the PV and DC bus voltage. If PV voltage is above the limit, reduce the number of panels in series."),
    "F56": ("DC busbar voltage is too low", "Often low PV voltage, for example early morning. Check the PV and DC bus voltage. Restart the inverter; contact your installer or Deye service if it returns."),
    "F57": ("AC reverse irrigation", ""),
    "F58": ("AC grid U over current", ""),
    "F59": ("AC grid V over current", ""),
    "F60": ("AC grid W over current", ""),
    "F61": ("Reactor A phase over current", ""),
    "F62": ("Reactor B phase over current", ""),
    "F63": ("ARC fault", "Check the PV module cable connections and clear the fault; contact Deye if it returns."),
    "F64": ("IGBT heat sink high temperature", "Check the temperature sensor and that the firmware and inverter model setting match the hardware. Restart the inverter; contact your installer or Deye service if it returns."),
}
