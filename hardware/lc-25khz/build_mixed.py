#!/usr/bin/env python3
"""Derive the unrouted 4+4 draft from the checked-in, placed eight-LC board."""
import argparse
import csv
from decimal import Decimal
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

LC25 = Path(__file__).resolve().parent
SOURCE_BOARD = "NotOnlyFans.kicad_pcb"
SOURCE_SCH = "FanARGB_Channel_LC.kicad_sch"
DC_SCH = "FanARGB_Channel_DC_PWM"
PWM_SCH = "FanARGB_Channel_PWM_Only"
SOURCES = {
    SOURCE_BOARD: "ed1623b9f2e75971f5f1f2cbf4c39830001a413741ce4c2988a502fbae852a94",
    SOURCE_SCH: "611d39c4ae25553bd7c132d00e26ba3530f509d338cdcd07fef7b4e8b5fd8cd2",
}
REMOVED = "C2 C4 C5 C6 C7 D1 D2 D5 JP1 L1 Q1 Q2 R2 R3 R4 R5 R14 R15 U2".split()
DELETED_NETS = "DB DRV_IN DRV_OUT FAN_SW FAN_VOUT GATE".split()
PWM_ONLY = "5678"
CHANNELS = "1234" + PWM_ONLY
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


def make_board(original):
    before = footprints(original)
    removed = [ch + ref for ch in PWM_ONLY for ref in REMOVED]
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

    after = footprints(board)
    require(after.keys() == before.keys() - set(removed), "Unexpected output footprint references")
    for ref, item in after.items():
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


def make_sheet(original, pwm_only):
    if pwm_only:
        symbols, lib, libraries, pins, wires, ncs = schematic_parts(original)
        items = set()
        for ref in REMOVED:
            symbol = symbols[ref]
            items.add(symbol)
            lib = replace_once(lib, libraries[field(symbol, "lib_id")] + "\n", "")
            for pin, point in pins.items():
                if pin[0] == ref:
                    items.update(wires[point] if point in wires else [ncs[point]])
        sheet = replace_once(original, next(x for k, x in children(original) if k == "lib_symbols"), lib)
        # The first wire/label lines carry indentation; preserve only the retained expressions.
        for item in items:
            sheet = replace_once(sheet, item + "\n", "")
        _, label = wires[pins["J1", "2"]]
        sheet = replace_once(sheet, label, replace_once(label, '(label "FAN_VOUT"', '(label "+12V"'))
        name = PWM_SCH
        title = "NotOnlyFans LC25 - FAN5-8 (4-wire PWM only)"
        note = "FAN5-8: J1.2 to shared +12V (SATA J1.13-15 on PCB); J1.4 open collector. No DC speed control."
    else:
        sheet = original
        name = DC_SCH
        title = "NotOnlyFans LC25 - FAN1-4 (DC/PWM)"
        note = "FAN1-4: unchanged LC25 power stage and pin-4 driver. PCB reference = channel number + sheet reference."
    sheet = sheet.replace('(project "FanARGB_Channel_LC"', f'(project "{name}"')
    sheet = replace_once(sheet, "NotOnlyFans LC25 - repeated channel ECO", title)
    sheet = replace_once(sheet, "LC 25 kHz / repeat CH01-08. PCB ref = channel number + schematic ref. Root not imported. Placement pending.", note)
    return sheet


def pcb_channel(all_pads, ch):
    aliases = {f"TACH_CH0{ch}": "TACH", f"ARGB_DATA_CH0{ch}": "ARGB_DATA", f"Net{ch}J2_2": "ARGB_OUT"}
    table = {(ref[1:], pin): aliases.get(net, net.removeprefix(ch))
             for ref, pp in all_pads.items() if re.match(ch + r"[A-Z]", ref) for pin, net in pp if pin}
    require(len(table) == sum(bool(pin) for ref, pp in all_pads.items() if re.match(ch + r"[A-Z]", ref)
                              for pin, _ in pp), f"Duplicate numbered pad in channel {ch}")
    return table


def schematic_channel(sch):
    _, _, _, pins, wires, _ = schematic_parts(sch)
    return {pin: field(wires[point][1], "label") if point in wires else "" for pin, point in pins.items()}


def verify_cli_xml(filename, expected):
    """Independently verify the native KiCad netlist export (including NC pins)."""
    root = ET.parse(filename).getroot()
    actual = {}
    for net in root.findall("./nets/net"):
        name = net.attrib["name"]
        for node in net.findall("node"):
            pin = (node.attrib["ref"], node.attrib["pin"])
            require(pin not in actual, f"Duplicate pin in {filename}: {pin}")
            actual[pin] = "" if "no_connect" in node.attrib["pintype"] else name.removeprefix("/")
    refs = {x.attrib["ref"] for x in root.findall("./components/comp")}
    require(refs == {ref for ref, _ in expected}, f"KiCad component mismatch: {filename}")
    require(actual == expected, f"KiCad pin/net mismatch: {filename}: {actual.items() ^ expected.items()}")


def source(name):
    data = (LC25 / name).read_bytes()
    require(sha256(data).hexdigest() == SOURCES[name], f"Unexpected LC25 source revision: {name}")
    return data.decode()


def build(netlists):
    board, before, after, before_pads, after_pads, removed = make_board(source(SOURCE_BOARD))
    original_sheet = source(SOURCE_SCH)
    dc, pwm = [make_sheet(original_sheet, mode) for mode in (False, True)]
    dc_nets, pwm_nets = map(schematic_channel, (dc, pwm))
    for ch in CHANNELS:
        require(pcb_channel(after_pads, ch) == (pwm_nets if ch in PWM_ONLY else dc_nets),
                f"Schematic / PCB parity failure for FAN{ch}")
    if netlists:
        for filename, expected in zip(netlists, (dc_nets, pwm_nets), strict=True):
            verify_cli_xml(filename, expected)

    csv_text = StringIO(newline="")
    writer = csv.writer(csv_text, lineterminator="\n")
    writer.writerow(("channel", "reference", "value", "pad", "net"))
    for ref in sorted(after, key=lambda ref: re.split(r"(\d+)", ref)):
        if re.match(r"[1-8][A-Z]", ref):
            value = field(after[ref], 'property "Value"')
            writer.writerows((ref[0], ref, value, pin, net) for pin, net in after_pads[ref] if pin)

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
        "removed_named_nets": [ch + net for ch in PWM_ONLY for net in DELETED_NETS],
        "changed_pads": {ch + "J1.2": {"old": ch + "FAN_VOUT", "new": "+12V"} for ch in PWM_ONLY},
        "shared_rail": {"net": "+12V", "input": ["J1.13", "J1.14", "J1.15"],
                        "bulk_capacitor": "C2", "onboard_series_protection_on_rail": False},
        "channel_schematics": {DC_SCH + ".kicad_sch": [1, 2, 3, 4], PWM_SCH + ".kicad_sch": [5, 6, 7, 8]},
        "checks": ["All retained footprint bytes preserved except the four J1 pad 2 net fields",
                   "All non-footprint objects preserved except two draft captions; Edge.Cuts unchanged",
                   "All eight channel pad/net maps match their respective native channel sheet",
                   "No tracks, vias, arcs or zones; no root schematic or hardware qualification"],
    }
    return {SOURCE_BOARD: board, DC_SCH + ".kicad_sch": dc, PWM_SCH + ".kicad_sch": pwm,
            "channel-pad-netlist.csv": csv_text.getvalue(), "eco-report.json": json.dumps(report, indent=2) + "\n"}, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=LC25 / "mixed-4x4")
    parser.add_argument("--check", action="store_true", help="Verify existing outputs instead of writing them")
    parser.add_argument("--netlists", nargs=2, type=Path, metavar=("DC_PWM_XML", "PWM_ONLY_XML"),
                        help="Also verify independent KiCad XML netlists from the two generated channel sheets")
    args = parser.parse_args()
    require(args.out.resolve() != LC25, "Refusing to overwrite legacy LC25 sources")
    artifacts, report = build(args.netlists)
    if not args.check:
        args.out.mkdir(parents=True, exist_ok=True)
    for name, text in artifacts.items():
        output = args.out / name
        if args.check:
            require(output.read_bytes() == text.encode(), f"Generated artifact differs: {output}")
        else:
            output.write_bytes(text.encode())
    print(json.dumps(report["variant_counts"]))


if __name__ == "__main__":
    main()
