#!/usr/bin/env python3
"""Measure the 4+4 draft's coarse assembly gaps, not 3D/DFM qualification."""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal
from itertools import combinations, pairwise, product
import json
from math import cos, dist, hypot, radians, sin, sqrt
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
MOUNTS = {f"H{i}" for i in range(1, 5)}
ENTRY_AXES = ({ch + ref: axis for ch in DC_PWM + PWM_ONLY for ref, axis in (("J1", "x+"), ("J2", "y+"))}
              | {"J1": "y+", "J2": "x+", "J3": "y+", "J4": "y+"})
# Angle and outward board normal, independent of the pad/drill locations.
RECTANGULAR_PORTS = ({ch + ref: entry for channels, ports in (
    (DC_PWM, ((-90, 1, 1), (0, 1, 1))), (PWM_ONLY, ((90, 1, -1), (180, 1, -1))))
    for ch in channels for ref, entry in zip(('J1', 'J2'), ports)}
    | {'J1': (-90, 0, -1), 'J2': (0, 0, 1), 'J3': (90, 0, 1), 'J4': (90, 0, 1)})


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


def edge_segments(board):
    edges = []
    for kind, expr in children(board):
        if '(layer "Edge.Cuts")' not in expr:
            continue
        require(kind == "gr_line", "Expected straight Edge.Cuts")
        fields = dict(children(expr))
        edges.append((numbers(fields["start"]), numbers(fields["end"])))
    return edges


def rounded_outline(board):
    """Validate the contour; allow coordinate rounding of the arc midpoint."""
    shapes = [(kind, dict(children(expr))) for kind, expr in children(board)
              if '(layer "Edge.Cuts")' in expr]
    require([kind for kind, _ in shapes] == ['gr_line', 'gr_arc'] * 4,
            'Expected a closed 8-piece outline (four straight edges and four arcs)')
    edges = [(numbers(f['start']), numbers(f['end'])) for _, f in shapes]
    require(all(b == c for (_, b), (c, _) in pairwise(edges + edges[:1])), 'Expected a closed 8-piece outline')
    x1, y1, x2, y2 = box = (90.4011, 70.0786, 206.6011, 139.9286)
    for i, ((x, y), sx, sy) in enumerate((((x2, y1), -1, 1), ((x2, y2), -1, -1),
                                         ((x1, y2), 1, -1), ((x1, y1), 1, 1))):
        a, b = (x+4*sx, y), (x, y+4*sy)
        if i % 2:
            a, b = b, a
        mid = numbers(shapes[2*i+1][1]['mid'])
        expected_mid = (x+sx*(4-4/sqrt(2)), y+sy*(4-4/sqrt(2)))
        require(dist(edges[2*i+1][0], a) < 1e-9 and dist(edges[2*i+1][1], b) < 1e-9 and
                dist(mid, expected_mid) < 0.0000003, 'Expected tangent R4 quarter-arcs at the four board corners')
    return box, edges[1::2]


def rounded_setback(point, box):
    """Signed distance inward to the real tangent R4 contour, not its bounding box."""
    qx, qy = (abs(p-(lo+hi)/2)-((hi-lo)/2-4) for p, lo, hi in zip(point, box[:2], box[2:]))
    return 4 - hypot(max(qx, 0), max(qy, 0)) - min(max(qx, qy), 0) - 0.000001


def board_edge_gaps(board, geometry, reviewed):
    # The compact LC25 is convex: test the four bevels, not just the bounding box.
    edges = edge_segments(board)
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


def edge_distance(point, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = max(0, min(1, ((point[0]-a[0])*dx + (point[1]-a[1])*dy) / (dx*dx + dy*dy)))
    return dist(point, (a[0]+t*dx, a[1]+t*dy))


def inside(point, edges):
    x, y = point
    return sum((v > y) != (z > y) and x < u + (y-v)*(w-u)/(z-v)
               for (u, v), (w, z) in edges) % 2 == 1


def intersects_box(a, b, box):
    """Clip a line segment to an axis-aligned rectangle."""
    lo, hi = 0, 1
    for x, y, left, right in zip(a, b, box[:2], box[2:]):
        if x == y:
            if not left <= x <= right:
                return False
            continue
        u, v = sorted(((left-x)/(y-x), (right-x)/(y-x)))
        lo, hi = max(lo, u), min(hi, v)
    return lo <= hi


def extended_edge_gaps(edges, geometry, reviewed):
    for ref in reviewed:
        _, box, *_ = geometry[ref]
        points = list(corners(box))
        if any(intersects_box(a, b, box) for a, b in edges) or not all(inside(p, edges) for p in points):
            yield -1, ref, "Edge.Cuts"
            continue
        yield min(min(edge_distance(p, a, b) for p in points) for a, b in edges), ref, "Edge.Cuts"
        yield min(gap((*a, *a), box) for a, _ in edges), ref, "Edge.Cuts"


def entry_strip(ref, item, *, edge=None, side_margin=0):
    family = field(item, "footprint").rsplit(":", 1)[-1]
    x1, y1, x2, y2 = BODIES[family]
    axis = ENTRY_AXES[ref]
    x, y, a, _ = footprint_pose(item)
    origin = (float(x), float(y), float(a))
    entry = (x2, y1 - side_margin, x2 + 12, y2 + side_margin) if axis == "x+" else (
             x1 - side_margin, y2, x2 + side_margin, y2 + 12)
    box = list(transform(entry, *origin))
    if edge is None:
        return box
    u, v = (x2, (y1+y2)/2) if axis == "x+" else ((x1+x2)/2, y2)
    tip = world(*origin, u, v)
    further = world(*origin, u + 12*(axis == 'x+'), v + 12*(axis == 'y+'))
    direction = max(range(2), key=lambda i: abs(further[i] - tip[i]))
    outward = 1 if further[direction] > tip[direction] else -1
    plane = edge[direction + (2 if outward > 0 else 0)]
    inset = outward * (plane - tip[direction])
    # Reserve 12 mm past the farther of the legacy edge or the actual mating tip.
    start = max(plane, tip[direction]) if outward > 0 else min(plane, tip[direction])
    near = direction if outward > 0 else direction+2
    far = direction+2 if outward > 0 else direction
    box[near], box[far] = start + outward*1e-7, start + outward*12
    return box, round(inset, 4)


def mount_geometry(board, fps, geometry, *, rectangular=False):
    if rectangular:
        box, arcs = rounded_outline(board)
        # The previously audited access strip starts outside a straight plane.
        return mount_clearance(board, fps, geometry, box, arcs=arcs)
    edges = edge_segments(board)
    require(len(edges) == 16 and all(b == c for (_, b), (c, _) in pairwise(edges + edges[:1])),
            'Expected one closed 16-edge outline')
    for i, (a, b) in enumerate(edges):
        require(a != b, 'Zero-length Edge.Cuts')
        for c, d in edges[i+2:len(edges)-(i == 0)]:
            cross = lambda p, q, r: (q[0]-p[0])*(r[1]-p[1]) - (q[1]-p[1])*(r[0]-p[0])
            require(gap(bounds((a, b)), bounds((c, d))) > 1e-8 or
                    cross(a, b, c)*cross(a, b, d) > 0 or cross(c, d, a)*cross(c, d, b) > 0,
                    'Self-intersecting Edge.Cuts')
    return mount_clearance(board, fps, geometry, bounds(a for a, _ in edges), edges=edges)


def mount_clearance(board, fps, geometry, board_box, *, edges=(), arcs=()):
    rectangular = bool(arcs)
    x1, y1, x2, y2 = board_box
    rule_areas = [dict(children(expr)) for kind, expr in children(board) if kind == "zone"]
    require(len(rule_areas) == 4, "Expected four mounting rule areas and no copper zones")
    locations, setbacks, arc_setbacks, body_gaps = {}, [], [], []
    for ref in sorted(MOUNTS):
        x, y = map(float, footprint_pose(fps[ref])[:2])
        locations[ref] = (x, y)
        pad, = (expr for kind, expr in children(fps[ref]) if kind == 'pad')
        fields = dict(children(pad))
        require(pad.startswith('(pad "" np_thru_hole circle ') and 'net' not in fields and
                numbers(fields['at']) == (0, 0) and numbers(fields['size']) == (3.2, 3.2) and
                numbers(fields['drill']) == (3.2,), f'{ref} must be an unconnected centered Ø3.2 NPTH')
        matches = [rule for rule in rule_areas if rule.get('name') == f'(name "{ref} M3 hardware clearance")']
        require(len(matches) == 1, f'Missing {ref} mounting rule')
        rule = matches[0]
        require(rule.get('layers') == '(layers "F.Cu" "B.Cu")' and
                dict(children(rule.get('keepout', ''))) == {item: f'({item} not_allowed)' for item in
                     ('tracks', 'vias', 'copperpour', 'footprints')} | {'pads': '(pads allowed)'},
                f'Invalid two-sided mounting rule for {ref}')
        points = [numbers(expr) for kind, expr in children(dict(children(rule['polygon']))['pts']) if kind == 'xy']
        sides = list(pairwise(points + points[:1]))
        require(len(points) == 32 and inside((x, y), sides) and
                min(edge_distance((x, y), a, b) for a, b in sides) >= 4.5 and
                max(dist((x, y), p) for p in points) <= 4.531, f'Wrong mounting-rule size for {ref}')
        if rectangular:
            require(x1+4 <= x <= x2-4 and y1+4 <= y <= y2-4, f'{ref} must be inside the inset rectangle')
            # In the inset rectangle the hole lies on the inward side of both
            # radii of each quarter-arc, so the nearest arc point is an endpoint.
            arc_setbacks.append(min(dist((x, y), p) for arc in arcs for p in arc) - 4.531 - 0.000001)
            setbacks.append(rounded_setback((x, y), board_box) - 4.531)
        else:
            require(inside((x, y), edges), f'{ref} must be inside the board outline')
            setbacks.append(min(edge_distance((x, y), a, b) for a, b in edges) - 4.531)
        for other, (_, box, tails, _, _) in geometry.items():
            body_gaps.extend((gap((x, y, x, y), extent) - 4.531, ref, other) for extent in [box, *tails])
    expected = {(round(x, 4), round(y, 4)) for x, y in product((x1+5, x2-5), (y1+5, y2-5))}
    require(set(locations.values()) == expected, 'M3 holes need identical 5 mm corner offsets')
    require(min(setbacks) >= 0.45, 'M3 rule area too close to the board outline')
    closest = shortest(body_gaps)
    require(closest['mm'] >= 0.50, f'M3 rule area too close to a footprint or tail: {closest}')

    entry_edge = (x1, y1, x2, y2) if rectangular else bounds(a for a, b in edge_segments(source(SOURCE_BOARD)))
    entries = {}
    for ref in sorted(CONNECTORS):
        strip, inset = entry_strip(ref, fps[ref], edge=entry_edge, side_margin=1)
        if not rectangular:
            require(not any(intersects_box(a, b, strip) for a, b in edges) and
                    not any(inside(p, edges) for p in corners(strip)), f'Board outline intrudes into {ref} entry')
        mount_gap = min(gap((*p, *p), strip) - 4.531 for p in locations.values())
        neighbor = min((gap(strip, box), other) for other, (side, box, *_) in geometry.items()
                       if other != ref and side == 'F')
        require(mount_gap >= 0.5 and neighbor[0] >= 0.25, f'Mating access blocked near {ref}')
        entries[ref] = {'strip_mm': [round(x, 4) for x in strip], 'tip_inset_mm': inset,
                        'board_intrusion_mm': 0, 'rule_gap_mm': round(mount_gap, 4),
                        'neighbor_gap_mm': round(neighbor[0], 4), 'neighbor_ref': neighbor[1]}
        if rectangular:
            angle, axis, outward = RECTANGULAR_PORTS[ref]
            _, _, actual, side = footprint_pose(fps[ref])
            require((actual-angle+360) % 360 == 0 and side == 'F', f'{ref} must face its exterior edge')
            require(0.05 <= inset <= 0.20, f'{ref} mating-plane inset outside 0.05–0.20 mm: {inset}')
            edge = entry_edge[axis + (2 if outward > 0 else 0)]
            cross_axis = 1-axis
            require(entry_edge[cross_axis]+4 <= strip[cross_axis] <= strip[cross_axis+2] <=
                    entry_edge[cross_axis+2]-4, f'{ref} entry must use the straight mating edge')
            _, box, tails, _, pads = geometry[ref]
            setback = min(rounded_setback(p, board_box) for extent in (box, *tails) for p in corners(extent))
            require(setback >= 0.05, f'{ref} body or pads overhang the edge: {setback}')
            pin_setbacks = [outward*(edge-point[axis]) for pin, point in pads.items() if pin]
            entries[ref].update(edge_plane_mm=edge, body_setback_mm=round(setback, 4),
                                numbered_pad_setback_mm=[round(p, 4) for p in (min(pin_setbacks), max(pin_setbacks))])
    # These are individual clearance probes, not guaranteed simultaneous plug rears.
    simultaneous = shortest((gap(a['strip_mm'], b['strip_mm']), r, s)
                            for (r, a), (s, b) in combinations(entries.items(), 2))
    return {'size_mm': [round(x2-x1, 4), round(y2-y1, 4)], 'corner_offset_mm': 5,
            **({'corner_radius_mm': 4, 'rule_arc_min_mm': round(min(arc_setbacks), 3)} if rectangular else {}),
            'mount_span_mm': [round(x2-x1-10, 4), round(y2-y1-10, 4)], 'centers_mm': locations,
            'hardware_diameter_mm': 8, 'rule_radius_mm': 4.5, 'rule_edge_min_mm': round(min(setbacks), 4),
            'rule_body_gap': closest, 'individual_strip_gap': simultaneous, 'entry_by_ref': entries}


def measure(board, *, rectangular=False):
    fps = footprints(board)
    extended = bool(MOUNTS & fps.keys())
    require(not (extended or rectangular) or MOUNTS <= fps.keys(), 'Missing corner mounting holes')
    require(CONNECTORS <= fps.keys(), f"Missing connectors: {sorted(CONNECTORS - fps.keys())}")
    if not rectangular:
        original = footprints(source(SOURCE_BOARD))
        for ref in sorted(CONNECTORS):
            expected, actual = footprint_pose(original[ref]), footprint_pose(fps[ref])
            layer = dict(children(fps[ref]))["layer"]
            require(actual == expected and layer == f'(layer "{expected[3]}.Cu")',
                    f"Connector {ref} pose {(actual[:3], layer)} differs from original {expected}")
    require(TALL <= fps.keys(), "Missing tall components")
    geometry = {ref: envelope(ref, item) for ref, item in fps.items() if ref not in MOUNTS}
    mechanical = mount_geometry(board, fps, geometry, rectangular=rectangular) if extended else None
    require(all(geometry[ref][0] == 'F' for ref in TALL), "Tall parts must face physical TOP/F.Cu")
    reviewed = geometry.keys() if rectangular else {ref for ref in geometry if ref[0].isdigit()} | {BUFFER, DECOUPLER, "J3"}
    pairs, tall_pairs, tail_pairs = [], [], []
    for a, b in combinations(sorted(geometry), 2):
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
    if rectangular:
        antenna_gaps.extend((gap(tail, antenna), ref, 'U1 antenna')
                            for ref, (_, _, tails, _, _) in geometry.items() if ref != 'U1' for tail in tails)
    # The installed edge-interface angles define the cable directions. Reserve a straight
    # 12 mm strip from each outside-most mating tip; this is not a bend-radius test.
    cables = []
    for ref in ENTRY_AXES:
        cable = entry_strip(ref, fps[ref])
        cables.extend((gap(cable, box), ref, other) for other, (side, box, _, _, _) in geometry.items()
                      if other != ref and side == "F")
    centroids = {ref: row[4] for ref, row in geometry.items()}
    fan_headers = {ch + ref for ch in DC_PWM + PWM_ONLY for ref in ("J1", "J2")}
    edge_reviewed = reviewed - (CONNECTORS if rectangular else fan_headers)
    if rectangular:
        box, _ = rounded_outline(board)
        # The inward distance to a convex contour attains its minimum over a
        # rectangular body at a corner.
        outline_gaps = ((min(rounded_setback(p, box) for p in corners(geometry[ref][1])), ref, 'Edge.Cuts')
                        for ref in edge_reviewed)
    else:
        outline_gaps = (extended_edge_gaps(edge_segments(board), geometry, edge_reviewed) if extended
                        else board_edge_gaps(board, geometry, edge_reviewed))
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
    if extended:
        stats['mechanical'] = mechanical
        stats['cap_to_fan_pad_mm'] = {ch: round(dist(centroids[ch+'C2']['1'], centroids[ch+'J1']['2']), 4)
                                      for ch in DC_PWM}
    if rectangular:
        del stats['fixed_connectors']
        stats['rows'] = {}
        for part in ('L1', 'C2', 'JP1'):
            poses = [footprint_pose(fps[ch+part]) for ch in DC_PWM]
            require(len({pose[1:] for pose in poses}) == 1 and
                    all(b[0]-a[0] == Decimal('24.20') for a, b in pairwise(poses)),
                    f'{part} needs a straight 24.20 mm pitch row with common angle')
            stats['rows'][part] = [tuple(map(float, pose[:3])) for pose in poses]
    return stats


def verify_clearance(stats):
    for name, floor in {"placement": 0.45, "tall": 0.50, "opposite_side_through_hole": 0.45,
                        "antenna": 0.50, "entry": 0.50, "edge_setback": 0.30}.items():
        metric = stats["clearance_mm"][name]
        require(metric["mm"] >= floor, f"{name} needs {floor} mm: {metric}")
    require(stats["decoupler_supply_pad_mm"] <= 3, "C11 must remain local to the U7 supply pin")
    require(all(d <= 5 for pads in stats["switch_pad_center_mm"].values() for d in pads.values()),
            "A DC loop/driver pad pair exceeds the 5 mm placement budget")


def mating_svg(board, mechanical):
    """Plot audited board geometry, not an enclosure or a plug model."""
    def polygon(edges, style):
        points = ' '.join(f'{x},{y}' for (x, y), _ in edges)
        return f'<polygon points="{points}" {style}/>'

    def rect(box, style):
        x, y, u, v = box
        return f'<rect x="{x}" y="{y}" width="{u-x:.4f}" height="{v-y:.4f}" {style}/>'

    def text(x, y, label, size=2.0, align='middle', color='#163044'):
        return f'<text x="{x:.4f}" y="{y:.4f}" font-size="{size}" text-anchor="{align}" fill="{color}">{label}</text>'

    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="990" viewBox="82 44 133 117">',
           '<title>LC25 4+4 extended: mounting and individual mating envelopes</title>',
           '<g font-family="system-ui,sans-serif" stroke-width="0.22">',
           '<rect x="82" y="44" width="133" height="117" fill="#f8fbfc"/>',
           text(86, 50, 'LC25 4+4 extended  /  116.20 × 69.85 mm', 3.2, 'start'),
           text(86, 54, 'TOP · nominal XY · UNROUTED / NOT FOR FABRICATION', 2.15, 'start'),
           polygon(edge_segments(board), 'fill="#dceae6" stroke="#114d49" stroke-width="0.35"')]
    # The compact imported line order is not a perimeter walk.
    for (x, y), (u, v) in edge_segments(source(SOURCE_BOARD)):
        svg.append(f'<line x1="{x}" y1="{y}" x2="{u}" y2="{v}" stroke="#516d69" stroke-dasharray="0.6 0.45"/>')
    fp = footprints(board)
    for ref in sorted(CONNECTORS | TALL):
        _, box, *_ = envelope(ref, fp[ref])
        if ref in CONNECTORS:
            color = '#01739a' if ref[-2:] == 'J1' or len(ref) == 2 else '#6645a4'
            item = mechanical['entry_by_ref'][ref]
            x, y, u, v = item['strip_mm']
            svg.append(rect((x, y, u, v), f'fill="{color}" fill-opacity="0.13" stroke="{color}"'))
            if len(ref) == 2:
                label = {'J1':'SATA', 'J2':'PC', 'J3':'TEMP', 'J4':'USB-C'}[ref]
            else:
                label = ('FAN' if ref.endswith('1') else 'RGB') + ref[0]
            svg.append(text((x+u)/2, (y+v)/2+0.7, label, 1.75, color=color))
            style = f'fill="{color}" fill-opacity="0.45" stroke="{color}"'
        else:
            style = 'fill="#668c80" fill-opacity="0.35" stroke="#668c80"'
            x, y, u, v = box
            if ref.endswith(('L1','C2','JP1')):
                svg.append(text((x+u)/2, (y+v)/2+0.65, ref, 1.7))
        svg.append(rect(box, style))
    for ref, (x, y) in mechanical['centers_mm'].items():
        svg.append(f'<circle cx="{x}" cy="{y}" r="4.53" stroke="#95600f" fill="#f2c367" fill-opacity="0.55"/>')
        svg.append(f'<circle cx="{x}" cy="{y}" r="1.6" stroke="#95600f" fill="#f8fbfc"/>')
        svg.append(text(x, y+3.55, ref, 1.7))
    svg += [text(86, 156, 'Dashed = compact edge · amber = paired-face M3 keepout · blue/violet = individual 12 mm entry probes', 1.8, 'start'),
            text(86, 159.2, 'Side ports retain the original edge plane, 8 mm behind the ear tips. Overlapping probes do not qualify simultaneous plugs.', 1.8, 'start'),
            '</g></svg>']
    return '\n'.join(svg) + '\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pcb", nargs="?", type=Path, default=LC25 / "mixed-4x4" / SOURCE_BOARD)
    parser.add_argument('--rectangular', action='store_true', help='Audit the explicitly movable-port rectangular variant')
    parser.add_argument('--mating-svg', type=Path, help='Plot the extended board and its fixed connector entry limits')
    args = parser.parse_args()
    board = args.pcb.read_text()
    stats = measure(board, rectangular=args.rectangular)
    print(json.dumps(stats, indent=2))
    verify_clearance(stats)
    if args.mating_svg:
        require('mechanical' in stats and not args.rectangular, 'The ears board is required to plot mating geometry')
        args.mating_svg.write_text(mating_svg(board, stats['mechanical']))


if __name__ == "__main__":
    main()
