#!/usr/bin/env python3
"""Measure the 4+4 draft's coarse assembly gaps, not 3D/DFM qualification."""
import argparse
from collections import Counter, defaultdict
from itertools import combinations, product
import json
from math import cos, dist, hypot, radians, sin
from pathlib import Path
import re

from build_mixed import (BUFFER, CONNECTORS, DC_PWM, DECOUPLER, LC25, PWM_ONLY,
                         SOURCE_BOARD, children, field, footprint_pose, footprints,
                         require, source)

# Local XY envelopes from the embedded STEP bodies and import outlines; notably, the
# right-angle TSW contact tips project 9.9 mm from the drill row, not just to silk.
# These also guard tall packages for which KiCad has neither Fab nor courtyard.
BODIES = {
    "TSW_104_08_S_RA": (-0.32, -5.08, 9.90, 5.08),
    "TSW_104_08_S_RA_003_ARGB": (-5.2, -0.33, 5.66, 9.90),
    "NOF_JP_2P_254": (-2.55, -1.45, 2.55, 1.45),
    "ADAM_SATA_A5_PR_SMT": (-16, -0.90, 16, 10.75),
    "ESP32-S3-WROOM-1-N16R2": (0, -25.5, 18, 0),
    "GCT_USB4105_GF_A": (-4.47, -7.9, 4.47, 0.25),
    "JST_S3B_PH_K_S_RA_1X03": (-3.95, -1.35, 3.95, 6.25),
    "ESW_TL3301_J": (-3.3, -3, 3.3, 3),
    "EEE_FK_D_6X6": (-4.80, -3.6, 4.50, 3.6),
    "MMBT3904_SOT23": (-1.45, -0.65, 1.45, 0.65),
    "NOF_LVC2G14_DCK": (-1.1, -0.68, 1.1, 0.68),
}
TALL = ({ch + ref for ch in DC_PWM for ref in ("L1", "C2", "JP1")}
        | {ch + ref for ch in DC_PWM + PWM_ONLY for ref in ("J1", "J2")}
        | {"J1", "J2", "J3", "J4", "SW1", "U1", "C2"})


def numbers(expr):
    return tuple(map(float, expr.split(maxsplit=1)[1][:-1].split()))


def bounds(points):
    xs, ys = zip(*points)
    return min(xs), min(ys), max(xs), max(ys)


def corners(box):
    return product((box[0], box[2]), (box[1], box[3]))


def world(x, y, angle, u, v):
    c, s = cos(radians(angle)), sin(radians(angle))
    return x + c * u + s * v, y - s * u + c * v


def transform(box, x, y, angle):
    return bounds(world(x, y, angle, u, v) for u, v in corners(box))


def gap(a, b):
    dx, dy = max(b[0] - a[2], a[0] - b[2]), max(b[1] - a[3], a[1] - b[3])
    return hypot(max(dx, 0), max(dy, 0)) if dx > 0 or dy > 0 else max(dx, dy)


def envelope(ref, item):
    fx, fy, angle, side = footprint_pose(item)
    x, y, rotation_on_board = float(fx), float(fy), float(angle)
    outlines, pads, tails, centers = defaultdict(list), [], [], {}
    for kind, expr in children(item):
        if kind not in {"fp_line", "fp_rect", "fp_circle", "pad"}:
            continue
        fields = dict(children(expr))
        if kind == "pad":
            u, v, *a = numbers(fields["at"])
            w, h = numbers(fields["size"])
            rotation = (a[0] if a else 0) - rotation_on_board
            box = (-w/2, -h/2, w/2, h/2)
            pads.extend(corners(transform(box, u, v, rotation)))
            px, py = world(x, y, rotation_on_board, u, v)
            centers[field(expr, "pad")] = (px, py)
            if " thru_hole " in expr or " np_thru_hole " in expr:
                tails.append(transform(box, px, py, a[0] if a else 0))
            continue
        layer = field(fields["layer"], "layer")
        if kind == "fp_circle":
            u, v = numbers(fields["center"])
            width = dist((u, v), numbers(fields["end"]))
            outlines[layer].extend(((u - width, v - width), (u + width, v + width)))
        else:
            outlines[layer].extend(numbers(fields[f]) for f in ("start", "end"))
    package = field(item, "footprint").rsplit(":", 1)[-1]
    if native := outlines[side + ".CrtYd"]:
        method, local = "courtyard", bounds(native)
    else:
        require(ref not in TALL or package in BODIES, f"Missing tall-package body bound: {ref} ({package})")
        if package in BODIES:
            method, body = "explicit_body_and_pads", list(corners(BODIES[package]))
        else:
            method, body = "outline_and_pads", (outlines[side + ".Fab"] or outlines["User.1"]
                                               or outlines["User.13"] or outlines[side + ".SilkS"])
            if not body:
                method = "small_pad_envelope"
                require(package.startswith(("SJ_RECT_", "NOF_TP_", "RSE0010A")),
                        f"No courtyard or body envelope for {ref} ({package})")
        local = bounds(body + pads)
    return side, transform(local, x, y, rotation_on_board), tails, method, centers


def shortest(records):
    value, a, b = min(records)
    return {"mm": round(value, 4), "pair": [a, b]}


def board_edge_gaps(board, geometry, reviewed):
    # This board has a convex straight-sided outline. Use the inward distance
    # to each edge line, including the four bevels, not just the bounding box.
    edges = []
    for kind, expr in children(board):
        if '(layer "Edge.Cuts")' not in expr:
            continue
        require(kind == "gr_line", "Expected straight Edge.Cuts")
        fields = dict(children(expr))
        edges.append((numbers(fields["start"]), numbers(fields["end"])))
    vertices = {p for edge in edges for p in edge}
    require(len(edges) == len(vertices) == 8, "Expected the LC25 octagonal outline")
    cx, cy = (sum(axis) / len(axis) for axis in zip(*vertices))
    gaps = []
    for (x, y), (u, v) in edges:
        dx, dy = u - x, v - y
        sign = 1 if dx * (cy - y) - dy * (cx - x) > 0 else -1
        side_distance = lambda px, py: sign * (dx * (py - y) - dy * (px - x)) / hypot(dx, dy)
        require(all(side_distance(*p) >= -1e-9 for p in vertices), "Nonconvex Edge.Cuts")
        gaps.extend((min(side_distance(*p) for p in corners(geometry[ref][1])), ref, "Edge.Cuts")
                    for ref in reviewed)
    return gaps


def measure(board):
    fps = footprints(board)
    original = footprints(source(SOURCE_BOARD))
    require(CONNECTORS <= fps.keys(), f"Missing connectors: {sorted(CONNECTORS - fps.keys())}")
    for ref in sorted(CONNECTORS):
        expected, actual = footprint_pose(original[ref]), footprint_pose(fps[ref])
        layer = dict(children(fps[ref]))["layer"]
        require(actual == expected and layer == f'(layer "{expected[3]}.Cu")',
                f"Connector {ref} pose {(actual[:3], layer)} differs from original {expected}")
    require(TALL <= fps.keys(), "Missing tall components")
    geometry = {ref: envelope(ref, item) for ref, item in fps.items()}
    require(all(geometry[ref][0] == 'F' for ref in TALL), "Tall parts must face physical TOP/F.Cu")
    reviewed = {ref for ref in fps if ref[0].isdigit()} | {BUFFER, DECOUPLER, "J3"}
    pairs, tall_pairs, tail_pairs = [], [], []
    for a, b in combinations(sorted(fps), 2):
        if not {a, b} & reviewed:
            continue
        sa, box_a, tail_a, _, _ = geometry[a]
        sb, box_b, tail_b, _, _ = geometry[b]
        if sa == sb:
            record = (gap(box_a, box_b), a, b)
            pairs.append(record)
            if {a, b} & TALL:
                tall_pairs.append(record)
        else:
            tail_pairs.extend((gap(tail, box_b), a, b) for tail in tail_a)
            tail_pairs.extend((gap(box_a, tail), a, b) for tail in tail_b)

    (area,) = (expr for kind, expr in children(fps["U1"]) if kind == "zone")
    antenna = bounds(tuple(map(float, coords.split())) for coords in re.findall(r'\(xy ([^)]+)\)', area))
    antenna_gaps = [(gap(box, antenna), ref, "U1 antenna") for ref, (_, box, _, _, _) in geometry.items()
                    if ref != "U1"]
    # The unchanged edge-interface angles define the cable directions. Reserve a straight
    # 12 mm strip from each outside-most mating tip; this is not a bend-radius test.
    extension = 12
    entries = ([(ch + "J1", "x+") for ch in DC_PWM + PWM_ONLY]
               + [(ch + "J2", "y+") for ch in DC_PWM + PWM_ONLY]
               + [("J1", "y+"), ("J2", "x+"), ("J3", "y+"), ("J4", "y+")])
    cables = []
    for ref, axis in entries:
        # For USB-C the local +Y mating plane is the board edge, almost flush
        # with the shell; for other interfaces use the projected model tips.
        family = field(fps[ref], "footprint").rsplit(":", 1)[-1]
        x1, y1, x2, y2 = BODIES[family]
        strip = (x2, y1, x2 + extension, y2) if axis == "x+" else (x1, y2, x2, y2 + extension)
        x, y, a, _ = footprint_pose(fps[ref])
        cable = transform(strip, *map(float, (x, y, a)))
        cables.extend((gap(cable, box), ref, other) for other, (side, box, _, _, _) in geometry.items()
                      if other != ref and side == "F")
    centroids = {ref: row[4] for ref, row in geometry.items()}
    fan_headers = {ch + ref for ch in DC_PWM + PWM_ONLY for ref in ("J1", "J2")}
    outline_gaps = board_edge_gaps(board, geometry, reviewed - fan_headers)
    metrics = {"placement": shortest(pairs), "tall": shortest(tall_pairs),
               "opposite_side_through_hole": shortest(tail_pairs), "antenna": shortest(antenna_gaps),
               "entry": shortest(cables), "edge_setback": shortest(outline_gaps)}
    stats = {"fixed_connectors": sorted(CONNECTORS), "clearance_mm": metrics,
             "envelopes": dict(sorted(Counter(r[3] for r in geometry.values()).items())),
             "antenna_box_mm": antenna, "tall_top": sorted(TALL),
             "decoupler_supply_pad_mm": round(dist(centroids[DECOUPLER]["1"], centroids[BUFFER]["14"]), 4),
             "switch_pad_center_mm": {ch: {f"{a}.{p} to {b}.{q}": round(dist(centroids[ch+a][p], centroids[ch+b][q]), 4)
                                           for a, p, b, q in (("Q1", "8", "L1", "1"), ("D1", "1", "L1", "1"),
                                                              ("C7", "2", "D1", "2"), ("C7", "1", "Q1", "1"),
                                                              ("C2", "1", "L1", "2"), ("U2", "5", "R4", "2"))}
                                      for ch in DC_PWM}}
    return stats


def verify_clearance(stats):
    for name, floor in {"placement": 0.45, "tall": 0.50, "opposite_side_through_hole": 0.45,
                        "antenna": 0.50, "entry": 0.50, "edge_setback": 0.30}.items():
        metric = stats["clearance_mm"][name]
        require(metric["mm"] >= floor, f"{name} needs {floor} mm: {metric}")
    require(stats["decoupler_supply_pad_mm"] <= 3, "C11 must remain local to the U7 supply pin")
    require(all(d <= 5 for pads in stats["switch_pad_center_mm"].values() for d in pads.values()),
            "A DC loop/driver pad pair exceeds the 5 mm placement budget")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pcb", nargs="?", type=Path, default=LC25 / "mixed-4x4" / SOURCE_BOARD)
    args = parser.parse_args()
    stats = measure(args.pcb.read_text())
    print(json.dumps(stats, indent=2))
    verify_clearance(stats)


if __name__ == "__main__":
    main()
