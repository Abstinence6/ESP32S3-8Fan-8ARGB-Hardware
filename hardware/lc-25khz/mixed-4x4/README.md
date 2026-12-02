# NotOnlyFans LC25 mixed 4+4 — UNROUTED, NOT FOR FABRICATION

| Connectors | Fan power (pin 2) | Speed control |
|---|---|---|
| FAN1–4 (`1J1`–`4J1`) | Unchanged per-channel LC25 output | Existing DC/PWM modes and `JP1` behavior |
| FAN5–8 (`5J1`–`8J1`) | Shared `+12V`, direct from the existing fan rail | 4-wire PWM on pin 4 only; no 2/3-wire speed control |

[Placed PCB](NotOnlyFans.kicad_pcb) · [FAN1–4 schematic](FanARGB_Channel_DC_PWM.kicad_sch) · [FAN5–8 schematic](FanARGB_Channel_PWM_Only.kicad_sch) · [pad/net CSV](channel-pad-netlist.csv) · [ECO audit](eco-report.json)

The two editable schematics cover the two repeated channel circuits, matching the scope of the legacy KiCad channel sheet. The PCB reference is the channel number followed by the schematic reference. The complete root schematic was not migrated: do **not** update the PCB from either isolated sheet. The full board still includes the untouched shared circuitry. The [legacy eight-LC files and placement previews](../README.md) remain unchanged; those previews do not show this mixed board.

## What changed

- 19 footprints removed from each of FAN5–8: high-side switch/driver and gate network (`Q1`, `Q2`, `U2`, `D2`, `R2`–`R5`, `R14`); driver and switch-loop decoupling (`C4`, `C5`, `C7`); LC/freewheel/overshoot/bypass network (`L1`, `C2`, `C6`, `D1`, `D5`, `R15`); and DC mode shunt `JP1`. `R15` was already DNP, so 76 footprint removals comprise 72 non-DNP footprint removals and four DNP lands. PCB totals: **340 → 264 footprints**, 948 → 756 pads, 171 → 147 named nets. This is not a fitted BOM count for the whole board.
- Pin 2 of FAN5–8 joins the same `+12V` rail as SATA `J1.13–15` and shared bulk `C2`. The native baseline has **no onboard series fuse/reverse-polarity stage on that net**; no existing protection elsewhere is bypassed or changed. Retained `5C1`–`8C1` are the original fan-rail bypass capacitors. Verify upstream protection and simultaneous start/stall and hot-plug transients before any release.
- FAN1–4 and all other retained footprints, poses, outline and pad nets are unchanged except the four pin-2 net edits. FAN pin 1 (GND), pin 3 (TACH) and pin 4 (open collector), the MCU mapping, TACH conditioning and all eight ARGB channels remain as in the source. No firmware changed.

## Reset behavior and release hold

With `+3V3_AUX` stable and the ESP32 GPIO high-impedance, retained `R6` pulls `U1.1` high; the SN74LVC2G14 inverter drives `U1.6` low. `R8` and the `R9` base pull-down hold `Q4` off, so the fan's own pull-up releases pin 4 high (a full-speed request for a compatible fan). A driven GPIO high releases pin 4; a driven low sinks pin 4. With `+3V3_AUX` fully absent, U1's specified `Ioff` behavior and `R9` are expected to leave Q4 off. FAN5–8 still receive the available 12 V independently of the controller's logic. See the [TI inverter datasheet](https://www.ti.com/lit/ds/symlink/sn74lvc2g14.pdf), [onsemi transistor datasheet](https://www.onsemi.com/pdf/datasheet/mmbt3904lt1-d.pdf) and [wiring reference](../../../docs/WIRING.md) for the open-collector interface; the wiring reference's generic transistor example omits LC25's preceding inverter.

This is a circuit inference, **not** an observed reset waveform. Scope pin 2 and pin 4 with real fans through cold start, reset, bootloader, brownout and independent rail loss, including partial 3.3 V ramps/GPIO boot activity. FAN1–4 keep the legacy fail-ON qualification hold and DC validation lock. Routing, full schematic synchronization, power/thermal/transient testing and fabrication approval are pending.

## Regenerate and verify

From repository root (Python 3.10+):

```sh
python3 hardware/lc-25khz/build_mixed.py          # derive from the checked-in placed eight-LC sources
python3 hardware/lc-25khz/build_mixed.py --check  # byte-for-byte regeneration and all eight pad/net maps
```

`build_mixed.py --check --netlists DC_PWM.xml PWM_ONLY.xml` additionally checks KiCad's own XML exports from the two sheets. KiCad 10 or newer is required for the native PCB. The legacy import blob used by `build.mjs` is not present in this checkout and it is not used to generate the mixed variant.

Local KiCad 9.0.2 checks: both native schematics exported to XML and SVG; across the two standalone sheets, the only ERC errors were the same two externally connected labels already flagged in the legacy sheet (`ARGB_DATA`, `+5V`). Library and off-grid warnings remain. DRC on temporary KiCad 9 compatibility copies of both boards found the same eight existing `J4` errors (four annular width and four hole clearance); the board remains unrouted. The original KiCad 10 format was retained; the native-board CI check is not a release gate or fabrication sign-off.
