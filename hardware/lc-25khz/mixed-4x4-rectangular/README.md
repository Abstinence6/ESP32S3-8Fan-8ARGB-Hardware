# LC25 4+4 — rounded rectangular M3 placement candidate

**Unrouted. Not for fabrication.** Unzip the whole folder and open `NotOnlyFans.kicad_pcb` with `NotOnlyFans.kicad_dru` and `models/` alongside it. The placement measurements below compare against the earlier rectangular board at `fd9c5dfee9f8fbda4391a88ed2e4fc98635c799f`. The 3D model update does not change placement or connectivity. The compact and ears variants are byte-identical. The compact schematics are isolated channel references, not a synchronized root PCB schematic. Do not update the PCB from them.

## Outline, mounts, and LC row

- **116.20 × 69.85 mm** bounding box, with four native tangent **R4 quarter-arcs** and four straight sides. No ears, notches, or bevels. X = **90.4011 / 206.6011**, Y = **70.0786 / 139.9286** mm mating planes are unchanged. KiCad reports **8102.817 mm²** outline area.
- Four **Ø3.20 mm netless NPTH** at (95.4011, 75.0786), (201.6011, 75.0786), (201.6011, 134.9286), and (95.4011, 134.9286) mm, respectively H1–H4. The **106.20 × 59.85 mm** pattern retains 5.00 mm offsets from the adjacent straight planes. Both faces retain the **Ø8 mm max washer/head bearing area** (Fab circles) and **Ø9 mm nominal keepout**. The custom rule prohibits copper pads without prohibiting the intended NPTHs. Each hole lies 1 mm inward of both R4 tangency lines: the closest point on the actual arc is a tangent endpoint, **√(5² + 1²) mm** from the hole center. Subtracting the conservative **4.531 mm** keepout envelope gives **≥0.568 mm to the arc**, versus **0.469 mm to the straight edge**. The closest component/tail to the rule is still H2–8J2 at **0.5265 mm**.
- The four **680 µH** inductors stay on F.Cu at **Y = 121.90 mm**, angle **−90°**, with **24.20 mm pitch** and X centers **108.95 / 133.15 / 157.35 / 181.55 mm**. The top output capacitors (Y = 120.20 mm) and JP1 shunts (Y = 126.25 mm) retain their rows. The six DC switch/driver pad spans are unchanged at **3.4821–4.8824 mm** and the capacitor-to-fan pad spans are still **10.9239–11.1358 mm** (straight distances, not routes).

## Component organization

- **Front, FAN1–4:** the four ARGB `R1` resistors now share **Y = 115.45 mm**, **24.20 mm pitch**, and **0°**, starting at X = **121.40 mm**. `TP2`/`TP3` sit on the centerline of the gap between the bulk capacitor and ESP32 at X = **135.5945 mm**. `3SJ1` stays offset because the repeated position would crowd the ESP32 antenna. The main BOOT switch `SW1`, nearby `D1`, and the bottom DC `C1` row retain their previous rectangular poses.
- **Front and back, FAN5–8:** the front `R1`/`SJ1` stacks sit on the projected centerlines of the ARGB ports. On the back, four nine-part cells repeat at the **24.35 mm** connector pitch, centered between each FAN/ARGB pair: X = **111.9761 / 136.3261 / 160.6761 / 185.0261 mm**. Each has `C1` above a centered `Q3`, five resistors in two rows, and `D3`/`D4` side by side at **Y = 93.40 mm**. All nine parts use **0°**. The shared `U7` and its supply decoupler stay put; their supply pads are **2.053 mm** apart.
- **Silkscreen:** each face has eight separately framed, matching `FANn` and `ARGBn` subzones. This is an artwork-only overlay; see the ink coverage and exceptions below.
- **Clearance:** coarse same-side, tall-body, and opposite-side tail minima are unchanged at **0.4950 / 0.5200 / 0.4975 mm**. All tall parts remain on F.Cu. The ESP32 pose and antenna rule area are unchanged; the projected keepout gaps remain **0.7557 mm** on top and **0.5620 mm** on bottom.

## Connector access: model plane, not pad row

All 20 connector poses are unchanged from the previous rectangular variant. The original footprints, mating directions, pad shapes, nets, and embedded models are retained. The fan and ARGB banks are mirrored across the board centerline: **24.35 mm** channel pitch, **12.175 mm** pitch between consecutive projected mating-envelope centers, ±0.23 mm compensation for the ARGB envelope relative to the footprint anchor. FAN1–4 exit the Y-max edge; FAN5–8 exit the Y-min edge.

| Interface | Exit edge | Nominal mating datum | Mating setback | Pad-center setbacks from edge |
|---|---|---|---:|---:|
| FAN / ARGB (all channels) | Lower / upper Y | Exposed bent contact tips; plastic support shoulder is 5.94 mm farther inboard | 0.10 mm | 10.00 mm |
| SATA `J1` | Left | Outer lip of the embedded housing, not the SMT row | 0.10 mm | 10.85 mm |
| PC `J2` | Right | Exposed contact tips (fan-header family) | 0.10 mm | 10.00 mm |
| Temperature `J3` | Right | JST housing mouth | 0.10 mm | 6.35 mm |
| USB-C `J4` | Right | USB receptacle shield mouth | 0.10 mm | 2.95–7.705 mm (named pads, including shield) |

No audited connector body or pad requires nominal PCB overhang. All individual **12 mm exterior approach probes** (projected width +1 mm per side) are outside the PCB; they miss existing components by ≥0.6725 mm and the mounting rules by ≥1.9082 mm. The adjacent fan/ARGB envelope gap is at least **1.665 mm nominal**; the expanded probes overlap by up to **0.335 mm**. These are connector-side model and projection measurements, **not** mated-plug, washer-tool, or enclosure qualification. A physical check with the chosen plug shells, latches, insertion depth, cable bend/strain relief and ring clearances is required, especially for simultaneous fan/ARGB plugs. The nominal 0.10 mm setback is not a production tolerance budget.

## Ink and assembly identification

- **86 front + 160 back = 246 exact references**, once per footprint on its own native silk face. Back ink is mirrored for fabrication and reads normally from the back. References include mechanics, test points, bridges and DNP footprints; Fab text does not count. Ref sizes are **0.85 mm** nominal / **0.80 mm** compact, with **0.15 mm** strokes. Borders are **0.20 mm**. `Ink` in `rectangular_silk.py` defines the sizes, obstacle clearance and minimum frame segment; changing those values requires rechecking the plots and DRC.
- **19 crowded back references** use compact callouts farther from their bodies; use [silk-reference-map.tsv](silk-reference-map.tsv) to match ink to the footprint anchors (absolute KiCad board coordinates, not mirrored display coordinates). These are `1Q1`, `2Q1`, `3Q1`, `2R2`–`4R2`, `1R9`–`4R9`, `1R10`–`4R10`, `1R11`–`4R11`, and `3U2`. All 19 are still exact ink labels, not Fab substitutes.
- **Front:** `FAN1`–`FAN4` / `ARGB1`–`ARGB4` frame the paired DC/PWM *ports*, not the separately placed inductor and capacitor row. `FAN1` sits just outside its rail to avoid the H4 washer reserve. `FAN5`–`FAN8` / `ARGB5`–`ARGB8` frame the PWM-only ports and their local front ARGB parts. Local open or partial outlines identify the ESP32, SATA input, USB-C, and temperature connector; they do not claim to enclose all associated circuits. `PC` and `BOOT` are local labels. The ESP32 bottom stroke and SATA outer stroke are intentionally omitted where they would pass through the reserved module and SATA housing, respectively.
- **Back:** eight separately numbered cells include the local rear electronics. Each has a separate FAN/ARGB divider near the pad rows. The CH3 top rail is raised and interrupted at the antenna reserve. `DNP: 1R15-4R15` identifies the native bypass DNPs; legacy optional/DNP markings and all assembly attributes remain unchanged. There are 20 front pin-1 indications (`A1` on USB-C) and 18 back indications (no J1/J4 back marker; the relevant pin pads are front only).
- **Native ink checks:** independent KiCad SVG geometry shows no mask overlap. The minimum new-ink gaps (front / back) are **0.222 / 0.222 mm** to mask openings, **0.271 / 0.229 mm** text-to-line, **0.408 / 0.369 mm** text-to-text, and **0.576 / 0.797 mm** to the plotted edge stroke. There are **149 printed rule segments**. All channel rails and dividers retain ink; local breaks keep ink off mask, existing strokes, labels, and shared reserves. A few portions near mating edges run underneath the projecting channel connector plastics on the bare PCB rather than crossing a pad or board edge.

## Rebuild and verification

```sh
python3 hardware/lc-25khz/build_mixed.py --rectangular
python3 hardware/lc-25khz/build_mixed.py --rectangular --check
python3 hardware/lc-25khz/check_mixed_placement.py --rectangular \
  hardware/lc-25khz/mixed-4x4-rectangular/NotOnlyFans.kicad_pcb
python3 -m unittest discover -s hardware/lc-25khz -v
```

**KiCad 10.0.8** native readback: the outline exports as four R4, 90° arcs tangent to four straight lines. The board has 246 footprints (50 moved) and 708 pads including mechanics, eight total NPTH (four M3, two SATA locators, two USB locators), and zero routing. All 242 existing position records match saved poses; all 704 prior IPC-D-356 records match the baselines after the placement transformation, including pin/net, pad size/local angle, drill/plating, access, and mask. Pad XY matches the saved placement within IPC quantization. The exact 135 named nets and both native channel XML parity checks are unchanged. Copper-pad keepout challenges were detected separately on both faces.

The silk update has **zero new or resolved DRC fingerprints** against the immediate pre-ink rounded PCB using KiCad 10.0.8 (type, severity, message and object UUIDs): **4 pre-existing J4 hole-clearance errors + 199 library warnings + 27 padstack warnings**, and **499 unrouted connections**. The native position and IPC-D-356 records match. Removing the overlay reverses to the pre-ink rounded board; both other variants remain byte-identical. No DRC waiver or fabrication release was made.

## 3D model coverage

All **218 fitted package footprints** in the nominal LC assembly have a linked, resolved STEP model. The update attaches models to 28 previously unlinked footprints and replaces the two stock-installation paths on `U7` and `C11`. All 197 inherited embedded model links and their payloads are unchanged (188 fitted, nine optional/DNP). The new links use `${KIPRJMOD}/models/`; a stock model library is not required. The generator hashes the vendored files and includes them when writing `--rectangular --out <folder>`.

| References | Value / package | Before | Vendored KiCad STEP |
|---|---|---|---|
| `1L1`–`4L1` | Coilcraft MSS1210-684KED, 680 µH / `NOF_LC:L_Coilcraft_MSS1210` | No model | `Inductor_SMD.3dshapes/L_Coilcraft_MSS1210-XXX.step`; +90° to align the terminal axis to the 9.50 mm pad pitch |
| `1C2`–`4C2` | Panasonic EEEFK1V470P, 47 µF / 35 V / `Capacitor_SMD:CP_Elec_6.3x5.8` | No model | `Capacitor_SMD.3dshapes/CP_Elec_6.3x5.8.step`; 180° to put the negative stripe at pad 2 (GND) |
| `1U2`–`4U2` | MCP1401T-E/OT / `Package_TO_SOT_SMD:SOT-23-5` | No model | `Package_TO_SOT_SMD.3dshapes/SOT-23-5.step`; 180° to align all five leads on B.Cu |
| `1C5`–`4C5` | 1 µF / 50 V X7R / `Capacitor_SMD:C_0805_2012Metric` | No model | `Capacitor_SMD.3dshapes/C_0805_2012Metric.step` |
| `1C6`–`4C6`, `C11` | 100 nF / 50 V / `Capacitor_SMD:C_0603_1608Metric` | No model on `1C6`–`4C6`; stock path on `C11` | `Capacitor_SMD.3dshapes/C_0603_1608Metric.step` |
| `1C7`–`4C7` | 10 µF / 25 V X7R / `Capacitor_SMD:C_1210_3225Metric` | No model | `Capacitor_SMD.3dshapes/C_1210_3225Metric.step` |
| `1R14`–`4R14` | 100 kΩ / `Resistor_SMD:R_0603_1608Metric` | No model | `Resistor_SMD.3dshapes/R_0603_1608Metric.step` |
| `U7` | SN74LVC07APWR / `Package_SO:TSSOP-14_4.4x5mm_P0.65mm` | Stock path | `Package_SO.3dshapes/TSSOP-14_4.4x5mm_P0.65mm.step` |

**Provenance and tolerances.** The eight files are byte-for-byte copies from the KiCad library contributors' [KiCad 9.0.2 STEP library](https://gitlab.com/kicad/libraries/kicad-packages3D/-/tree/52c1fa2ebb96a20df158c59a357b93343b5fa271). `models/LICENSE.md` carries the upstream CC BY-SA 4.0 terms and the exception for designs using the library; it does not grant new rights to inherited embedded files. These are stock package models, not vendor-certified part-number geometry. In particular, the MSS1210 STEP is a nominal 12.0 × 12.0 × 10.0 mm family shape; use the [Coilcraft MSS1210 drawing](https://www.coilcraft.com/getmedia/f1a1bc5f-bdff-42f8-9ca8-1a0fb1d5094f/MSS1210.pdf) and its 12.3 mm maximum body width/length for clearance. The capacitor STEP represents the [Panasonic part's](https://industrial.panasonic.com/ww/products/pt/aluminum-cap-smd/models/EEEFK1V470P) Ø6.3 × 5.8 mm case with a 6.6 mm square base. The SOT-23-5 and TSSOP-14 package identifications follow the [Microchip MCP1401/2](https://ww1.microchip.com/downloads/aemDocuments/documents/OTH/ProductDocuments/DataSheets/20002052D.pdf) and [TI SN74LVC07A](https://www.ti.com/lit/ds/symlink/sn74lvc07a.pdf) drawings. Heights of generic passives are model values; check the ordered part for enclosure fit. No hand-drawn placeholder remains in the rounded board's new attachments.

**Intentional exclusions.** `H1`–`H4` are NPTH mounts, `TP1`–`TP3` are exposed probe pads, and `1SJ1`–`8SJ1` are solder-only jumpers. `1R15`–`4R15` are native DNP LC bypass lands. `U2` and `1R13`–`8R13` are legacy text-marked optional/DNP references; their embedded models and board attributes remain unchanged. The fitted-assembly GLB omits these references. Native PNGs of the exact PCB can show the nine text-only DNP model bodies. The four `JP1` headers are included; removable shunts, plugs, cables, mounting hardware, and enclosure are not modeled.

**Fabrication holds:** finish routing and root schematic synchronization; resolve J4 drill/slot clearances and library/padstack/DFM issues; verify real connector/plug and enclosure geometry with tolerances and mounting hardware; qualify power, thermal, LC transient behavior, and antenna in the final assembly. No Gerbers or manufacturing approvals are included.

PCB SHA-256: `2b5999d5cbc6804648b31de06e31c5794948eefa190127f4744ce7bb37fcceaa`.
