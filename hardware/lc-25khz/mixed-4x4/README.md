# NotOnlyFans LC25 mixed 4+4 — UNROUTED, NOT FOR FABRICATION

| Connectors | Fan power (pin 2) | Speed control |
|---|---|---|
| FAN1–4 (`1J1`–`4J1`) | Unchanged per-channel LC25 output | Existing DC/PWM modes and `JP1` behavior |
| FAN5–8 (`5J1`–`8J1`) | Shared `+12V`, direct from the existing fan rail | 4-wire PWM on pin 4 through shared open-drain `U7`; no 2/3-wire speed control |

[Placed PCB](NotOnlyFans.kicad_pcb) · [FAN1–4 schematic](FanARGB_Channel_DC_PWM.kicad_sch) · [FAN5–8 schematic](FanARGB_Channel_PWM_Only.kicad_sch) · [pad/net CSV](channel-pad-netlist.csv) · [ECO audit](eco-report.json)

The FAN1–4 schematic remains a representative repeated channel: prepend the channel number to its references to find the corresponding PCB parts. The FAN5–8 schematic uses the actual PCB references and nets for all four physical channels; `U7` and `C11` each appear only once. The complete root schematic was not migrated: do **not** update the PCB from either isolated sheet. The full board still includes the untouched shared circuitry. The [legacy eight-LC files and placement previews](../README.md) remain unchanged; those previews do not show this mixed board.

## What changed

- The first 4+4 draft removed 19 footprints per FAN5–8: the high-side switch/driver and gate network, its decoupling, the LC/freewheel/overshoot/bypass network, and DC mode shunt `JP1`. Four of those removed lands (`R15`) were DNP.
- The shared PWM buffer replaces the four sets of `U1`, `Q4`, `R7`, `R8`, `R9` and `C3` with one TI `SN74LVC07APWR` (`U7`, TSSOP-14 4.4 × 5 mm, 0.65 mm pitch) and one local 100 nF 0603 decoupler (`C11`). That is **24 → 2 footprints** for the PWM stages, **264 → 242** for the 4+4 PCB, and **340 → 242** versus the legacy eight-LC PCB (948 → 704 pads and 171 → 135 named nets). These are footprint counts, not a fitted BOM. The two new footprints sit on the front in the freed FAN7 stage area, with `C11.1` near `U7.14`; route their supply and ground connections short when the board is routed.
- Pin 2 of FAN5–8 joins the same `+12V` rail as SATA `J1.13–15` and shared bulk `C2`. The native baseline has **no onboard series fuse/reverse-polarity stage on that net**; no existing protection elsewhere is bypassed or changed. Retained `5C1`–`8C1` are the original fan-rail bypass capacitors. Verify upstream protection and simultaneous start/stall and hot-plug transients before any release.
- Compared with the preceding 4+4 draft, all 240 retained footprint expressions—including FAN1–4, FAN5–8 connector poses and fan power, TACH, ARGB, and input pull-ups—are unchanged. The outline, MCU mapping and firmware are unchanged too. FAN5–8 retain their individual `FAN_PWM_OC` nets at pin 4, now driven by separate open drains inside `U7`.

| Channel | Existing signal / `U7` input | To fan pin 4 / `U7` output |
|---|---|---|
| FAN5 | `5PWM` / 1 (1A) | `5FAN_PWM_OC` / 2 (1Y) |
| FAN6 | `6PWM` / 3 (2A) | `6FAN_PWM_OC` / 4 (2Y) |
| FAN7 | `7PWM` / 5 (3A) | `7FAN_PWM_OC` / 6 (3Y) |
| FAN8 | `8PWM` / 9 (4A) | `8FAN_PWM_OC` / 8 (4Y) |

`U7.14` uses `+3V3_AUX`; ground is pin 7. Unused inputs 11 and 13 are grounded; unused outputs 10 and 12 are no-connects. `C11` bypasses `+3V3_AUX` to GND. The 12 V rail powers only the fan power path, not the buffer or any PWM pull-up.

## Reset behavior and release hold

With `+3V3_AUX` stable and the ESP32 GPIO high-impedance, each original 10 kΩ `R6` pulls its `U7` input high. A HIGH releases pin 4 to the fan's internal pull-up (full-speed request for a compatible fan); a LOW sinks pin 4. With logic supply at **0 V**, TI specifies `Ioff` (±10 µA at 5.5 V on the input or output), so the open drain is expected to remain released with bounded leakage. That guarantee does **not** apply to an intermediate rail voltage or override GPIO boot activity.

Use fans with a compatible PWM pull-up. [Intel's PWM fan interface limits](https://download.intel.com/design/processor/designex/318734.pdf#page=107) are 5.25 V open circuit and 5 mA short circuit per fan (20 mA total for four), with a logic-low threshold of 0.8 V. The [TI datasheet](https://www.ti.com/lit/ds/symlink/sn74lvc07a.pdf) limits the output pull-up to 5.5 V, specifies `VOL` ≤ 0.55 V at 24 mA with `VCC = 3.0 V`, and advises ≤ 50 mA total load current. **Do not connect a 12 V pull-up to pin 4.** Check actual fan pull-up voltage/current, logic-low level and edge transients; this comparison is not a measurement.

Scope pin 2 and pin 4 with real fans through cold start, reset, bootloader, brownout and independent rail loss, including partial 3.3 V ramps. FAN1–4 keep the legacy fail-ON qualification hold and DC validation lock. Routing, full schematic synchronization, power/thermal/transient testing and fabrication approval are pending.

## Regenerate and verify

From repository root (Python 3.10+):

```sh
python3 hardware/lc-25khz/build_mixed.py          # derive from the checked-in placed eight-LC sources
python3 hardware/lc-25khz/build_mixed.py --check  # byte-for-byte regeneration and all eight pad/net maps
```

`build_mixed.py --check --netlists DC_PWM.xml PWM_ONLY.xml` additionally compares KiCad's independent XML exports to the PCB: the FAN1–4 representative sheet is mapped onto each of the four channels using exact per-channel net aliases, while FAN5–8 and the shared parts match their PCB pin/net pairs directly. The [pinned stock footprint templates](../footprint-sources/) are from the KiCad `kicad-footprints` library, tag `9.0.2` ([license](../footprint-sources/LICENSE.md)). KiCad 10 or newer is required for the native PCB. The legacy import blob used by `build.mjs` is not present in this checkout and is not used to generate the mixed variant.

Local KiCad 9.0.2 checks: both native schematics exported to XML and SVG. Standalone ERC flags external `ARGB_DATA`/`+5V` connections on the representative sheet, each `ARGB_DATA_CH0x` connection on the FAN5–8 sheet, and the two externally supplied `U7` power pins; library warnings and legacy off-grid warnings remain. DRC on temporary KiCad 9 compatibility copies reported no new violations versus the preceding 4+4 draft, including no new placement violations; the eight existing `J4` errors (four annular-width and four hole-clearance errors) remain. The native KiCad 10 format is unchanged, and the native-board CI check is not a fabrication sign-off.
