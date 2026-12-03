# LC25 mixed 4+4 — extended M3 placement draft

**Unrouted. Not for fabrication.** This is a separate mechanical placement revision of the [compact 4+4 draft](../mixed-4x4/); the compact PCB, schematics, and pad/net CSV remain the authoritative electrical baseline. Do not update either PCB from the isolated channel sheets. Open [NotOnlyFans.kicad_pcb](NotOnlyFans.kicad_pcb) with [NotOnlyFans.kicad_dru](NotOnlyFans.kicad_dru) alongside it; the latter is required for the mounting-pad DRC rule.

## Board and mounting

| | Compact | Extended |
|---|---:|---:|
| Maximum X × Y | 100.20 × 69.85 mm | **116.20 × 69.85 mm** |
| Native outline area | 6990.97 mm² | 7412.57 mm² |
| NPTH | 2 × Ø1.20 SATA locators, 2 × Ø0.65 USB locators | Same four locators **plus 4 × Ø3.20 M3** |

Each end grows **8.00 mm at the corners only**. The two side cutbacks retain the compact mating-edge planes at X = 98.4011 and 198.6011 mm over Y = 85.5036–124.5036 mm. The long edges stay at their original Y positions and the connector poses and expressions are unchanged. The outer shoulders are tapered and the four exterior corners retain 2 mm chamfers. The right lower mount would have less than 0.50 mm to the projected `4J2` footprint envelope if each ear were about 0.06 mm shorter: the extended width is for mounting and access, not a wider rectangular enclosure.

The four unplated, netless holes form a **106.20 × 59.85 mm** pattern, each **5.00 mm** from both bounding sides (not measured from the bevel):

| Ref | X (mm) | Y (mm) |
|---|---:|---:|
| H1 | 95.4011 | 75.0786 |
| H2 | 201.6011 | 75.0786 |
| H3 | 201.6011 | 134.9286 |
| H4 | 95.4011 | 134.9286 |

Reserve **Ø8.0 mm max screw head/washer bearing diameter** and **Ø9.0 mm nominal centered clear access** on both faces. The 32-sided rule areas envelop the full Ø9.0 mm disk, with ≥0.469 mm to a cut edge and ≥0.559 mm to the nearest assembly envelope (`H3`/`4J2`). They prohibit tracks, vias, pours, and other footprints on F.Cu and B.Cu. The adjacent custom DRC rule additionally excludes copper pads without rejecting the intended NPTHs; it was challenged by moving SMD pads into the reserve on both sides in scratch copies. Fab-layer circles show the Ø8.0 bearing envelope, not the drill diameter. No screw length, standoff or tool height, panel, or enclosure fit is specified or qualified.

## Fixed mating geometry

See the [measured top-view plot](mating.svg). Each approach is a **12 mm straight individual probe** from the farther of the compact edge and the modeled mating tip, using the projected connector width **plus 1 mm per side**. No approach intersects new PCB material. The smallest approach-to-hardware-rule distance is **1.929 mm** (`4J2`); the minimum individual approach-to-neighbor envelope is **0.4245 mm**. Adjacent fan/ARGB probes **overlap by up to 0.64 mm** when both carry the full width allowance. This limits simultaneous plug housings: the nominal closest lateral gap is 1.36 mm, so opposing side protrusions must total less than that before tolerance, latch/finger access or assembly margin. Use the actual mated plug shells, latches, seating travel, and bend/strain relief envelopes for approval.

| Fixed interface | Modeled mating tip relative to its local PCB edge |
|---|---:|
| Top and bottom FAN / ARGB banks | 0.225 mm inboard |
| Left SATA `J1` | 0.400 mm beyond |
| Right PC `J2` and temperature `J3` | 0.350 mm inboard |
| Right USB-C `J4` | 0.250 mm beyond |

The side ports sit at the inner cutbacks, **8.00 mm behind the ears' bounding plane**. A flat panel at the outer envelope would not automatically mate; use an open face or locally recessed/cut-out panel once actual plug and enclosure geometry is available.

## Symmetry and limits

- The four top `JP1` shunts now use the **same 24.20 mm pitch** as the fans/ARGB, common Y = 126.25 mm and angle 0°. Their X values are 120.50, 144.70, 168.90 and 193.10 mm. All four back-side DNP `R15` lands moved 0.30 mm left as a row to clear the lower-right mounting reserve. These are the only eight changed existing footprint expressions; all tall parts remain on F.Cu, and the antenna rule area is unchanged.
- The retained **680 µH** inductors and capacitors for FAN2–4 remain in their straight 24.20 mm-pitch rows. Translating those poses to the FAN1 slot puts `1L1` at (108.95, 121.90) and `1C2` at (96.95, 120.20) mm; their conservative boxes overlap the fixed SATA `J1` box by **6.90 mm** and **3.70 mm**, respectively (minimum-axis penetration). Even shifting the regular C2-left/L1-right row off the SATA body at these Y positions would force the fourth inductor center to at least **198.35 mm X** before accounting for the right-side J3 interface; its body cannot fit behind the preserved right edge. The corner ears do not create a continuous alternate LC row without encroaching on fixed mating space. FAN1 therefore keeps its compact power-group placement; its straight `C2.1` to matching fan pad `J1.2` span remains **40.25 mm** versus **10.94 mm** for FAN2–4. These are not routing lengths.
- The six audited switch/driver pad pairs in all DC channels remain **≤4.9112 mm**. Coarse same-side, tall, opposite-side through-hole and antenna gaps remain **0.4900 / 0.5200 / 0.4836 / 0.5620 mm**, respectively. No layout geometry in these metrics is a replacement for real plug, enclosure, fabrication or power/thermal qualification.

## Rebuild and verification

```sh
python3 hardware/lc-25khz/build_mixed.py --extended
python3 hardware/lc-25khz/build_mixed.py --extended --check
python3 -m unittest discover -s hardware/lc-25khz -v
python3 hardware/lc-25khz/check_mixed_placement.py \
  hardware/lc-25khz/mixed-4x4-extended/NotOnlyFans.kicad_pcb \
  --mating-svg hardware/lc-25khz/mixed-4x4-extended/mating.svg
```

Native **KiCad 10.0.8** read back 246 footprints / 708 pads including mechanical, 8 total NPTH, and zero routing. All 20 external connector expressions match `4429411901e8864ba8cc36bc0995c3690533c582` byte for byte; native position CSV also matches all 242 existing saved poses. The 704 prior pad records are unchanged apart from the deliberate XY poses (independent native IPC-D-356 readback); the four new records are unplated N/C. All 135 named nets and the native XML comparisons against both compact channel sheets are unchanged. Native DRC matches both the compact `e71f5ac1f0d7cf37139280940ff429b3c8ea22c4` and frozen connector baselines by violation type, message, and object UUIDs: **four existing J4 hole-clearance errors, 199 library warnings, and 27 padstack warnings**. There are still **499 unrouted connections**; two internal GND ratsnest edges swap between equivalent ESP32 pad-41 sub-pads, with no endpoint or copper connectivity change. This is a no-regression comparison, not a DRC pass.

The 3D previews use the same render-only substitutions on both revisions: simple inductor blocks and the shared embedded `full_cap.step` for the four model-less electrolytics. No model substitution is in the delivered PCB; some small external-library 3D models remain unavailable in the CLI environment.

Candidate PCB SHA-256: `c7a0a54498f062c83127ea9767780e2921e3b4c68d268bb608f7e771d3cde074`.
