#!/usr/bin/env python3
"""Derive the unrouted 4+4 draft from the checked-in, placed eight-LC board."""
import argparse
import csv
from decimal import Decimal
from hashlib import sha256
from io import StringIO
import json
from math import cos, pi, sin
from pathlib import Path
import re
from uuid import NAMESPACE_URL, uuid5
import xml.etree.ElementTree as ET

LC25 = Path(__file__).resolve().parent
SOURCE_BOARD = "NotOnlyFans.kicad_pcb"
SOURCE_SCH = "FanARGB_Channel_LC.kicad_sch"
EXTENDED_DIR = LC25 / "mixed-4x4-extended"
RECTANGULAR_DIR = LC25 / "mixed-4x4-rectangular"
MOUNT_RULES = '''(version 1)
(rule "M3 mounting copper pad clearance"
    (condition "A.Type == 'Pad' && A.Pad_Type != 'NPTH, mechanical' && A.intersectsArea('H? M3 hardware clearance')")
    (constraint disallow pad))
'''
DC_SCH = "FanARGB_Channel_DC_PWM"
PWM_SCH = "FanARGB_Channel_PWM_Only"
SOURCES = {
    SOURCE_BOARD: "ed1623b9f2e75971f5f1f2cbf4c39830001a413741ce4c2988a502fbae852a94",
    SOURCE_SCH: "611d39c4ae25553bd7c132d00e26ba3530f509d338cdcd07fef7b4e8b5fd8cd2",
    "footprint-sources/TSSOP-14_4.4x5mm_P0.65mm.kicad_mod": "dd7633e00477604dfe54dc06f452d0d754ab89d6e086a61c3e7f52f12fae6ca3",
    "footprint-sources/C_0603_1608Metric.kicad_mod": "6817e127719273e03bb0a41f8d885aaa677ba6bbce6ee8292b2f18223e2ec419",
}
DC_STAGE = "C2 C4 C5 C6 C7 D1 D2 D5 JP1 L1 Q1 Q2 R2 R3 R4 R5 R14 R15 U2".split()
PWM_STAGE = "U1 Q4 R7 R8 R9 C3".split()
DELETED_NETS = "DB DRV_IN DRV_OUT FAN_SW FAN_VOUT GATE U1B_IN PWM_INV PWM_FAN_BASE".split()
PWM_ONLY = "5678"
DC_PWM = "1234"
CONNECTORS = ({ch + ref for ch in DC_PWM + PWM_ONLY for ref in ("J1", "J2")}
              | {"J1", "J2", "J3", "J4"})
BUFFER, DECOUPLER = "U7", "C11"
DATASHEET = "https://www.ti.com/lit/ds/symlink/sn74lvc07a.pdf"
SHARED_PARTS = {
    BUFFER: ("SN74LVC07APWR", "Package_SO:TSSOP-14_4.4x5mm_P0.65mm", "166.5 87"),
    DECOUPLER: ("100n / 50V", "Capacitor_SMD:C_0603_1608Metric", "170.25 83.4"),
}
# TI SN74LVC07A PW top view: signal pins by function (A=input, Y=open drain).
BUFFER_PINS = {
    "1": ("1A", "input", "5PWM"),          "2": ("1Y", "open_collector", "5FAN_PWM_OC"),
    "3": ("2A", "input", "6PWM"),          "4": ("2Y", "open_collector", "6FAN_PWM_OC"),
    "5": ("3A", "input", "7PWM"),          "6": ("3Y", "open_collector", "7FAN_PWM_OC"),
    "7": ("GND", "power_in", "GND"),        "8": ("4Y", "open_collector", "8FAN_PWM_OC"),
    "9": ("4A", "input", "8PWM"),          "10": ("5Y", "open_collector", ""),
    "11": ("5A", "input", "GND"),          "12": ("6Y", "open_collector", ""),
    "13": ("6A", "input", "GND"),          "14": ("VCC", "power_in", "+3V3_AUX"),
}
SHARED_PADS = {BUFFER: {pin: row[2] for pin, row in BUFFER_PINS.items()},
               DECOUPLER: {"1": "+3V3_AUX", "2": "GND"}}
TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|[()]|[^\s()"]+')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def children(text):
    """Yield (keyword, exact expression) for each immediate S-expression child."""
    depth = start = 0
    for match in TOKEN.finditer(text):
        token = match[0]
        if token == "(":
            if depth == 1:
                start = match.start()
            depth += 1
        elif token == ")":
            depth -= 1
            if depth == 1:
                expr = text[start:match.end()]
                yield expr[1:].split(None, 1)[0].split(")", 1)[0], expr
    require(depth == 0, "Unbalanced KiCad expression")


def field(text, key, *, optional=False):
    match = re.search(r'\(' + key + r'\s+"((?:\\.|[^"\\])*)"', text)
    if not match and optional:
        return ""
    require(match, f"Missing field {key}: {text[:100]}")
    return match[1]


def replace_once(text, old, new):
    require(text.count(old) == 1, f"Expected one occurrence of {old[:100]}")
    return text.replace(old, new, 1)


def footprints(board):
    items = [x for kind, x in children(board) if kind == "footprint"]
    result = {field(x, 'property "Reference"'): x for x in items}
    require(len(result) == len(items), "Duplicate footprint reference")
    return result


def pads(footprint):
    return [(field(x, "pad"), field(x, "net", optional=True))
            for kind, x in children(footprint) if kind == "pad"]


def uid(name):
    return uuid5(NAMESPACE_URL, "NotOnlyFans/LC25/mixed-4x4/" + name)


def placed_footprint(ref):
    value, lib_id, placement = SHARED_PARTS[ref]
    name = lib_id.split(":", 1)[1]
    template = source(f"footprint-sources/{name}.kicad_mod")
    items = [f'(footprint "{lib_id}" (at {placement}) (uuid "{uid("pcb/" + ref)}")']
    pad_nets = SHARED_PADS[ref]
    require({pin for pin, _ in pads(template)} == pad_nets.keys(), f"Library pad mismatch: {ref}")
    for index, (kind, item) in enumerate(children(template)):
        if kind in {"version", "generator", "generator_version", "embedded_fonts"}:
            continue
        if kind == "property" and field(item, "property") == "Reference":
            item = replace_once(item, '"REF**"', f'"{ref}"')
        if kind == "property" and field(item, "property") == "Value":
            item = replace_once(item, f'"{name}"', f'"{value}" (hide yes)')
        if kind == "pad":
            net = pad_nets[field(item, "pad")]
            if net:
                item = item[:-1] + f'\t(net "{net}")\n\t)'
        if kind in {"property", "pad", "fp_line", "fp_poly", "fp_text"}:
            item = item[:-1] + f'\t(uuid "{uid(f"pcb/{ref}/{index}")}")\n\t)'
        items.append(item)
    return "\n\t".join(items) + "\n\t)"


def endpoints(all_pads, net):
    return {(ref, pin) for ref, pp in all_pads.items() for pin, name in pp if name == net}


def make_board(original):
    before = footprints(original)
    removed = [ch + ref for ch in PWM_ONLY for ref in DC_STAGE + PWM_STAGE]
    headers = {ch + "J1" for ch in PWM_ONLY}
    require(len(before) == 340 and (set(removed) | headers) <= before.keys(), "Unexpected source footprints")
    require(not any(k in {"segment", "arc", "via", "zone"} for k, _ in children(original)),
            "Expected the unrouted LC25 source")
    board = original
    for ref in removed:
        item = before[ref]
        prefix = "\t" if "\n\t" + item + "\n" in board else ""
        board = replace_once(board, "\n" + prefix + item + "\n", "\n")
    replacements = {}
    for ch in PWM_ONLY:
        ref = ch + "J1"
        item = before[ref]
        (pad2,) = (x for kind, x in children(item) if kind == "pad" and field(x, "pad") == "2")
        new_pad2 = replace_once(pad2, f'(net "{ch}FAN_VOUT")', '(net "+12V")')
        replacements[ref] = replace_once(item, pad2, new_pad2)
        board = replace_once(board, item, replacements[ref])
    captions = {
        "LC25: C2 = 47uF / 35V": "FAN1-4 LC25: C2 = 47uF / 35V",
        "LC25 SYMMETRIC PLACEMENT V2 - UNROUTED - NOT FOR FABRICATION":
            "LC25 4 DC/PWM + 4 PWM ONLY - UNROUTED - NOT FOR FABRICATION",
    }
    for old, new in captions.items():
        board = replace_once(board, f'(gr_text "{old}"', f'(gr_text "{new}"')

    require(board.endswith("\n)\n"), "Unexpected board terminator")
    added = {ref: placed_footprint(ref) for ref in SHARED_PARTS}
    board = board[:-2] + "\t" + "\n\t".join(added.values()) + "\n)\n"
    after = footprints(board)
    require(after.keys() == (before.keys() - set(removed)) | added.keys() and len(after) == 242,
            "Unexpected output footprint references")
    for ref, item in after.items():
        if ref not in added:
            require(item == replacements.get(ref, before[ref]), f"Unrelated geometry or property change: {ref}")
    # Every non-footprint object, including Edge.Cuts, must still be identical except these captions.
    graphics = [x for kind, x in children(original) if kind != "footprint"]
    for index, item in enumerate(graphics):
        for old, new in captions.items():
            item = item.replace(f'(gr_text "{old}"', f'(gr_text "{new}"')
        graphics[index] = item
    require(graphics == [x for kind, x in children(board) if kind != "footprint"], "Unrelated board object changed")
    before_pads = {ref: pads(item) for ref, item in before.items()}
    after_pads = {ref: pads(item) for ref, item in after.items()}
    for ch in PWM_ONLY:
        ref = ch + "J1"
        require(after_pads[ref] == [(pin, "+12V" if pin == "2" else net)
                                    for pin, net in before_pads[ref]], f"Unexpected pin changes: {ref}")
    for ch, in_pin, out_pin, mcu_pin in zip(PWM_ONLY, ("1", "3", "5", "9"), ("2", "4", "6", "8"),
                                           ("6", "9", "18", "22"), strict=True):
        require(endpoints(after_pads, ch + "PWM") == {("U1", mcu_pin), (ch + "R6", "2"), (BUFFER, in_pin)},
                f"Unexpected FAN{ch} PWM source or pull-up endpoints")
        require(endpoints(after_pads, ch + "FAN_PWM_OC") == {(BUFFER, out_pin), (ch + "J1", "4")},
                f"Unexpected FAN{ch} open-drain endpoints")
    for ref, expected in SHARED_PADS.items():
        require(dict(after_pads[ref]) == expected, f"Incorrect shared pad/net map: {ref}")
    nets = lambda table: {net for pp in table.values() for _, net in pp if net}
    require(nets(before_pads) - {ch + net for ch in PWM_ONLY for net in DELETED_NETS} == nets(after_pads),
            "Unexpected PCB net changes")
    # The only shared 12 V source path in this native draft is directly from SATA J1.
    require([(ref, pin) for ref, pp in before_pads.items() if not re.match(r"^[1-8][A-Z]", ref)
             for pin, net in pp if net == "+12V"] == [("J1", "13"), ("J1", "14"), ("J1", "15"), ("C2", "1")],
            "Shared fan rail source/protection differs from the audited baseline")
    # Trim only whitespace-only lines inherited from the legacy generator.
    return re.sub(r"^[ \t]+$", "", board, flags=re.MULTILINE), before, after, before_pads, after_pads, removed


def pos(coords):
    return tuple(map(Decimal, coords.split()))


def at_coords(expr):
    match = re.search(r'\(at ([^)]+)\)', expr)
    if not match:
        raise ValueError(f"Missing coordinates: {expr[:100]}")
    return pos(match[1])


# Each row is dx from the channel's legacy fan header, board y, and KiCad
# angle. The connector anchors are fixed on a 24.2 mm pitch.
DC_LAYOUT = """
L1      2.7989    121.9  -90
C2     -9.2011    120.2    0
R15    13.9989    135.6  180
R1       17.85   115.55    0
SJ1        6.8   114.65    0
Q1         8.4   121.05    0
D1         7.1   126.25  180
C7        1.15    125.8   90
U2        1.55   111.35  180
R4           8   115.35  180
C4        2.25    108.4    0
C5        -3.7   106.75    0
Q2       -0.25   118.85    0
R2        -4.5    116.9   90
R3        -3.5   119.35    0
R5        -1.1    114.4    0
R14       12.4   114.97    0
D2          -2   125.55   90
D5        -7.1    122.1    0
C6         6.5    132.8    0
C1        5.65    130.4   90
U1       -4.15    111.2   90
C3       -4.25   132.25    0
R7        -5.4   113.95    0
Q4       17.55    116.6   90
R8        15.9   112.75   90
R9       -1.75    111.7   90
R6        2.25      122    0
Q3       12.25   105.85  180
R10      -2.75    116.9   90
R11       -3.6    108.7    0
R12         -1   107.95   90
R13       0.05    116.2    0
D3        -6.3   110.65   90
D4        -2.6   104.45    0
"""
# FAN2–4 share the straight inductor/capacitor rows; FAN1's LC pair stays
# above the switch. The four JP1s have an independent straight 25.78 mm pitch.
DC_JUMPER_X, DC_JUMPER_Y, DC_JUMPER_PITCH = pos("118.32 126.25 25.78")
DC_LAYOUT_OVERRIDES = """
1L1    21.8489     92.4  -90
1C2     9.8489       92    0
1R1     8.3489    116.1    0
1SJ1       7.1    117.3    0
1Q1    23.0989       99   90
1D1    28.0989    98.75  -90
1C7    26.5989   104.75  180
1U2       7.35    97.35  180
1R4       14.3   100.65  180
1C4       2.75     95.4    0
1C5       -0.6    97.65    0
1R14     18.45    96.97    0
1D2       16.3    106.1   90
1D5       -3.4    122.6    0
3SJ1      11.8    114.7    0
4R1      15.55   112.45    0
4SJ1      8.15    114.3    0
4Q1       7.65   121.15    0
4D1       6.95      126  180
4C7          1    125.8   90
4U2        2.1   111.35  180
4R4          7    115.2  180
4C4        3.9    108.4    0
4R14     10.45   117.27    0
4D2         -2   126.35   90
4D5       -6.1    122.1    0
4Q4       17.5   116.55   90
"""
PWM_LAYOUT = """
C1      0      83.2       0
R1     12.1    83.6       0
SJ1    12.1    85.45      0
Q3      2.5    86.5       0
R6     -2.7    90.5       0
R10     6.6    86.5       0
R11    -1      86.5       0
R12     2.5    91         0
R13     6.1    89.25      0
D3      0      93.4       0
D4      7      92.8      90
"""


def footprint_pose(item):
    fields = dict(children(item))
    x, y, *angle = at_coords(fields["at"])
    return x, y, (angle[0] if angle else Decimal(0)), field(fields["layer"], "layer")[0]


def move_footprint(item, x, y, angle, *, flip=False, fab_ref=True):
    """Set an absolute pose, preserving all local lengths and numbered nets.

    KiCad stores nested pad/text angles in board coordinates. A side change
    mirrors local Y and swaps layers; only the two approved model-less SMD
    footprints are flipped here. Never transform an embedded model or rule area.
    """
    _, _, old_angle, side = footprint_pose(item)
    new_side = {"B": "F", "F": "B"}[side] if flip else side
    changes = {}
    for kind, expr in children(item):
        new = expr
        if kind == "at":
            new = f'(at {x} {y} {angle})'
        if flip:
            if kind in {"pad", "fp_line", "property", "fp_text", "layer"}:
                new = new.replace(f'"{side}.', f'"{new_side}.')
                new = re.sub(r'\((start|end) ([-.\d]+) ([-.\d]+)\)',
                             lambda m: f'({m[1]} {m[2]} {-Decimal(m[3])})', new)
                if '(effects' in new:
                    if side == 'B':
                        new = re.sub(r'\(justify mirror\)| mirror(?=\))', '', new)
                    elif '(justify' in new:
                        new = re.sub(r'\(justify([^)]*)\)', r'(justify\1 mirror)', new)
                    else:
                        new = re.sub(r'(\(effects\b.*?)(\)\s*(?:\(uuid|\)$))',
                                     r'\1 (justify mirror)\2', new, count=1, flags=re.S)
            require(kind not in {"model", "zone", "embedded_files", "fp_arc", "fp_poly", "fp_rect", "fp_circle"},
                    f"Unsupported geometry for side change: {kind}")
        if kind in {"pad", "property", "fp_text"}:
            def local_at(match):
                u, v, *a = pos(match[1])
                offset = (a[0] if a else 0) - old_angle
                return f'(at {u} {-v if flip else v} {(angle + (-offset if flip else offset)) % 360})'
            if flip or angle != old_angle:
                new = re.sub(r'\(at ([^)]+)\)', local_at, new, count=1)
            if kind == "property" and field(expr, "property") == "Reference" and fab_ref:
                new = re.sub(r'\(at [^)]+\)', '(at 0 0 0)', new, count=1)
                new = re.sub(r'\(layer "[FB]\.\w+"\)', f'(layer "{new_side}.Fab")', new, count=1)
        if new != expr:
            changes[expr] = new
    # Substitution is over immediate, exact children (not a global regex on
    # nested pad geometry, UUIDs, model payloads or properties of other parts).
    for expr, new in changes.items():
        item = replace_once(item, expr, new)
    return item


def apply_placement(board, baseline):
    poses = {}
    for group, table in ((DC_PWM, DC_LAYOUT), (PWM_ONLY, PWM_LAYOUT)):
        entries = [row.split() for row in table.strip().splitlines()]
        require(len(entries) == len({ref for ref, *_ in entries}), f"Duplicate placement row in FAN{group}")
        for ch in group:
            separate = {ch + "JP1"} if ch in DC_PWM else set()
            require({r for r in baseline.keys() - CONNECTORS - separate if r.startswith(ch)}
                    == {ch + ref for ref, *_ in entries},
                    f"Placement template does not cover FAN{ch}")
            origin, *_ = footprint_pose(baseline[ch + "J1"])
            for ref, dx, y, a in entries:
                poses[ch + ref] = (origin + Decimal(dx), Decimal(y), Decimal(a))
    for row in DC_LAYOUT_OVERRIDES.strip().splitlines():
        ref, dx, y, a = row.split()
        require(ref in poses and ref[0] in DC_PWM, f"Invalid DC placement override: {ref}")
        origin, *_ = footprint_pose(baseline[ref[0] + "J1"])
        poses[ref] = (origin + Decimal(dx), Decimal(y), Decimal(a))
    for index, ch in enumerate(DC_PWM):
        poses[ch + "JP1"] = (DC_JUMPER_X + index * DC_JUMPER_PITCH, DC_JUMPER_Y, Decimal(0))
    poses.update({BUFFER: pos("142.4511 89.35 0"),
                  DECOUPLER: pos("146.2 85.35 0")})
    require(poses.keys().isdisjoint(CONNECTORS), "Connector placements must remain unchanged")
    for ref, (x, y, a) in poses.items():
        old = baseline[ref]
        new = move_footprint(old, x, y, a, flip=ref[0] in DC_PWM and ref[1:] in {"C2", "R15"},
                             fab_ref=ref not in SHARED_PARTS)
        if ref == BUFFER:
            reference = next(g for kind, g in children(new) if kind == "property" and field(g, "property") == "Reference")
            new = replace_once(new, reference, re.sub(r'\(at [^)]+\)', '(at 0 3.65 0)', reference, count=1))
        require(pads(new) == pads(old), f"Placement changed numbered nets of {ref}")
        board = replace_once(board, old, new)

    # Keep the R9 annotation accessible without printing under 4L1 or 4SJ1.
    r9 = baseline["R9"]
    reference = next(g for kind, g in children(r9) if kind == "property" and field(g, "property") == "Reference")
    new_reference = replace_once(reference, '(layer "F.SilkS")', '(layer "F.Fab")')
    board = replace_once(board, r9, replace_once(r9, reference, new_reference))

    for kind, g in children(board):
        if kind != "gr_text":
            continue
        label = field(g, "gr_text")
        new = g
        if match := re.fullmatch(r"CH ([1-8])", label):
            ch = match[1]
            front = '(layer "F.SilkS")' in g
            dx, y, angle = {(True, True): ("5.95", "134.75", 90), (False, True): ("0", "137.15", 0),
                            (True, False): ("3", "84.55", 0), (False, False): ("14.5", "96.5", 0)}[front, ch in DC_PWM]
            x = footprint_pose(baseline[ch + "J1"])[0] + Decimal(dx)
            new = g.replace(f'"{label}"', f'"FAN{ch}"', 1)
            new = re.sub(r'\(at [^)]+\)', f'(at {x} {y} {angle})', new, count=1)
        elif label == "1-8SJ1 UNDER U2":
            new = g.replace(label, "SJ1 IS LOCAL TO EACH FAN CHANNEL")
        elif label == "TEMP IN":
            new = re.sub(r'\(at [^)]+\)', '(at 194.55 122.3 0)', g, count=1)
            new = new.replace('"TEMP IN"', '"TEMP"').replace('\t\t\t(justify left bottom)\n', '')
            new = new.replace('(size 0.9 0.9)', '(size 0.85 0.85)')
        elif label in {"TEMP", "4.7k", "100n", "220k", "330k"} and '(layer "F.SilkS")' in g:
            new = g.replace('(layer "F.SilkS")', '(layer "Dwgs.User")', 1)
        if new != g:
            board = replace_once(board, g, new)
    return board


def build_extended(compact):
    """Apply the mechanical-only overlay to the regenerated compact board."""
    # Leave the original connector-side edge planes in place between the ears.
    outline = [pos(row) for row in """
        92.4011 70.0786
        204.6011 70.0786
        206.6011 72.0786
        206.6011 81.0036
        198.6011 85.5036
        198.6011 124.5036
        206.6011 129.0036
        206.6011 137.9286
        204.6011 139.9286
        92.4011 139.9286
        90.4011 137.9286
        90.4011 129.0036
        98.4011 124.5036
        98.4011 85.5036
        90.4011 81.0036
        90.4011 72.0786
    """.strip().splitlines()]
    board = replace_once(compact, 'LC25 4 DC/PWM + 4 PWM ONLY - UNROUTED - NOT FOR FABRICATION',
                         'LC25 4+4 EXTENDED M3 - UNROUTED - NOT FOR FABRICATION')
    for kind, expr in children(compact):
        if kind == "gr_line" and '(layer "Edge.Cuts")' in expr:
            board = replace_once(board, '\n\t' + expr, '')
    extra = [f'(gr_line (start {x} {y}) (end {u} {v}) (stroke (width 0.05) (type solid))'
             f' (layer "Edge.Cuts") (uuid "{uid(f"extended/edge/{i}")}"))'
             for i, ((x, y), (u, v)) in enumerate(zip(outline, outline[1:] + outline[:1]))]
    for i, (x, y) in enumerate(map(pos, ('95.4011 75.0786', '201.6011 75.0786',
                                         '201.6011 134.9286', '95.4011 134.9286')), 1):
        ref = f'H{i}'
        prefix = f'extended/{ref}'
        extra.append(f'''(footprint "MountingHole_3.2mm_M3" (layer "F.Cu") (at {x} {y})
        (uuid "{uid(prefix)}")
        (property "Reference" "{ref}" (at 0 0) (layer "F.Fab") (hide yes)
            (effects (font (size 0.8 0.8) (thickness 0.12))))
        (property "Value" "M3 clearance - NPTH" (at 0 0) (layer "F.Fab") (hide yes)
            (effects (font (size 0.8 0.8) (thickness 0.12))))
        (attr board_only exclude_from_pos_files exclude_from_bom)
        (fp_circle (center 0 0) (end 4 0) (stroke (width 0.1) (type solid)) (fill no)
            (layer "F.Fab") (uuid "{uid(prefix + '/front')}"))
        (fp_circle (center 0 0) (end 4 0) (stroke (width 0.1) (type solid)) (fill no)
            (layer "B.Fab") (uuid "{uid(prefix + '/back')}"))
        (pad "" np_thru_hole circle (at 0 0) (size 3.2 3.2) (drill 3.2) (layers "*.Cu" "*.Mask")
            (uuid "{uid(prefix + '/hole')}")))''')
        # A 32-gon of outer radius 4.53 mm encloses the whole R4.5 mm disk.
        pts = ' '.join(f'(xy {float(x)+4.53*cos(j*pi/16):.6f} {float(y)+4.53*sin(j*pi/16):.6f})'
                       for j in range(32))
        extra.append(f'''(zone (layers "F.Cu" "B.Cu") (uuid "{uid(prefix + '/keepout')}")
        (name "{ref} M3 hardware clearance") (hatch edge 0.5)
        (connect_pads (clearance 0)) (min_thickness 0.25)
        (keepout (tracks not_allowed) (vias not_allowed) (pads allowed)
                 (copperpour not_allowed) (footprints not_allowed))
        (polygon (pts {pts})))''')
    existing = footprints(compact)
    for i, ch in enumerate(DC_PWM):
        for ref, x, y, a in (('JP1', '120.5', '126.25', '0'), ('R15', '119.85', '135.6', '180')):
            old = existing[ch + ref]
            new = move_footprint(old, Decimal(x) + Decimal('24.2') * i, Decimal(y), Decimal(a))
            board = replace_once(board, old, new)
    require(board.endswith(')\n'), "Unexpected compact PCB terminator")
    return board[:-2] + '\t' + '\n\t'.join(extra) + '\n)\n'


RECTANGULAR_MODEL_ASSETS = {
    'C_0603_1608Metric.step': '4857b3dc717675bf1fb22edda622ac3b3ae03cf44d81eefaf3fa3ba3a86d84c1',
    'C_0805_2012Metric.step': '9a669c1a2f1ea25b88b401acef6efeaa80a067bd7da9db6993de719a7fbe155c',
    'C_1210_3225Metric.step': 'f8510481c5044113cf49b0fa6dd54ddab9224508bd6808e1afab8ef0cefdefc9',
    'CP_Elec_6.3x5.8.step': '887e13de4f738fc711dad723623bb52ad8f0688a7e6c9319c5394b960618fff2',
    'L_Coilcraft_MSS1210-XXX.step': '33449a5398c549222da7af8016d7fbf48117f8d00baf26535fa712b40a038e4c',
    'R_0603_1608Metric.step': '1875571c326d0d9e96f36b4efeb8094068ef7619f0a449c781caf0b49c2e5861',
    'SOT-23-5.step': '3b70f1b6dd947543fda90b947f91f2e2804766c39b78e56c87f1448dfd575ed8',
    'TSSOP-14_4.4x5mm_P0.65mm.step': 'cdbbd80db416d25e6b4037b6fc28fa83f9e25106ab768cc4e14afdfb20b7c8e8',
    'LICENSE.md': '45d2bce75e5a4208f5afb01b8fb2c406e700371c4fe2b5f5cd5c443d46db4d8f',
}


def attach_rectangular_models(board):
    channel_parts = {
        'L1': ('NOF_LC:L_Coilcraft_MSS1210', 'L_Coilcraft_MSS1210-XXX.step', 90),
        'C2': ('Capacitor_SMD:CP_Elec_6.3x5.8', 'CP_Elec_6.3x5.8.step', 180),
        'U2': ('Package_TO_SOT_SMD:SOT-23-5', 'SOT-23-5.step', 180),
        'C5': ('Capacitor_SMD:C_0805_2012Metric', 'C_0805_2012Metric.step', 0),
        'C6': ('Capacitor_SMD:C_0603_1608Metric', 'C_0603_1608Metric.step', 0),
        'C7': ('Capacitor_SMD:C_1210_3225Metric', 'C_1210_3225Metric.step', 0),
        'R14': ('Resistor_SMD:R_0603_1608Metric', 'R_0603_1608Metric.step', 0),
    }
    parts = {ch + part: spec for ch in DC_PWM for part, spec in channel_parts.items()}
    parts.update({ref: (lib_id, lib_id.split(':')[1] + '.step', 0)
                  for ref, (_, lib_id, _) in SHARED_PARTS.items()})
    placed = footprints(board)
    for ref, (lib_id, name, rz) in parts.items():
        old = placed[ref]
        require(field(old, 'footprint') == lib_id, f'Unexpected model footprint: {ref}')
        require(name in RECTANGULAR_MODEL_ASSETS, f'Unpinned model: {name}')
        models = [e for k, e in children(old) if k == 'model']
        path = '${KIPRJMOD}/models/' + name
        if ref in SHARED_PARTS:
            # Keep the original stock transforms; only replace the external path.
            stock = '${KICAD9_3DMODEL_DIR}/' + lib_id.split(':')[0] + '.3dshapes/' + name
            require([field(e, 'model') for e in models] == [stock], f'Unexpected original model: {ref}')
            new = replace_once(old, models[0], replace_once(models[0], stock, path))
        else:
            require(not models, f'Refusing to replace an existing model: {ref}')
            # Align L1's Y-axis lands, C2's negative stripe and U2's B.Cu lead rows.
            model = (f'(model "{path}" (offset (xyz 0 0 0)) (scale (xyz 1 1 1)) '
                     f'(rotate (xyz 0 0 {rz})))')
            closing_line = old.rindex('\n')
            new = old[:closing_line] + '\n ' + model + old[closing_line:]
        board = replace_once(board, old, new)
    return board


def rectangular_placement(extended):
    """Generate the rounded M3 board before the production silk overlay."""
    # R4 through three points, clockwise from the top edge. Within each corner
    # the diagonal sample is R*(1-1/sqrt(2)) from the old sharp corner.
    inset = Decimal('1.171573')
    outline = (
        (*pos('206.6011 70.0786'), -1, 1), (*pos('206.6011 139.9286'), -1, -1),
        (*pos('90.4011 139.9286'), 1, -1), (*pos('90.4011 70.0786'), 1, 1))
    arcs = []
    for i, (x, y, sx, sy) in enumerate(outline):
        a, b = (x+4*sx, y), (x, y+4*sy)
        arcs.append((a if i % 2 == 0 else b, (x+inset*sx, y+inset*sy), b if i % 2 == 0 else a))
    board = replace_once(extended, 'LC25 4+4 EXTENDED M3 - UNROUTED - NOT FOR FABRICATION',
                         'LC25 4+4 RECTANGULAR M3 - UNROUTED - NOT FOR FABRICATION')
    for kind, expr in children(extended):
        if kind == 'gr_line' and '(layer "Edge.Cuts")' in expr:
            board = replace_once(board, '\n\t' + expr, '')
    edges = []
    for i, ((u, v), (x, y), (a, b)) in enumerate(arcs):
        p, q = arcs[i-1][2]
        edges.extend((f'(gr_line (start {p} {q}) (end {u} {v}) (stroke (width 0.05) (type solid))'
                      f' (layer "Edge.Cuts") (uuid "{uid(f"rectangular/edge/{i}")}"))',
                      f'(gr_arc (start {u} {v}) (mid {x} {y}) (end {a} {b}) (stroke (width 0.05) (type solid))'
                      f' (layer "Edge.Cuts") (uuid "{uid(f"rectangular/arc/{i}")}"))'))
    board = board[:-2] + '\t' + '\n\t'.join(edges) + '\n)\n'

    # Nominal mating planes are 0.10 mm inboard; drill rows are not the datum.
    poses = {ref: pos(row) for ref, row in {
        'J1': '101.2511 98.5 -90', 'J2': '196.6011 91 0',
        'J3': '200.2511 118 90', 'J4': '206.2511 104.75 90',
    }.items()}
    for channels, y, fan_angle, rgb_angle, rgb_dx in (
            (DC_PWM, '129.9286', -90, 0, '11.945'),
            (PWM_ONLY, '80.0786', 90, 180, '12.405')):
        for index, ch in enumerate(channels):
            x = Decimal('105.8886') + index * Decimal('24.35')
            poses[ch+'J1'] = (x, Decimal(y), Decimal(fan_angle))
            poses[ch+'J2'] = (x + Decimal(rgb_dx), Decimal(y), Decimal(rgb_angle))

    existing = footprints(extended)
    # Replicate the FAN2 cell at the LC row's 24.20 mm pitch, keeping B.Cu parts on B.Cu.
    for ref, item in existing.items():
        if not ref.startswith('2') or ref in CONNECTORS:
            continue
        part = ref[1:]
        x, y, angle, _ = footprint_pose(item)
        if part == 'C1':  # Keep the repeated backside row clear of the new connector tails.
            x += Decimal('0.40')
        if part == 'R1':  # Match the pitch and align all four above their LC cells.
            x, y = pos('145.6 115.45')
        for index, ch in enumerate(DC_PWM):
            poses[ch+part] = (x + (index-1)*Decimal('24.20'), y, angle)
    del poses['3SJ1']  # Leave the original FAN3 pad bridge clear of the ESP32 antenna.
    # Back: center the transistor and bypass capacitor between each connector pair;
    # put the two diodes in a common, same-orientation row under the resistors.
    pwm_back = {
        'C1': '0 83.2', 'Q3': '0 86.5', 'R11': '-4.1 86.5', 'R10': '4.1 86.5',
        'R6': '-4.1 90', 'R12': '0 90', 'R13': '4.1 90', 'D3': '-2.5 93.4', 'D4': '2.5 93.4',
    }
    for ch in PWM_ONLY:
        fan_x = poses[ch+'J1'][0]
        rgb_x = poses[ch+'J2'][0] - Decimal('0.23')  # Projected mating-envelope center.
        center = (fan_x + rgb_x)/2
        for ref, row in pwm_back.items():
            dx, y = pos(row)
            poses[ch+ref] = (center + dx, y, Decimal(0))
        for ref, y in [('R1', '83.6'), ('SJ1', '85.45')]:
            poses[ch+ref] = (rgb_x, Decimal(y), Decimal(0))
    poses.update({ref: pos(row) for ref, row in {
        'SW1': '119.4681 105.0036 90', 'D1': '189.0511 105.0286 180',
        'TP2': '135.5945 110.5 0', 'TP3': '135.5945 113 0',
    }.items()})
    for ref, pose in poses.items():
        old = existing[ref]
        if pose != footprint_pose(old)[:3]:
            board = replace_once(board, old, move_footprint(old, *pose, fab_ref=False))

    for kind, expr in children(board):
        if kind != 'gr_text':
            continue
        label = field(expr, kind)
        if '(layer "B.SilkS")' in expr and label in {f'FAN{ch}' for ch in DC_PWM + PWM_ONLY}:
            ch = label[-1]
            x = poses[ch+'J1'][0]
            at = f'{x} 137.15 0' if ch in DC_PWM else f'{x + Decimal("6.0875")} 96.5 0'
            new = re.sub(r'\(at [^)]+\)', f'(at {at})', expr, count=1)
            board = replace_once(board, expr, new.replace('(justify left bottom mirror)', '(justify mirror)'))
            continue
        if '(layer "F.SilkS")' not in expr:
            continue
        at = {'PC': '197.9 84.7 0', 'USB-C': '200.8 98.1 0', 'TEMP': '200.5 123.0 0',
              'SATA': '104.6 96.5 90', 'SATA IN': '104.6 107.0 90'}.get(label)
        if label in {f'FAN{ch}' for ch in DC_PWM + PWM_ONLY}:
            ch = label[-1]
            x, _, _ = poses[ch+'J1']
            at = (f'{x + Decimal("5.9125")} 134.75 90' if ch in DC_PWM else f'{x} 84.55 0')
        if at:
            board = replace_once(board, expr, re.sub(r'\(at [^)]+\)', f'(at {at})', expr, count=1))
    return attach_rectangular_models(board)


def build_rectangular(extended):
    return rectangular_artifacts(extended)[SOURCE_BOARD]


def rectangular_artifacts(extended):
    from rectangular_silk import rectangular_art, reference_map

    board, artwork = rectangular_art(rectangular_placement(extended))
    return {SOURCE_BOARD: board, "NotOnlyFans.kicad_dru": MOUNT_RULES,
            "silk-reference-map.tsv": reference_map(artwork)}


def pin_locations(symbols, libraries):
    pins = {}
    for ref, symbol in symbols.items():
        (at,) = (x for k, x in children(symbol) if k == "at")
        x, y, angle = at_coords(at)
        require(angle == 0, f"Unexpected symbol rotation: {ref}")
        library = libraries[field(symbol, "lib_id")]
        for kind, unit in children(library):
            if kind != "symbol":
                continue
            for kind, pin in children(unit):
                if kind == "pin":
                    dx, dy, _ = at_coords(pin)
                    pins[ref, field(pin, "number")] = (x + dx, y - dy)
    return pins


def schematic_parts(sch):
    parts = list(children(sch))
    symbols = {field(x, 'property "Reference"'): x for kind, x in parts if kind == "symbol"}
    (lib_block,) = (x for kind, x in parts if kind == "lib_symbols")
    libraries = {field(x, "symbol"): x for kind, x in children(lib_block) if kind == "symbol"}
    pins = pin_locations(symbols, libraries)
    labels = {at_coords(x)[:2]: x for kind, x in parts if kind == "label"}
    wires = {pos(a): (x, labels[pos(b)]) for kind, x in parts if kind == "wire"
             for a, b in [re.findall(r'\(xy ([^)]+)\)', x)]}
    ncs = {at_coords(x): x for kind, x in parts if kind == "no_connect"}
    require(wires.keys().isdisjoint(ncs) and set(pins.values()) == wires.keys() | ncs.keys()
            and len(pins) == len(wires) + len(ncs) and len(wires) == len(labels),
            "Expected the original one-label-per-pin channel schematic")
    return symbols, lib_block, libraries, pins, wires, ncs


def make_dc_sheet(original):
    sheet = original.replace('(project "FanARGB_Channel_LC"', f'(project "{DC_SCH}"')
    sheet = replace_once(sheet, "NotOnlyFans LC25 - repeated channel ECO", "NotOnlyFans LC25 - FAN1-4 (DC/PWM)")
    return replace_once(sheet, "LC 25 kHz / repeat CH01-08. PCB ref = channel number + schematic ref. Root not imported. Placement pending.",
                        "FAN1-4: unchanged LC25 power stage and pin-4 driver. PCB reference = channel number + sheet reference.")


def channel_net(ch, net):
    if net in {"", "GND", "+3V3_AUX", "+5V", "+12V"}:
        return net
    aliases = {"TACH": f"TACH_CH0{ch}", "ARGB_DATA": f"ARGB_DATA_CH0{ch}", "ARGB_OUT": f"Net{ch}J2_2"}
    return aliases.get(net, ch + net)


def pcb_pin_map(all_pads, refs):
    numbered = [((ref, pin), net) for ref in refs for pin, net in all_pads[ref] if pin]
    table = dict(numbered)
    require(len(table) == len(numbered), "Duplicate numbered pad in schematic scope")
    return table


def sch_property(name, value, x, y, *, hidden=False):
    return (f'(property "{name}" "{value}" (at {x} {y} 0) (effects (font (size 1 1))'
            + (' (hide yes)' if hidden else '') + '))')


def buffer_library():
    value, fp, _ = SHARED_PARTS[BUFFER]
    pin_rows = ("1", "3", "5", "9", "11", "13", "14", "7", "2", "4", "6", "8", "10", "12")
    pins = []
    for index, pin in enumerate(pin_rows):
        name, kind, _ = BUFFER_PINS[pin]
        left = index < 8
        x, y, angle = (-Decimal("10.16") if left else Decimal("10.16"),
                       Decimal("8.89") - Decimal("2.54") * (index if left else index - 8), 0 if left else 180)
        pins.append(f'(pin {kind} line (at {x} {y} {angle}) (length 2.54) '
                    f'(name "{name}" (effects (font (size 0.9 0.9)))) (number "{pin}" (effects (font (size 0.85 0.85)))))')
    return (f'(symbol "NOF_LC:{value}" (pin_names (offset 0.508)) (exclude_from_sim no) (in_bom yes) (on_board yes)\n'
            + '\n'.join([sch_property("Reference", "U", 0, "12.7"), sch_property("Value", value, 0, "-12.7"),
                         sch_property("Footprint", fp, 0, 0, hidden=True),
                         sch_property("Datasheet", DATASHEET, 0, 0, hidden=True)])
            + f'\n(symbol "{value}_0_1" (rectangle (start -7.62 10.16) (end 7.62 -10.16) '
              f'(stroke (width 0.254) (type default)) (fill (type background))))\n'
            + f'(symbol "{value}_1_1" ' + '\n'.join(pins) + '))')


def pin_stub(ref, pin, point, net, direction):
    x, y = point
    tag = f"sch/{ref}/{pin}"
    if not net:
        return [f'(no_connect (at {x} {y}) (uuid "{uid(tag + "/nc")}"))']
    end = x + direction * Decimal("3.81")
    angle, align = (180, "right") if direction < 0 else (0, "left")
    return [f'(wire (pts (xy {x} {y}) (xy {end} {y})) (stroke (width 0) (type default)) (uuid "{uid(tag + "/wire")}"))',
            f'(label "{net}" (at {end} {y} {angle}) (effects (font (size 0.9 0.9)) (justify {align} bottom)) '
            f'(uuid "{uid(tag + "/label")}"))']


def make_pwm_sheet(original):
    symbols, _, libraries, legacy_pins, wires, _ = schematic_parts(original)
    order = "J1 C1 R6 Q3 R10 R11 R12 R13 D3 D4 J2 R1 SJ1".split()
    require(set(order) == symbols.keys() - set(DC_STAGE + PWM_STAGE), "PWM sheet must cover every retained component")
    root = uid("sch/root")
    value, fp, _ = SHARED_PARTS[BUFFER]
    buffer_lib = buffer_library()
    buffer_id = field(buffer_lib, "symbol")
    lib_ids = {field(symbols[ref], "lib_id") for ref in order} | {"NOF_LC:C3"}
    used_libs = {key: lib for key, lib in libraries.items() if key in lib_ids}
    cap_value, cap_fp, _ = SHARED_PARTS[DECOUPLER]
    used_libs["NOF_LC:C3"] = replace_once(used_libs["NOF_LC:C3"], '"CH0603C"', f'"{cap_fp}"')
    used_libs["NOF_LC:C3"] = replace_once(used_libs["NOF_LC:C3"], '(property "Value" "100n"',
                                           f'(property "Value" "{cap_value}"')
    used_libs[buffer_id] = buffer_lib
    items = [f'(kicad_sch (version 20250114) (generator "eeschema") (uuid "{root}") (paper "A3")',
             '(title_block (title "NotOnlyFans LC25 - FAN5-8 PWM only") (rev "DRAFT") '
             '(comment 1 "Four physical channels and one shared buffer; NOT FOR FABRICATION"))',
             '(lib_symbols\n' + '\n'.join(used_libs.values()) + ')']

    def text(note, x, y):
        return (f'(text "{note}" (exclude_from_sim no) (at {x} {y} 0) (effects (font (size 1.5 1.5))) '
                f'(uuid "{uid("sch/text/" + note)}"))')

    def instance(ref):
        return f'(instances (project "{PWM_SCH}" (path "/{root}" (reference "{ref}") (unit 1))))'

    def move_symbol(old_ref, ref, x, y):
        symbol = symbols[old_ref]
        old_x, old_y, angle = at_coords(symbol)
        require(angle == 0, f"Unexpected PWM symbol rotation: {old_ref}")

        def translate(match):
            a, b, rotation = pos(match[1])
            return f'(at {a + x - old_x} {b + y - old_y} {rotation})'

        symbol = re.sub(r'\(at ([^)]+)\)', translate, symbol)
        symbol = re.sub(r'\(uuid "([^"]+)"\)', lambda m: f'(uuid "{uid(f"sch/{ref}/{m[1]}")}")', symbol)
        symbol = replace_once(symbol, f'(property "Reference" "{old_ref}"', f'(property "Reference" "{ref}"')
        old_instance = next(item for kind, item in children(symbol) if kind == "instances")
        return replace_once(symbol, old_instance, instance(ref))

    items.append(text("Shared open-drain PWM driver — GPIO HIGH releases; LOW sinks", 208, 19.05))
    buffer_x, cap_x, y = pos("166.37 245.11 39.37")
    buffer = [f'(symbol (lib_id "{buffer_id}") (at {buffer_x} {y} 0) (unit 1) (exclude_from_sim no) '
              f'(in_bom yes) (on_board yes) (dnp no) (uuid "{uid("sch/" + BUFFER)}")',
              sch_property("Reference", BUFFER, buffer_x, y - Decimal("12.7")),
              sch_property("Value", value, buffer_x, y + Decimal("12.7")),
              sch_property("Footprint", fp, buffer_x, y, hidden=True),
              sch_property("Datasheet", DATASHEET, buffer_x, y, hidden=True)]
    buffer.extend(f'(pin "{pin}" (uuid "{uid(f"sch/{BUFFER}/{pin}")}"))' for pin in BUFFER_PINS)
    buffer_symbol = '\n'.join(buffer + [instance(BUFFER) + ')'])
    cap = move_symbol("C3", DECOUPLER, cap_x, y)
    cap = replace_once(cap, '(property "Footprint" "CH0603C"', f'(property "Footprint" "{cap_fp}"')
    cap = replace_once(cap, '(property "Value" "100n"', f'(property "Value" "{cap_value}"')
    items.extend((buffer_symbol, cap))
    centers = {BUFFER: buffer_x, DECOUPLER: cap_x}
    shared_points = pin_locations({BUFFER: buffer_symbol, DECOUPLER: cap}, used_libs)
    for (ref, pin), point in shared_points.items():
        items.extend(pin_stub(ref, pin, point, SHARED_PADS[ref][pin], -1 if point[0] < centers[ref] else 1))
    for index, ch in enumerate(PWM_ONLY):
        x = Decimal("57.15") + Decimal("101.6") * index
        items.append(text(f"FAN{ch} — 4-wire PWM only", x, "66.04"))
        for row, old_ref in enumerate(order):
            ref = ch + old_ref
            y = Decimal("78.74") + Decimal("12.7") * row
            symbol = move_symbol(old_ref, ref, x, y)
            items.append(symbol)
            for (_, pin), point in pin_locations({ref: symbol}, used_libs).items():
                _, label = wires[legacy_pins[old_ref, pin]]
                net = "+12V" if (old_ref, pin) == ("J1", "2") else channel_net(ch, field(label, "label"))
                items.extend(pin_stub(ref, pin, point, net, -1 if point[0] < x else 1))
    items.append('(sheet_instances (path "/" (page "1"))))')
    return '\n'.join(items) + '\n'


def schematic_channel(sch):
    _, _, _, pins, wires, _ = schematic_parts(sch)
    return {pin: field(wires[point][1], "label") if point in wires else "" for pin, point in pins.items()}


def verify_cli_xml(filename, expected):
    """Independently verify the native KiCad netlist export (including NC pins)."""
    root = ET.parse(filename).getroot()
    actual = {}
    seen_names = set()
    for net in root.findall("./nets/net"):
        name = net.attrib["name"].removeprefix("/")
        require(name not in seen_names, f"Duplicate KiCad net name in {filename}: {name}")
        seen_names.add(name)
        nodes = net.findall("node")
        for node in nodes:
            pin = (node.attrib["ref"], node.attrib["pin"])
            require(pin not in actual, f"Duplicate pin in {filename}: {pin}")
            electrical_type, *flags = node.attrib["pintype"].split("+")
            is_nc = "no_connect" in flags
            require(is_nc == name.startswith("unconnected-") and (not is_nc or len(nodes) == 1),
                    f"Unexpected NC topology in {filename}: {pin} / {name}")
            actual[pin] = "" if is_nc else name
            if pin[0] == BUFFER and (BUFFER, "14") in expected:
                function, kind, _ = BUFFER_PINS[pin[1]]
                # Newer KiCad XML appends the physical pin number to the function.
                exported = node.attrib["pinfunction"]
                require(exported in (function, f"{function}_{pin[1]}") and electrical_type == kind,
                        f"KiCad buffer pin function/type mismatch: {pin} ({exported}, {electrical_type})")
    components = root.findall("./components/comp")
    refs = {x.attrib["ref"]: x for x in components}
    require(len(refs) == len(components) and refs.keys() == {ref for ref, _ in expected},
            f"KiCad component mismatch: {filename}")
    require(actual == expected, f"KiCad pin/net mismatch: {filename}: {actual.items() ^ expected.items()}")
    if (BUFFER, "14") in expected:
        for ref, (value, fp, _) in SHARED_PARTS.items():
            require((refs[ref].findtext("value"), refs[ref].findtext("footprint")) == (value, fp),
                    f"KiCad value/footprint mismatch: {ref}")
    return actual


def source(name):
    data = (LC25 / name).read_bytes()
    require(sha256(data).hexdigest() == SOURCES[name], f"Unexpected LC25 source revision: {name}")
    return data.decode()


def build(netlists):
    board, before, after, before_pads, after_pads, removed = make_board(source(SOURCE_BOARD))
    board = apply_placement(board, footprints(board))
    placed = footprints(board)
    original_sheet = source(SOURCE_SCH)
    dc, pwm = make_dc_sheet(original_sheet), make_pwm_sheet(original_sheet)
    dc_nets, pwm_nets = map(schematic_channel, (dc, pwm))
    pwm_refs = {ref for ref in after if re.match(r"^[5-8][A-Z]", ref)} | SHARED_PARTS.keys()
    pwm_pcb = pcb_pin_map(after_pads, pwm_refs)
    require(pwm_nets == pwm_pcb, f"Schematic / PCB parity failure for FAN5-8: {pwm_nets.items() ^ pwm_pcb.items()}")
    if netlists:
        dc_nets = verify_cli_xml(netlists[0], dc_nets)
        verify_cli_xml(netlists[1], pwm_pcb)
    for ch in DC_PWM:
        refs = {ref for ref in after if re.match(ch + r"[A-Z]", ref)}
        physical_dc = {(ch + ref, pin): channel_net(ch, net) for (ref, pin), net in dc_nets.items()}
        require(pcb_pin_map(after_pads, refs) == physical_dc, f"Schematic / PCB parity failure for FAN{ch}")

    csv_text = StringIO(newline="")
    writer = csv.writer(csv_text, lineterminator="\n")
    writer.writerow(("channel", "reference", "value", "pad", "net"))
    for ref in sorted(after, key=lambda ref: re.split(r"(\d+)", ref)):
        if re.match(r"[1-8][A-Z]", ref) or ref in SHARED_PARTS:
            value = field(after[ref], 'property "Value"')
            channel = "5-8 shared" if ref in SHARED_PARTS else ref[0]
            writer.writerows((channel, ref, value, pin, net) for pin, net in after_pads[ref] if pin)

    def counts(fp, pp):
        return {"footprints": len(fp), "pads_including_mechanical": sum(map(len, pp.values())),
                "named_nets": len({net for pins in pp.values() for _, net in pins if net}),
                "footprints_with_native_dnp_flag": sum(bool(re.search(r'\(attr [^)]*\bdnp\b', x)) for x in fp.values())}

    report = {
        "status": "UNROUTED_NOT_FOR_FABRICATION",
        "source_sha256": SOURCES,
        "source_counts": counts(before, before_pads),
        "variant_counts": counts(after, after_pads),
        "removed_footprints": removed,
        "shared_pwm_replacement": {
            "removed_footprints": [ch + ref for ch in PWM_ONLY for ref in PWM_STAGE],
            "added_footprints": {ref: {"value": value, "footprint": fp, "side": "F.Cu",
                                       "position_mm": list(map(float, footprint_pose(placed[ref])[:2])),
                                       "pad_nets": dict(after_pads[ref])}
                                 for ref, (value, fp, _) in SHARED_PARTS.items()},
            "datasheet": DATASHEET,
        },
        "removed_named_nets": [ch + net for ch in PWM_ONLY for net in DELETED_NETS],
        "changed_pads": {ch + "J1.2": {"old": ch + "FAN_VOUT", "new": "+12V"} for ch in PWM_ONLY},
        "shared_rail": {"net": "+12V", "input": ["J1.13", "J1.14", "J1.15"],
                        "bulk_capacitor": "C2", "onboard_series_protection_on_rail": False},
        "channel_schematics": {
            DC_SCH + ".kicad_sch": {"representative_of": [1, 2, 3, 4]},
            PWM_SCH + ".kicad_sch": {"physical_channels": [5, 6, 7, 8], "shared_refs": list(SHARED_PARTS)},
        },
        "checks": ["Placement overlays the audited prior mixed circuit without changing pad nets",
                   "Original connector footprints fixed; repeated placements with local DC overrides",
                   "Outline and all non-placement board objects unchanged",
                   "All eight channel pad/net maps and the two shared parts match the scoped native schematics",
                   "PWM inputs retain the original MCU and R6 endpoints; outputs connect only to matching J1.4 pads",
                   "No tracks, vias, arcs or zones; no root schematic or hardware qualification"],
    }
    return {SOURCE_BOARD: board, DC_SCH + ".kicad_sch": dc, PWM_SCH + ".kicad_sch": pwm,
            "channel-pad-netlist.csv": csv_text.getvalue(), "eco-report.json": json.dumps(report, indent=2) + "\n"}, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    variant = parser.add_mutually_exclusive_group()
    variant.add_argument("--extended", action="store_true", help="Generate the separate ears PCB only")
    variant.add_argument("--rectangular", action="store_true", help="Generate the separate rectangular PCB only")
    parser.add_argument("--check", action="store_true", help="Verify existing outputs instead of writing them")
    parser.add_argument("--netlists", nargs=2, type=Path, metavar=("DC_PWM_XML", "PWM_ONLY_XML"),
                        help="Also verify independently exported KiCad XML for each schematic against the PCB")
    args = parser.parse_args()
    compact_dir = LC25 / "mixed-4x4"
    default = RECTANGULAR_DIR if args.rectangular else EXTENDED_DIR if args.extended else compact_dir
    out = args.out or default
    require(out.resolve() not in {LC25, compact_dir, EXTENDED_DIR, RECTANGULAR_DIR} - {default},
            "Refusing to overwrite another LC25 variant's sources")
    artifacts, report = build(args.netlists)
    if args.extended or args.rectangular:
        compact = artifacts[SOURCE_BOARD]
        extended = build_extended(compact)
        before, after = map(footprints, (compact, extended))
        require(all(after[ref] == before[ref] for ref in CONNECTORS), "Connector overlay changed")
        artifacts = rectangular_artifacts(extended) if args.rectangular else {
            SOURCE_BOARD: extended, "NotOnlyFans.kicad_dru": MOUNT_RULES}
    outputs = {name: text.encode() for name, text in artifacts.items()}
    if args.rectangular:
        for name, digest in RECTANGULAR_MODEL_ASSETS.items():
            path = f'models/{name}'
            data = (RECTANGULAR_DIR / path).read_bytes()
            require(sha256(data).hexdigest() == digest, f'Unexpected KiCad model asset revision: {path}')
            if args.check or out.resolve() != RECTANGULAR_DIR:
                outputs[path] = data
    for name, data in outputs.items():
        output = out / name
        if args.check:
            require(output.read_bytes() == data, f"Generated artifact differs: {output}")
        else:
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(data)
    counts = report["variant_counts"]
    if args.extended or args.rectangular:
        counts = {**counts, "footprints": counts["footprints"] + 4,
                  "pads_including_mechanical": counts["pads_including_mechanical"] + 4}
    print(json.dumps(counts))


if __name__ == "__main__":
    main()
