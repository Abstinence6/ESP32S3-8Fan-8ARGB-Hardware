# LC25 4+4 — rectangular M3 placement candidate

**Unrouted. Not for fabrication.** Open `NotOnlyFans.kicad_pcb` with `NotOnlyFans.kicad_dru` alongside it. This PCB-only variant is derived from `10e9a550b43531aeef8d020902eb945f8f42babf`; it does not replace the compact or ears variant, whose fixed connector regressions still apply. The compact schematics are isolated channel references, not a synchronized root PCB schematic. Do not update the PCB from them.

## Outline, mounts, and LC row

- **116.20 × 69.85 mm**; four straight edges, no notches, cutbacks, or bevels. Edge planes: X = **90.4011 / 206.6011**, Y = **70.0786 / 139.9286** mm. Native outline area: **8116.57 mm²**.
- Four **Ø3.20 mm netless NPTH** at (95.4011, 75.0786), (201.6011, 75.0786), (201.6011, 134.9286), and (95.4011, 134.9286) mm, respectively H1–H4. The **106.20 × 59.85 mm** pattern retains 5.00 mm offsets from each adjacent edge. Both faces reserve a **Ø8 mm max washer/head bearing area** (Fab circles) and a **Ø9 mm nominal keepout** for tracks, vias, copper pours, and other footprints. The custom rule prohibits copper pads without prohibiting the intended NPTHs. Conservative rule-envelope minima: 0.469 mm to the edge and 0.5265 mm to the nearest component/tail envelope (H2–8J2).
- The four **680 µH** inductors are on F.Cu at **Y = 121.90 mm**, common angle **−90°** and exact **24.20 mm pitch**. Their X centers are **108.95 / 133.15 / 157.35 / 181.55 mm**. All four top output capacitors share Y = 120.20 mm, angle 0° and the same pitch; the top JP1 shunts share Y = 126.25 mm and the same pitch. The DC cells reuse the FAN2 pattern except `1R1` for fit and `3SJ1` to clear the antenna; the bottom `C1` row shifts 0.40 mm right as a group to clear the new header tails. `SW1` and `D1` move by 0.25 mm and 0.20 mm respectively for clearance.
- The six audited DC switch/driver pad spans are identical across channels, **3.4821–4.8824 mm**. The matching capacitor-to-fan pad spans are **10.9239–11.1358 mm** (straight distances, not routes). Coarse same-side, tall-body, and opposite-side tail gaps are **0.4950 / 0.5200 / 0.4975 mm**. The ESP32 module pose and bilateral antenna rule area are unchanged; minimum projected keepout gaps are **0.7557 mm** on top and **0.5620 mm** on bottom. Tall components remain on top.

## Connector access: model plane, not pad row

The 20 connector poses are specific to this variant. The original footprints, mating directions, pad shapes, nets, and embedded models are retained. The fan and ARGB banks are mirrored across the board centerline: **24.35 mm** channel pitch, **12.175 mm** pitch between consecutive projected mating-envelope centers, ±0.23 mm compensation for the ARGB envelope relative to the footprint anchor. FAN1–4 exit the Y-max edge; FAN5–8 exit the Y-min edge.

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

**KiCad 10.0.8** native readback: 246 footprints and 708 pads including mechanics, eight total NPTH (four M3, two SATA locators, two USB locators), zero routing. All 242 existing position records match saved poses; all 704 prior IPC-D-356 records match the baselines after the placement transformation, including pin/net, pad size/local angle, drill/plating, access, and mask. Pad XY matches the saved placement within IPC quantization. The exact 135 named nets and both native channel XML parity checks are unchanged. Copper-pad keepout challenges were detected separately on both faces.

The candidate, compact and ears have identical native DRC fingerprints (type, severity, message and object UUIDs): **4 pre-existing J4 hole-clearance errors + 199 library warnings + 27 padstack warnings**. All still have **499 unrouted connections**; the new placement changes some suggested same-net ratsnest links, not pad-to-net membership. No DRC waiver or fabrication release was made.

The review bundle contains native front / mirrored-back plots and actual KiCad 3D images. The top and oblique images use render-only approximate inductor blocks and existing same-size `full_cap.step` instances for the four missing capacitor models. The bottom image was rendered from the actual candidate. Some external small-part models are unavailable in the render environment. No surrogates are in the delivered PCB. Plugs, cables, mounting hardware, and enclosure are not modeled.

**Fabrication holds:** finish routing and root schematic synchronization; resolve J4 drill/slot clearances and library/padstack/DFM issues; verify real connector/plug and enclosure geometry with tolerances and mounting hardware; qualify power, thermal, LC transient behavior, and antenna in the final assembly. No Gerbers or manufacturing approvals are included.

PCB SHA-256: `29a12a74c8f0ee8c9101be3c70e81db0c06daa7b87378eaf39fdfa6cc6faf9e2`.
