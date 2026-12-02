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
from uuid import NAMESPACE_URL, uuid5
import xml.etree.ElementTree as ET

LC25 = Path(__file__).resolve().parent
SOURCE_BOARD = "NotOnlyFans.kicad_pcb"
SOURCE_SCH = "FanARGB_Channel_LC.kicad_sch"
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
                                       "position_mm": list(map(float, xy.split())), "pad_nets": dict(after_pads[ref])}
                                 for ref, (value, fp, xy) in SHARED_PARTS.items()},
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
        "checks": ["All retained footprint bytes preserved except the four J1 pad 2 net fields",
                   "All non-footprint objects preserved except two draft captions; Edge.Cuts unchanged",
                   "All eight channel pad/net maps and the two shared parts match the scoped native schematics",
                   "PWM inputs retain the original MCU and R6 endpoints; outputs connect only to matching J1.4 pads",
                   "No tracks, vias, arcs or zones; no root schematic or hardware qualification"],
    }
    return {SOURCE_BOARD: board, DC_SCH + ".kicad_sch": dc, PWM_SCH + ".kicad_sch": pwm,
            "channel-pad-netlist.csv": csv_text.getvalue(), "eco-report.json": json.dumps(report, indent=2) + "\n"}, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=LC25 / "mixed-4x4")
    parser.add_argument("--check", action="store_true", help="Verify existing outputs instead of writing them")
    parser.add_argument("--netlists", nargs=2, type=Path, metavar=("DC_PWM_XML", "PWM_ONLY_XML"),
                        help="Also verify independently exported KiCad XML for each schematic against the PCB")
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
