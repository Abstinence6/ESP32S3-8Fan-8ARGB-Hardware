# NotOnlyFans LC25 mixed 4+4 — UNROUTED, NOT FOR FABRICATION

| Connectors | Fan power (pin 2) | Speed control |
|---|---|---|
| FAN1–4 (`1J1`–`4J1`) | Unchanged per-channel LC25 output | Existing DC/PWM modes and `JP1` behavior |
| FAN5–8 (`5J1`–`8J1`) | Shared `+12V`, direct from the existing fan rail | 4-wire PWM on pin 4 through shared open-drain `U7`; no 2/3-wire speed control |

[Placed PCB](NotOnlyFans.kicad_pcb) · [FAN1–4 schematic](FanARGB_Channel_DC_PWM.kicad_sch) · [FAN5–8 schematic](FanARGB_Channel_PWM_Only.kicad_sch) · [pad/net CSV](channel-pad-netlist.csv) · [ECO audit](eco-report.json)

The FAN1–4 schematic remains a representative repeated channel: prepend the channel number to its references to find the corresponding PCB parts. The FAN5–8 schematic uses the actual PCB references and nets for all four physical channels; `U7` and `C11` each appear only once. The complete root schematic was not migrated: do **not** update the PCB from either isolated sheet. The full board still includes the untouched shared circuitry. The [legacy eight-LC files and placement previews](../README.md) remain unchanged; those previews do not show this mixed board.

## What changed

- The first 4+4 draft removed 19 footprints per FAN5–8: the high-side switch/driver and gate network, its decoupling, the LC/freewheel/overshoot/bypass network, and DC mode shunt `JP1`. Four of those removed lands (`R15`) were DNP.
- The shared PWM buffer replaces the four sets of `U1`, `Q4`, `R7`, `R8`, `R9` and `C3` with one TI `SN74LVC07APWR` (`U7`, TSSOP-14 4.4 × 5 mm, 0.65 mm pitch) and one local 100 nF 0603 decoupler (`C11`). That is **24 → 2 footprints** for the PWM stages, **264 → 242** for the 4+4 PCB, and **340 → 242** versus the legacy eight-LC PCB (948 → 704 pads and 171 → 135 named nets). These are footprint counts, not a fitted BOM.
- Pin 2 of FAN5–8 joins the same `+12V` rail as SATA `J1.13–15` and shared bulk `C2`. The native baseline has **no onboard series fuse/reverse-polarity stage on that net**; no existing protection elsewhere is bypassed or changed. Retained `5C1`–`8C1` are the original fan-rail bypass capacitors. Verify upstream protection and simultaneous start/stall and hot-plug transients before any release.
- Compared with the preceding buffered 4+4 draft, only placement and placement annotations changed. The outline, footprint-local pad geometry, embedded models, electrical pad/net maps, schematics, MCU mapping and firmware are unchanged. FAN5–8 retain their individual `FAN_PWM_OC` nets at pin 4, driven by separate open drains inside `U7`.

| Channel | Existing signal / `U7` input | To fan pin 4 / `U7` output |
|---|---|---|
| FAN5 | `5PWM` / 1 (1A) | `5FAN_PWM_OC` / 2 (1Y) |
| FAN6 | `6PWM` / 3 (2A) | `6FAN_PWM_OC` / 4 (2Y) |
| FAN7 | `7PWM` / 5 (3A) | `7FAN_PWM_OC` / 6 (3Y) |
| FAN8 | `8PWM` / 9 (4A) | `8FAN_PWM_OC` / 8 (4Y) |

`U7.14` uses `+3V3_AUX`; ground is pin 7. Unused inputs 11 and 13 are grounded; unused outputs 10 and 12 are no-connects. `C11` bypasses `+3V3_AUX` to GND. The 12 V rail powers only the fan power path, not the buffer or any PWM pull-up.

## Placement

- Physical top is `F.Cu`. It carries all four inductors, all five electrolytic/bulk capacitors (four channel `C2` plus shared `C2`), the four shunt headers `JP1`, all fan/ARGB and shared connectors, `SW1`, and the ESP32 module. No tall assembly is on the back. The four low-profile, DNP `R15` bypass lands moved to the back; their assembly restriction is unchanged. All eight small solder jumpers `SJ1` are accessible from the top in their own channels.
- FAN1–4 are on the lower edge; FAN5–8 are on the upper edge. Within each bank every position, rotation and footprint side is repeated by translation at **24.2 mm** pitch. The anchors are each `nJ1`, at X = 106.1511 / 130.3511 / 154.5511 / 178.7511 mm. Offsets below are `(Δx, Δy, angle, side)` in the native board coordinate system. The test compares all **38** refs per DC/PWM channel and **13** per PWM-only channel, not just these samples. The banks are different templates, not mirrored copies.

| Part | FAN1–4, Y anchor 135.0536 mm | FAN5–8, Y anchor 80.2036 mm |
|---|---|---|
| `J1` fan | `(0, 0, −90°, F)` | `(0, 0, 90°, F)` |
| `J2` ARGB | `(12.1, 0, 0°, F)` | `(12.1, 0, 180°, F)` |
| `L1` | `(11.8, −9.5036, −90°, F)` | — |
| `C2` output | `(−0.25, −8.5036, 0°, F)` | — |
| `JP1` | `(0, −2.8636, 0°, F)` | — |
| `C1` bypass | `(3.5, −4.5536, 90°, B)` | `(0, 2.9964, 0°, B)` |
| `SJ1` | `(7.1, −17.3036, 0°, F)` | `(12.1, 5.2464, 0°, F)` |

- The FAN1–4 fan/ARGB drill rows moved **5.25 mm outward** to make room for the repeated top-side `L1`/`C2`/`JP1` row. X and angles are unchanged; the actual right-angle contacts still mate outward and their tips now project about **5.03 mm** past `Edge.Cuts`. Temperature connector `J3` slid **3.00 mm** along the right edge away from the FAN4 inductor without changing X, angle or rightward mating. FAN5–8 connectors, SATA/PC/USB connectors, mechanical holes, `SW1`, ESP32 and its two-sided antenna restriction stayed fixed. Check enclosure and mated plug/strain relief fit before release; the extra overhang affects the enclosure.
- `U7` sits at X = **142.4511 mm**, the midpoint of the four PWM fan anchors, with `C11.1` **2.053 mm** from `U7.14`. In each DC/PWM power cell, projected pad-center distances are **2.173 mm** (`Q1.8`–`L1.1`), **1.346 mm** (`D1.1`–`L1.1`), **3.437 mm** (`C7.2`–`D1.2`), and **3.687 mm** (`C7.1`–`Q1.1`). These support short routing but are not trace lengths: route and verify the switch and driver loops, return paths and buffer decoupling next.
- The coarse planar audit measures a minimum **0.514 mm** same-side placement gap (`nJ1`/`nJP1`), **0.545 mm** to opposite-side through-hole pads (`4Q4`/`J3`), **0.723 mm** to the actual ESP32 antenna-zone boundary (`3R4`), **0.630 mm** to a 12 mm straight mating strip (`J3`/`J4`), and **0.350 mm** non-overhang edge setback (`J3`). It measures native courtyard boxes if present; otherwise it uses imported body outlines, explicit bounds for missing tall/legacy courtyards and pad envelopes for small exposed lands. It rejects unknown missing body bounds, but does not certify mating plug widths, bend radius, 3D/enclosure clearances or DFM. `FAN1`–`FAN8` are on the silkscreen; display both Fab layers to see the moved component references, and hide `Dwgs.User` for normal review.

## Reset behavior and release hold

With `+3V3_AUX` stable and the ESP32 GPIO high-impedance, each original 10 kΩ `R6` pulls its `U7` input high. A HIGH releases pin 4 to the fan's internal pull-up (full-speed request for a compatible fan); a LOW sinks pin 4. With logic supply at **0 V**, TI specifies `Ioff` (±10 µA at 5.5 V on the input or output), so the open drain is expected to remain released with bounded leakage. That guarantee does **not** apply to an intermediate rail voltage or override GPIO boot activity.

Use fans with a compatible PWM pull-up. [Intel's PWM fan interface limits](https://download.intel.com/design/processor/designex/318734.pdf#page=107) are 5.25 V open circuit and 5 mA short circuit per fan (20 mA total for four), with a logic-low threshold of 0.8 V. The [TI datasheet](https://www.ti.com/lit/ds/symlink/sn74lvc07a.pdf) limits the output pull-up to 5.5 V, specifies `VOL` ≤ 0.55 V at 24 mA with `VCC = 3.0 V`, and advises ≤ 50 mA total load current. **Do not connect a 12 V pull-up to pin 4.** Check actual fan pull-up voltage/current, logic-low level and edge transients; this comparison is not a measurement.

Scope pin 2 and pin 4 with real fans through cold start, reset, bootloader, brownout and independent rail loss, including partial 3.3 V ramps. FAN1–4 keep the legacy fail-ON qualification hold and DC validation lock. Routing, full schematic synchronization, power/thermal/transient testing and fabrication approval are pending.

## Regenerate and verify

From repository root (Python 3.10+):

```sh
python3 hardware/lc-25khz/build_mixed.py          # derive from the checked-in placed eight-LC sources
python3 hardware/lc-25khz/build_mixed.py --check  # byte-for-byte regeneration and all eight pad/net maps
python3 -m unittest discover -s hardware/lc-25khz -v
python3 hardware/lc-25khz/check_mixed_placement.py # dump and enforce the coarse XY checks
```

`build_mixed.py --check --netlists DC_PWM.xml PWM_ONLY.xml` additionally compares KiCad's independent XML exports to the PCB: the FAN1–4 representative sheet is mapped onto each of the four channels using exact per-channel net aliases, while FAN5–8 and the shared parts match their PCB pin/net pairs directly. The [pinned stock footprint templates](../footprint-sources/) are from the KiCad `kicad-footprints` library, tag `9.0.2` ([license](../footprint-sources/LICENSE.md)). KiCad 10 or newer is required for the native PCB. The legacy import blob used by `build.mjs` is not present in this checkout and is not used to generate the mixed variant.

Native KiCad **10.0.8** read both the previous buffered board and this board without conversion. DRC produced the same violation fingerprints in both: four pre-existing `J4` hole-clearance errors, 199 library warnings and 27 padstack warnings. Both boards have 499 unrouted connections. The previous KiCad 10.0.0 CI run reported two annular-width errors at the unchanged `J4` shield pads instead; comparisons use the same KiCad version on both files. The 10.0.8 position export matches all 242 saved poses, and native front and mirrored-back SVGs were plotted and inspected. The CI `LC25-cli-checks` artifact includes `mixed-front.svg`, `mixed-back.svg`, `mixed-placement.json` and `mixed-drc.json`.

The standalone sheets still have external `ARGB_DATA`/`+5V` or `ARGB_DATA_CH0x` and `U7` power inputs; no root-level ERC/routing/fabrication approval is implied by native XML parity or these placement checks.
