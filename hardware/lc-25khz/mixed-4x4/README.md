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
- All **20 external connector footprints** are identical to the pre-rearrangement buffered draft (`4429411901e8864ba8cc36bc0995c3690533c582`); the generator does not place or rotate them. The table uses native KiCad coordinates in mm. All rows are on `F.Cu`.

| Connector | X | Y | Angle |
|---|---|---|---|
| `1J1`–`4J1` fan | 106.1511 / 130.3511 / 154.5511 / 178.7511 | 129.8036 | −90° |
| `1J2`–`4J2` ARGB | 118.2511 / 142.4511 / 166.6511 / 190.8511 | 129.8036 | 0° |
| `5J1`–`8J1` fan | 106.1511 / 130.3511 / 154.5511 / 178.7511 | 80.2036 | 90° |
| `5J2`–`8J2` ARGB | 118.2511 / 142.4511 / 166.6511 / 190.8511 | 80.2036 | 180° |
| `J1` SATA | 108.7511 | 106.3536 | −90° |
| `J2` PC | 188.3511 | 92.6036 | 0° |
| `J3` temperature | 192.0011 | 117.4036 | 90° |
| `J4` USB-C | 198.6011 | 105.0036 | 90° |

- Both connector banks retain **24.2 mm** pitch and the right-angle contacts still mate outward, with their modeled tips **0.225 mm inboard** of the straight board edges. The 13 footprints in each PWM-only channel remain exact translations. Mechanical holes, `SW1`, ESP32 and the two-sided antenna keepout are unchanged. Check enclosure, mated plugs and strain relief before release.
- FAN2–4 now have straight, parallel `L1` and `C2` rows, both on **24.2 mm** pitch. Previously the third inductor in this group was **0.35 mm** off the row, and the two X steps were **24.20/23.85 mm**. All four `JP1` headers now form one row at **25.78 mm** pitch with a common orientation; the four back-side DNP `R15` lands form a separate **24.2 mm** row. Compared to the fixed FAN2 connector-relative template, 22 of 38 placements repeat across all four DC/PWM channels, up from 21. FAN3 differs only at `JP1` (its independent pitch) and `SJ1`; the tests enumerate the FAN1/FAN4 exceptions.

| Row | X (mm) | Y (mm) | Angle |
|---|---|---:|---:|
| `2L1`–`4L1` | 133.15 / 157.35 / 181.55 | 121.90 | −90° |
| `2C2`–`4C2` | 121.15 / 145.35 / 169.55 | 120.20 | 0° |
| `1JP1`–`4JP1` | 118.32 / 144.10 / 169.88 / 195.66 | 126.25 | 0° |
| `1R15`–`4R15` (back, DNP) | 120.15 / 144.35 / 168.55 / 192.75 | 135.60 | 180° |

- The tested four-position LC rows did not fit around fixed parts (including SATA, the ESP32 and the temperature port) with the existing clearances and pad-distance limits. **FAN1 is the visible exception**, not a fourth member of the lower rows: `1L1`/`1C2` remain at (128.0, 92.4)/(116.0, 92.0) mm with the same respective angles as FAN2–4. The straight pad-center distance from `C2.1` to the matching `J1.2` is **40.25 mm for FAN1** (unchanged) and **10.94 mm for FAN2–4** (previously **7.97–8.19 mm**). Routing must account for those output/return spans and the repositioned shunts.
- `U7` sits at X = **142.4511 mm**, the midpoint of the four PWM fan anchors, with `C11.1` **2.053 mm** from `U7.14`. Across FAN1–4, projected pad-center distances are **3.030–4.214 mm** (`Q1.8`–`L1.1`), **4.039–4.853 mm** (`D1.1`–`L1.1`), **3.401–3.558 mm** (`C7.2`–`D1.2`) and **3.056–4.774 mm** (`C7.1`–`Q1.1`). The existing six pad-pair gates remain **≤ 5 mm** in each channel. These are not trace lengths: route and verify the switch and driver loops, output/return paths and buffer decoupling next.
- The coarse planar audit measures a minimum **0.490 mm** same-side gap (`4D1`/`4Q1`), **0.520 mm** where a tall part is involved (`2L1`/`2SJ1`), **0.484 mm** to opposite-side through-hole pads (`4Q3`/`J4`), **0.562 mm** to the actual ESP32 antenna-zone boundary (`3Q3`), **1.360 mm** to a 12 mm straight mating strip (`2J2`/`3J1`) and **0.350 mm** non-overhang edge setback (`J3`/`Edge.Cuts`). The clearance floors are unchanged. The audit uses native courtyard boxes where present, otherwise imported outlines, explicit bounds for missing tall/legacy courtyards and pad envelopes for small exposed lands. It does not certify mating plug widths, bend radius, 3D/enclosure clearances or DFM. `FAN1`–`FAN8` are on the silkscreen; display both Fab layers to see the moved component references (including `R9`), and hide `Dwgs.User` for normal review.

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

Native KiCad **10.0.8** read this board, the previous fixed-connector draft (`c783366`), and the pre-rearrangement draft (`4429411`) without conversion. DRC produced identical fingerprints: four pre-existing `J4` hole-clearance errors, 199 library warnings and 27 padstack warnings. All three have 499 unrouted connections. The previous KiCad 10.0.0 CI run reported two annular-width errors at the unchanged `J4` shield pads instead; comparisons use the same KiCad version. The native position export matches all 242 saved poses, including exact connector agreement with the pre-rearrangement board. The CI `LC25-cli-checks` artifact includes `mixed-front.svg`, `mixed-back.svg`, `mixed-placement.json` and `mixed-drc.json`.

The standalone sheets are byte-identical to `4429411` and still have external `ARGB_DATA`/`+5V` or `ARGB_DATA_CH0x` and `U7` power inputs. Their native ERC diagnostics are unchanged: 210 warnings for the representative DC/PWM sheet, and 112 warnings plus two undriven power inputs for the PWM-only sheet. No root-level ERC/routing/fabrication approval is implied by native XML parity or these placement checks.
