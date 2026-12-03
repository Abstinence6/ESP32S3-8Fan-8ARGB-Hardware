"""Generate the rounded LC25 board's two native ink layers; all distances are mm."""
from collections import defaultdict
from dataclasses import dataclass
from math import ceil, floor, hypot
import re

from build_mixed import CONNECTORS, at_coords, children, field, footprints, replace_once, require, uid
from check_mixed_placement import bounds, corners, envelope, numbers, rounded_outline, rounded_setback, transform, world


@dataclass(frozen=True)
class Ink:
    reference: float = 0.85
    compact: float = 0.80
    text_stroke: float = 0.15
    line_stroke: float = 0.20
    gap: float = 0.22
    edge: float = 0.45
    min_segment: float = 1.0


def expand(box, d):
    x, y, u, v = box
    return x-d, y-d, u+d, v+d


def overlap(a, b):
    return all(a[i] < b[i+2] and b[i] < a[i+2] for i in (0, 1))


def text_box(text, x, y, angle, size, stroke):
    # Conservative centered KiCad stroke-font envelope for the uppercase ASCII used here.
    w = (len(text)*1.02*size + stroke)/2
    h = .60*size + stroke/2
    if angle:
        w, h = h, w
    return x-w, y-h, x+w, y+h


def free_intervals(lo, hi, forbidden, minimum):
    for start, end in sorted(forbidden):
        if end <= lo or start >= hi:
            continue
        if start-lo >= minimum:
            yield lo, start
        lo = max(lo, end)
    if hi-lo >= minimum:
        yield lo, hi


class Artwork:
    def __init__(self, board, ink):
        self.ink = ink
        self.contour, _ = rounded_outline(board)
        self.items = footprints(board)
        self.line_obstacles = defaultdict(list)
        self.grid = defaultdict(list)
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
        # Channel borders may run below an unbroken plastic housing on a bare
        # board; mask, legacy ink and shared blocks remain hard obstacles.
        self.reserve(side, body, paint_under=(ref[0].isdigit() or ref in CONNECTORS and ref != 'J1'))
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

    def clear(self, side, box):
        padded = expand(box, self.ink.gap)
        return (not any(overlap(padded, b) for cell in self.cells(side, padded) for b in self.grid[cell])
                and all(rounded_setback(p, self.contour) >= self.ink.edge for p in corners(box)))

    def try_text(self, key, label, side, x, y, angle=0, size=None):
        x, y = round(x, 4), round(y, 4)
        size = size or self.ink.reference
        box = text_box(label, x, y, angle, size, self.ink.text_stroke)
        if not self.clear(side, box):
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

    def rule(self, key, side, start, end):
        axis = 0 if start[1] == end[1] else 1
        fixed = start[1-axis]
        require(fixed == end[1-axis], f'Non-rectangular stroke: {key}')
        a, b = start[axis], end[axis]
        pad = self.ink.gap+self.ink.line_stroke/2+.002  # saved coordinates are quantized
        forbidden = []
        for box in self.line_obstacles[side]:
            box = expand(box, pad)
            if box[1-axis] <= fixed <= box[3-axis]:
                forbidden.append((box[axis], box[axis+2]))
        def xy(n):
            return (n, fixed) if axis == 0 else (fixed, n)
        segments = list(free_intervals(a, b, forbidden, self.ink.min_segment))
        for i, (lo, hi) in enumerate(segments):
            (x, y), (u, v) = xy(lo), xy(hi)
            box = expand((x, y, u, v), self.ink.line_stroke/2)
            require(all(rounded_setback(p, self.contour) >= self.ink.edge for p in corners(box)),
                    f'Stroke beyond safe outline: {key}')
            self.added.append(f'(gr_line (start {x:.4f} {y:.4f}) (end {u:.4f} {v:.4f}) '
                              f'(stroke (width {self.ink.line_stroke}) (type solid)) '
                              f'(layer "{side}.SilkS") (uuid "{art_id(f"{key}/{i}")}"))')
        self.strokes[key] = {'axis': 'X' if axis == 0 else 'Y', 'fixed': fixed,
                             'nominal': [a, b], 'kept': segments}

    def rectangle(self, key, side, x, y, u, v):
        for name, a, b in [('top', (x, y), (u, y)), ('bottom', (x, v), (u, v)),
                           ('left', (x, y), (x, v)), ('right', (u, y), (u, v))]:
            self.rule(f'{key}/{name}', side, a, b)


def art_id(key):
    return str(uid('rectangular/ink/' + key))


def channel_art(art):
    for side in 'FB':
        for i in range(1, 9):
            ch = str(i)
            dc = i <= 4
            x = 105.8886 + ((i-1) % 4)*24.35
            rgb = x + (11.945 if dc else 12.405)
            pair = (x+rgb)/2
            key = f'{side}/CH{ch}'
            if dc:
                y = 124.5 if side == 'F' else (101.15 if i == 3 else 102.8)
                v, label_y = 138.90, 136.85
                divider = (126.15, v) if side == 'F' else (132.0, v)
                mode_y = 104.0
                left, right = x-(8.8 if i == 1 else 4.7), x+(17.85 if i == 4 else 18.65)
                if side == 'F':
                    left = 100.36 if i == 1 else x-6.4
                    right = 196.7 if i == 4 else x+17.0
            else:
                y, v = (71.10, 87.2) if side == 'F' else (71.10, 98.15)
                label_y = 82.65 if side == 'F' else 75.8
                divider = (y, 81.7) if side == 'F' else (y, 79.0)
                mode_y = 86.2 if side == 'F' else 72.6
                left, right = x-5.85, x+18.0
                if side == 'F':
                    left = 100.36 if i == 5 else x-6.3
                    right = 196.7 if i == 8 else x+17.35
            for label, cx in [('FAN'+ch, x), ('ARGB'+ch, rgb)]:
                if dc and side == 'F':
                    if i == 1 and label == 'FAN1':  # The corner washer owns the outside slot.
                        found = art.nearby(f'{key}/{label}', label, side, 98.4, 127.4, 1.5, .85)
                    else:
                        cx = x-5.9125 if label.startswith('FAN') else x+5.9125
                        found = art.try_text(f'{key}/{label}', label, side, cx, 135.0, 90, .80)
                else:
                    found = art.nearby(f'{key}/{label}', label, side, cx, label_y, 2.65, .95)
                require(found, f'No room for {side}:{label}')
            if not (dc and side == 'F'):
                mode = f'CH{ch} ' + ('DC/PWM' if dc else 'PWM')
                title = art.nearby(f'{key}/title', mode, side, pair, mode_y, 3.5, .92)
                if not title and dc:
                    title = art.nearby(f'{key}/title', mode, side, pair, 134.9, 4.0, .82)
                require(title, f'No room for {side}:{mode}')
            yield key, side, left, y, right, v, pair, divider


def place_references(art):
    groups = defaultdict(list)
    for ref, (side, body, x, y) in art.parts.items():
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
    channels = list(channel_art(art))
    for ref in sorted(art.pins):
        px, py = art.pins[ref]
        for side in ('F', 'B') if ref != 'J1' and ref != 'J4' else ('F',):
            if where := art.nearby(f'{side}/pin/{ref}', 'A1' if ref == 'J4' else '1', side,
                                   px, py, 2.9, ink.compact):
                art.markers[side, ref] = where
    for label, x, y in [('SATA IN', 106.2, 100.8), ('PC', 196.9, 83.9), ('USB-C', 199.7, 98.0),
                        ('TEMP', 199.5, 123.1), ('ESP32', 156.8, 94.0), ('BOOT', 120.4, 100),
                        ('FAN1-4 DC/PWM', 112, 110.6), ('DNP: 1R15-4R15', 149.0, 100.2)]:
        side = 'B' if label.startswith('DNP') else 'F'
        require(art.nearby(f'{side}/label/{label}', label, side, x, y, 2.6, .9), f'No room for {label}')
    place_references(art)
    for side, x, y in [('F', 111, 95), ('B', 114.5, 99.9)]:
        if any(face == side for face, *_ in art.legend.values()):
            require(art.nearby(f'{side}/ref-map', 'SEE REF MAP', side, x, y, 4.0, .85),
                    f'No room for {side} reference-map label')
    for key, side, x, y, u, v, pair, (a, b) in channels:
        art.rectangle(key, side, x, y, u, v)
        art.rule(f'{key}/FAN-ARGB', side, (pair, a), (pair, b))
    # Local blocks only, not the remote components on the same nets.
    for name, x, y, u, v in [('ESP32', 137.5, 92.9, 165.5, 114.15), ('SATA', 91.15, 88.5, 105.0, 115.0),
                             ('USB-C', 197.3, 97.3, 205.9, 110.4), ('TEMP', 197.9, 112.9, 205.9, 124.3)]:
        art.rectangle(f'F/block/{name}', 'F', x, y, u, v)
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
