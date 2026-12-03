"""Generate the rounded LC25 board's two native ink layers; all distances are mm."""
from collections import defaultdict
from dataclasses import dataclass
from math import ceil, floor, hypot
import re

from build_mixed import CONNECTORS, at_coords, children, field, footprints, replace_once, require, uid
from check_mixed_placement import bounds, corners, envelope, numbers, rounded_outline, rounded_setback, transform, world


CHANNEL_PITCH = 24.35
HALF_FRAME = 11.4
DC_CENTER = 111.8611
PWM_CENTER = 112.0911


@dataclass(frozen=True)
class Ink:
    reference: float = 0.85
    compact: float = 0.80
    text_stroke: float = 0.15
    line_stroke: float = 0.20
    gap: float = 0.22
    edge: float = 0.45


def expand(box, d):
    x, y, u, v = box
    return x-d, y-d, u+d, v+d


def overlap(a, b):
    return all(a[i] < b[i+2] and b[i] < a[i+2] for i in (0, 1))


def text_box(text, x, y, angle, size, stroke):
    # Conservative centered KiCad stroke-font envelope for the uppercase ASCII used here.
    w = (len(text)*1.02*size + stroke)/2
    h = (.45 if is_port_header(text) else .60)*size + stroke/2
    if angle:
        w, h = h, w
    return x-w, y-h, x+w, y+h


def is_port_header(text):
    # Plain uppercase/digit glyphs; no punctuation, accents or descenders.
    return re.fullmatch(r'(FAN|ARGB)[1-8]', text) is not None


def port_center(ch):
    return (DC_CENTER if ch <= 4 else PWM_CENTER) + ((ch-1) % 4)*CHANNEL_PITCH


class Artwork:
    def __init__(self, board, ink):
        self.ink = ink
        self.contour, _ = rounded_outline(board)
        self.items = footprints(board)
        self.line_obstacles = defaultdict(list)
        self.grid = defaultdict(list)
        self.port_overhangs = defaultdict(list)
        self.parts, self.pins, self.refs, self.strokes, self.markers = {}, {}, {}, {}, {}
        self.labels = {}
        self.legend = {}
        self.added = []
        for ref, fp in self.items.items():
            self.reserve_footprint(ref, fp)
        for kind, expr in children(board):
            if kind == 'zone':
                polygon = dict(children(expr))['polygon']
                pts = dict(children(polygon))['pts']
                reserve = bounds(numbers(xy) for _, xy in children(pts))
                for side in 'FB':
                    self.reserve(side, reserve)

    @staticmethod
    def cells(side, box):
        x, y, u, v = (floor(n/4) for n in box)
        return ((side, i, j) for i in range(x, u+1) for j in range(y, v+1))

    def reserve(self, side, box, *, paint_under=False):
        if not paint_under:
            self.line_obstacles[side].append(box)
        for cell in self.cells(side, box):
            self.grid[cell].append(box)

    def reserve_footprint(self, ref, fp):
        side, body, *_ = envelope(ref, fp)
        loc = tuple(map(float, at_coords(dict(children(fp))['at'])))
        x, y = loc[:2]
        angle = loc[2] if len(loc) == 3 else 0
        self.parts[ref] = (side, body, x, y)
        # Channel borders may pass below port overhangs, but never through mask,
        # inherited ink or the shared reserves.
        self.reserve(side, body, paint_under=(ref[0].isdigit() or ref in CONNECTORS and ref != 'J1'))
        if re.fullmatch(r'[1-4]J[12]', ref):
            for cell in self.cells(side, body):
                self.port_overhangs[cell].append(body)
        for kind, expr in children(fp):
            f = dict(children(expr))
            if kind == 'pad':
                pin = field(expr, 'pad')
                u, v, *a = numbers(f['at'])
                px, py = world(x, y, angle, u, v)
                w, h = numbers(f['size'])
                margin = max(0, numbers(f.get('solder_mask_margin', '(x 0)'))[0])
                box = transform(expand((-w/2, -h/2, w/2, h/2), margin), px, py, a[0] if a else 0)
                for face in 'FB':
                    if f'"{face}.Mask"' in f['layers'] or '"*.Mask"' in f['layers']:
                        self.reserve(face, box)
                if ref in CONNECTORS and pin == ('A1' if ref == 'J4' else '1'):
                    self.pins[ref] = px, py
            if kind == 'zone':  # ESP32 rule uses absolute board coordinates.
                pts = dict(children(f['polygon']))['pts']
                for face in 'FB':
                    self.reserve(face, bounds(numbers(xy) for _, xy in children(pts)))
            if f.get('layer') != f'(layer "{side}.SilkS")' or not kind.startswith('fp_'):
                continue
            w, = numbers(dict(children(f['stroke']))['width'])
            if kind == 'fp_circle':
                u, v = numbers(f['center'])
                r = hypot(u-numbers(f['end'])[0], v-numbers(f['end'])[1])
                local = (u-r, v-r, u+r, v+r)
            elif kind == 'fp_arc':
                # The lone legacy arc is within the footprint body envelope.
                local = bounds(numbers(f[k]) for k in ('start', 'mid', 'end'))
                local = expand(local, hypot(local[2]-local[0], local[3]-local[1])/2)
            elif kind == 'fp_poly':
                local = bounds(numbers(point) for k, shape in children(f['pts'])
                               for point in ([shape] if k == 'xy' else [e for _, e in children(shape)]))
            else:
                require(kind in ('fp_line', 'fp_rect'), f'Unexpected silk primitive: {kind}')
                local = bounds(numbers(f[k]) for k in ('start', 'end'))
            self.reserve(side, transform(expand(local, w/2), x, y, angle))

    def clear(self, side, box, *, under_ports=False):
        padded = expand(box, self.ink.gap)
        return (not any(overlap(padded, b) for cell in self.cells(side, padded) for b in self.grid[cell]
                        if not (under_ports and b in self.port_overhangs[cell]))
                and all(rounded_setback(p, self.contour) >= self.ink.edge for p in corners(box)))

    def try_text(self, key, label, side, x, y, angle=0, size=None, *, under_ports=False):
        x, y = round(x, 4), round(y, 4)
        size = size or self.ink.reference
        box = text_box(label, x, y, angle, size, self.ink.text_stroke)
        if not self.clear(side, box, under_ports=under_ports):
            return None
        mirror = ' (justify mirror)' if side == 'B' else ''
        self.added.append(f'(gr_text "{label}" (at {x:.4f} {y:.4f} {angle}) (layer "{side}.SilkS") '
                          f'(uuid "{art_id(key)}") (effects (font (size {size} {size}) '
                          f'(thickness {self.ink.text_stroke})){mirror}))')
        self.reserve(side, box)
        self.labels[key] = (label, side, x, y, angle, size)
        return (x, y, angle, size)

    def nearby(self, key, label, side, x, y, radius, size, *, rotate=False, rank=None):
        steps = ceil(radius/.25)
        candidates = ((i*.25, j*.25, a) for i in range(-steps, steps+1) for j in range(-steps, steps+1)
                      if hypot(i*.25, j*.25) <= radius for a in ((0, 90) if rotate else (0,)))
        if rank is None:
            rank = lambda p: (hypot(p[0], p[1]) + (1 if p[2] else 0), abs(p[0]), p[1], p[0])
        for dx, dy, angle in sorted(candidates, key=rank):
            if found := self.try_text(key, label, side, x+dx, y+dy, angle, size):
                return found
        return None

    def whole_rule(self, key, side, start, end):
        axis = 0 if start[1] == end[1] else 1
        fixed = start[1-axis]
        a, b = start[axis], end[axis]
        require(fixed == end[1-axis] and a < b, f'Invalid straight stroke: {key}')
        x, y, u, v = (round(n, 4) for n in (*start, *end))
        box = expand((x, y, u, v), self.ink.line_stroke/2)
        require(all(rounded_setback(p, self.contour) >= self.ink.edge for p in corners(box)),
                f'Stroke beyond safe outline: {key}')
        require(not any(overlap(expand(box, self.ink.gap), obstacle) for obstacle in self.line_obstacles[side]),
                f'Blocked silk rule: {key}')
        self.added.append(f'(gr_line (start {x:.4f} {y:.4f}) (end {u:.4f} {v:.4f}) '
                          f'(stroke (width {self.ink.line_stroke}) (type solid)) '
                          f'(layer "{side}.SilkS") (uuid "{art_id(f"{key}/0")}"))')
        self.strokes[key] = {'axis': 'X' if axis == 0 else 'Y', 'fixed': fixed,
                             'nominal': [a, b], 'kept': [(a, b)]}
        self.reserve(side, box, paint_under=True)


def art_id(key):
    return str(uid('rectangular/ink/' + key))


def channel_art(art):
    # Deliberately open frames at the ports, not outlines of the entire circuits.
    # Each bank uses one template: cap Y, outer-return end, divider end, header Y.
    for side, first, cap, end, divider, baseline in (
            ('F', 1, 138.85, 135.05, 133.25, 137.25),
            ('F', 5, 71.15, 75.25, 81.85, 81.90),
            ('B', 1, 139.35, 138.25, 134.70, 138.48),
            ('B', 5, 71.15, 78.15, 78.15, 75.55)):
        for ch in range(first, first+4):
            key = f'{side}/CH{ch}'
            mid = port_center(ch)
            left, right = mid-HALF_FRAME, mid+HALF_FRAME
            art.whole_rule(f'{key}/cap', side, (left, cap), (right, cap))
            for name, x, stop in [('left', left, end), ('right', right, end), ('FAN-ARGB', mid, divider)]:
                a, b = sorted((cap, stop))
                art.whole_rule(f'{key}/{name}', side, (x, a), (x, b))
            for name, x in [('FAN', mid-HALF_FRAME/2), ('ARGB', mid+HALF_FRAME/2)]:
                label = f'{name}{ch}'
                # Front DC ink is under the mating overhang on the bare board.
                require(art.try_text(f'{key}/{label}', label, side, x, baseline, size=1.0,
                                     under_ports=side == 'F' and first == 1),
                        f'Blocked silk header: {side}:{label}')


def dc_connector_references(art):
    # Put the literal connector refs on the same centerlines as the front DC headers.
    for ch in range(1, 5):
        for port, sign in [(1, -1), (2, 1)]:
            ref = f'{ch}J{port}'
            where = art.try_text(f'ref/{ref}', ref, 'F', port_center(ch)+sign*HALF_FRAME/2, 135.55,
                                 under_ports=True)
            require(where, f'Blocked front DC connector reference: {ref}')
            art.refs[ref] = ('F', *where)


def place_references(art):
    dc_connector_references(art)
    groups = defaultdict(list)
    for ref, (side, body, x, y) in art.parts.items():
        if ref in art.refs:
            continue
        bank = ('DC' if ref[0] in '1234' else 'PWM') if ref[0].isdigit() else 'shared'
        groups[(side, bank, ref if bank == 'shared' else ref[1:])].append((ref, body, x, y))
    # Do the crowded electronics before mounts and tall/easy parts; use a shared
    # local offset for repeated cells wherever all members can accommodate it.
    deferred = []
    def group_priority(item):
        (side, _, _), group = item
        # A few tight passives otherwise lose their only nearby slot to a
        # neighboring, more flexible reference in the repeated DC cells.
        local_counts = []
        for ref, body, _, _ in group:
            cx, cy = (body[0]+body[2])/2, (body[1]+body[3])/2
            local_counts.append(sum(art.clear(side, text_box(ref, cx+dx, cy+dy, a, art.ink.compact,
                                                            art.ink.text_stroke))
                                    for dx in (-2.5, -1.5, 0, 1.5, 2.5) for dy in (-2.5, -1.5, 0, 1.5, 2.5)
                                    for a in (0, 90)))
        is_large = min((b[2]-b[0])*(b[3]-b[1]) for _, b, _, _ in group) > 10
        return is_large, min(local_counts), item[0]
    for (side, _, _), group in sorted(groups.items(), key=group_priority):
        group.sort()
        _, b, x, y = group[0]
        center = (b[0]+b[2])/2-x, (b[1]+b[3])/2-y
        common = None
        if len(group) > 1:
            options = sorted(((i*.25+center[0], j*.25+center[1], a, size) for i in range(-18, 19)
                              for j in range(-16, 17) for a in (0, 90)
                              for size in (art.ink.reference, art.ink.compact)),
                             key=lambda p: (hypot(p[0]-center[0], p[1]-center[1])+(1 if p[2] else 0)
                                            + (.35 if p[3] == art.ink.compact else 0),
                                            abs(p[0]-center[0]), p[1], p[0]))
            for dx, dy, a, size in options:
                if all(art.clear(side, text_box(ref, round(x+dx, 4), round(y+dy, 4), a, size,
                                               art.ink.text_stroke)) for ref, _, x, y in group):
                    common = dx, dy, a, size
                    break
        for ref, body, x, y in group:
            if common:
                dx, dy, a, size = common
                found = art.try_text(f'ref/{ref}', ref, side, x+dx, y+dy, a, size)
            else:
                cx, cy = (body[0]+body[2])/2, (body[1]+body[3])/2
                near = lambda p: (hypot(p[0], p[1]) + (1 if p[2] else 0), abs(p[0]), p[1], p[0])
                near_body = lambda p: (hypot(max(abs(p[0])-(body[2]-body[0])/2, 0),
                                             max(abs(p[1])-(body[3]-body[1])/2, 0)) + (.55 if p[2] else 0),
                                       *near(p))
                radius = hypot(body[2]-body[0], body[3]-body[1])/2 + 3.5
                found = (art.nearby(f'ref/{ref}', ref, side, cx, cy, min(radius, 4.5), art.ink.reference,
                                    rotate=True, rank=near_body)
                         or art.nearby(f'ref/{ref}', ref, side, cx, cy, radius, art.ink.compact,
                                       rotate=True, rank=near_body))
            if found:
                art.refs[ref] = (side, *found)
                if hypot(max(body[0]-found[0], found[0]-body[2], 0),
                         max(body[1]-found[1], found[1]-body[3], 0)) > 3.8:
                    art.legend[ref] = (side, x, y)
            else:
                deferred.append((ref, side, x, y))
    for ref, side, x, y in sorted(deferred):
        found = art.nearby(f'ref/{ref}', ref, side, x, y, 12, art.ink.compact, rotate=True)
        if not found:
            anchor_y = (101 if y > 100 else 99) if side == 'B' else 91
            found = art.nearby(f'ref/{ref}', ref, side, x, anchor_y, 10, art.ink.compact)
        require(found, f'No collision-free legend text for {ref} ({side})')
        art.refs[ref] = (side, *found)
        art.legend[ref] = (side, x, y)


def rectangular_art(board, ink=Ink()):
    """Return rendered artwork and a machine-readable inventory (no routing edits)."""
    art = Artwork(board, ink)
    channel_art(art)
    for ref in sorted(art.pins):
        px, py = art.pins[ref]
        for side in ('F', 'B') if ref != 'J1' and ref != 'J4' else ('F',):
            key = f'{side}/pin/{ref}'
            if side == 'F' and re.fullmatch(r'[1-4]J[12]', ref):
                dx = -1.74 if ref.endswith('1') else 1.74
                where = art.try_text(key, '1', side, px+dx, py-.75, size=ink.compact, under_ports=True)
            else:
                where = art.nearby(key, 'A1' if ref == 'J4' else '1', side, px, py, 2.9, ink.compact)
            require(where, f'Blocked pin-one marker: {key}')
            art.markers[side, ref] = where
    for label, x, y, bar in [('SATA IN', 106.7, 100.8, 102.25), ('PC', 199.5, 83.9, 85.35),
                             ('USB-C', 199.5, 98.0, 96.55), ('TEMP', 199.5, 123.1, 124.55),
                             ('ESP32', 156.8, 93.75, 92.35), ('BOOT', 120.4, 100, None),
                             ('FAN5-8 PWM', 111, 87, None), ('FAN1-4 DC/PWM', 111, 110.6, None)]:
        if bar is not None:
            art.whole_rule(f'F/block/{label}', 'F', (x-1.7, bar), (x+1.7, bar))
        require(art.try_text(f'F/label/{label}', label, 'F', x, y, size=.9), f'Blocked front label: {label}')
    for label, x, y in [('FAN5-8 PWM', 149, 96.9), ('DNP: 1R15-4R15', 179.5, 100.2),
                        ('FAN1-4 DC/PWM', 149, 100.2), ('SEE REF MAP', 118.5, 100.2)]:
        require(art.try_text(f'B/label/{label}', label, 'B', x, y, size=.9), f'Blocked back label: {label}')
    place_references(art)

    # Replace legacy board text as ink, but keep all reference properties (for
    # selection/netlists), merely hiding the old SilkS instances to avoid duplicates.
    for kind, expr in children(board):
        if kind == 'gr_text' and field(expr, 'layer') in ('F.SilkS', 'B.SilkS'):
            board = replace_once(board, '\n\t' + expr, '')
    for ref, fp in art.items.items():
        for kind, expr in children(fp):
            if kind == 'property' and field(expr, kind) == 'Reference' and field(expr, 'layer').endswith('.SilkS'):
                changed = expr if '(hide yes)' in expr else re.sub(r'(\(layer "[FB]\.SilkS"\))', r'\1 (hide yes)', expr)
                if changed != expr:
                    board = replace_once(board, fp, replace_once(fp, expr, changed))
    return board[:-2] + '\t' + '\n\t'.join(art.added) + '\n)\n', art


def reference_map(art):
    """Locate distant printed refs by exact saved footprint and ink anchors."""
    rows = ['reference\tface\tfootprint_x_mm\tfootprint_y_mm\tsilk_x_mm\tsilk_y_mm\tsilk_angle_deg']
    for ref, (side, x, y) in sorted(art.legend.items()):
        _, sx, sy, angle, _ = art.refs[ref]
        rows.append(f'{ref}\t{side}\t{x:.4f}\t{y:.4f}\t{sx:.4f}\t{sy:.4f}\t{angle}')
    return '\n'.join(rows) + '\n'
