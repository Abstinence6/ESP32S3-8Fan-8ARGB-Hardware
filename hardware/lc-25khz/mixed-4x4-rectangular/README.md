# LC25 4+4 — rounded rectangular M3 placement candidate

**Unrouted. Not for fabrication.** Open `NotOnlyFans.kicad_pcb` with `NotOnlyFans.kicad_dru` alongside it. This PCB-only update is measured against the previous rectangular board at `fd9c5dfee9f8fbda4391a88ed2e4fc98635c799f`. The compact and ears variants are byte-identical. The compact schematics are isolated channel references, not a synchronized root PCB schematic. Do not update the PCB from them.

## Outline, mounts, and LC row

- **116.20 × 69.85 mm** bounding box, with four native tangent **R4 quarter-arcs** and four straight sides. No ears, notches, or bevels. X = **90.4011 / 206.6011**, Y = **70.0786 / 139.9286** mm mating planes are unchanged. KiCad reports **8102.817 mm²** outline area.
- Four **Ø3.20 mm netless NPTH** at (95.4011, 75.0786), (201.6011, 75.0786), (201.6011, 134.9286), and (95.4011, 134.9286) mm, respectively H1–H4. The **106.20 × 59.85 mm** pattern retains 5.00 mm offsets from the adjacent straight planes. Both faces retain the **Ø8 mm max washer/head bearing area** (Fab circles) and **Ø9 mm nominal keepout**. The custom rule prohibits copper pads without prohibiting the intended NPTHs. Each hole lies 1 mm inward of both R4 tangency lines: the closest point on the actual arc is a tangent endpoint, **√(5² + 1²) mm** from the hole center. Subtracting the conservative **4.531 mm** keepout envelope gives **≥0.568 mm to the arc**, versus **0.469 mm to the straight edge**. The closest component/tail to the rule is still H2–8J2 at **0.5265 mm**.
- The four **680 µH** inductors stay on F.Cu at **Y = 121.90 mm**, angle **−90°**, with **24.20 mm pitch** and X centers **108.95 / 133.15 / 157.35 / 181.55 mm**. The top output capacitors (Y = 120.20 mm) and JP1 shunts (Y = 126.25 mm) retain their rows. The six DC switch/driver pad spans are unchanged at **3.4821–4.8824 mm** and the capacitor-to-fan pad spans are still **10.9239–11.1358 mm** (straight distances, not routes).

## Component organization

- **Front, FAN1–4:** the four ARGB `R1` resistors now share **Y = 115.45 mm**, **24.20 mm pitch**, and **0°**, starting at X = **121.40 mm**. `TP2`/`TP3` sit on the centerline of the gap between the bulk capacitor and ESP32 at X = **135.5945 mm**. `3SJ1` stays offset because the repeated position would crowd the ESP32 antenna. The main BOOT switch `SW1`, nearby `D1`, and the bottom DC `C1` row retain their previous rectangular poses.
- **Front and back, FAN5–8:** the front `R1`/`SJ1` stacks sit on the projected centerlines of the ARGB ports. On the back, four nine-part cells repeat at the **24.35 mm** connector pitch, centered between each FAN/ARGB pair: X = **111.9761 / 136.3261 / 160.6761 / 185.0261 mm**. Each has `C1` above a centered `Q3`, five resistors in two rows, and `D3`/`D4` side by side at **Y = 93.40 mm**. All nine parts use **0°**. The shared `U7` and its supply decoupler stay put; their supply pads are **2.053 mm** apart.
- **Silkscreen:** the top FAN labels track the matching headers or the gap between the paired ports. The mirrored bottom labels are centered on the DC fan header axes and the PWM-only cell axes. Footprint geometry and pad stacks were not edited.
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

## Rebuild and verification

```sh
python3 hardware/lc-25khz/build_mixed.py --rectangular
python3 hardware/lc-25khz/build_mixed.py --rectangular --check
python3 hardware/lc-25khz/check_mixed_placement.py --rectangular \
  hardware/lc-25khz/mixed-4x4-rectangular/NotOnlyFans.kicad_pcb
python3 -m unittest discover -s hardware/lc-25khz -v
```

**KiCad 10.0.8** native readback: the outline exports as four R4, 90° arcs tangent to four straight lines. The board has 246 footprints (50 moved) and 708 pads including mechanics, eight total NPTH (four M3, two SATA locators, two USB locators), and zero routing. All 242 existing position records match saved poses; all 704 prior IPC-D-356 records match the baselines after the placement transformation, including pin/net, pad size/local angle, drill/plating, access, and mask. Pad XY matches the saved placement within IPC quantization. The exact 135 named nets and both native channel XML parity checks are unchanged. Copper-pad keepout challenges were detected separately on both faces.

The candidate, previous rectangular, compact and ears have identical native DRC fingerprints (type, severity, message and object UUIDs): **4 pre-existing J4 hole-clearance errors + 199 library warnings + 27 padstack warnings**. All still have **499 unrouted connections**. No DRC waiver or fabrication release was made.

The review bundle contains native front / mirrored-back plots and actual KiCad 3D images. The top and oblique images use render-only approximate inductor blocks and existing same-size `full_cap.step` instances for the four missing capacitor models. The bottom image was rendered from the actual candidate. Some external small-part models are unavailable in the render environment. No surrogates are in the delivered PCB. Plugs, cables, mounting hardware, and enclosure are not modeled.

**Fabrication holds:** finish routing and root schematic synchronization; resolve J4 drill/slot clearances and library/padstack/DFM issues; verify real connector/plug and enclosure geometry with tolerances and mounting hardware; qualify power, thermal, LC transient behavior, and antenna in the final assembly. No Gerbers or manufacturing approvals are included.

PCB SHA-256: `18171e200a4af396b2cc23fad1ef0160511924120b5e009721d819b1225d1c12`.
