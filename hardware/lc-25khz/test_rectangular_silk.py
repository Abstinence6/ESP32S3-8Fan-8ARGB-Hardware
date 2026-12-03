"""Printed reference coverage for the rounded variant (Fab text does not count)."""
from collections import Counter
from hashlib import sha256
from itertools import combinations
from math import dist
import re
import unittest

import build_mixed as mixed
from check_mixed_placement import envelope, gap, numbers
from rectangular_silk import Artwork, Ink, art_id, expand, rectangular_art, text_box


class RectangularSilk(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.board = (mixed.RECTANGULAR_DIR / mixed.SOURCE_BOARD).read_text()
        cls.baseline = mixed.rectangular_placement(mixed.build_extended(mixed.build(None)[0][mixed.SOURCE_BOARD]))
        cls.generated, cls.art = rectangular_art(cls.baseline)
        cls.ink = Ink()

    def test_every_reference_is_literal_visible_and_on_its_own_silk(self):
        board = self.board
        parts = mixed.footprints(board)
        expected = Counter((ref, mixed.footprint_pose(fp)[3] + '.SilkS') for ref, fp in parts.items())
        actual = Counter()
        for ref, footprint in parts.items():
            for kind, expr in mixed.children(footprint):
                if kind == 'property' and mixed.field(expr, kind) == 'Reference':
                    if mixed.field(expr, 'layer').endswith('.SilkS'):
                        self.assertIn('(hide yes)', expr, ref)
        for kind, expr in mixed.children(board):
            if kind != 'gr_text':
                continue
            ref = mixed.field(expr, kind)
            layer = mixed.field(expr, 'layer')
            if ref in parts and layer in ('F.SilkS', 'B.SilkS'):
                self.assertNotIn('(hide yes)', expr)
                self.assertEqual('(justify mirror)' in expr, layer == 'B.SilkS', ref)
                actual[ref, layer] += 1
        self.assertEqual(len(expected), 246)
        self.assertEqual(actual, expected)

    def test_reverse_only_the_silk_overlay_to_recover_original_bytes(self):
        self.assertEqual(self.board, self.generated)
        self.assertTrue(self.board.endswith('\t' + '\n\t'.join(self.art.added) + '\n)\n'))
        base_items = mixed.footprints(self.baseline)
        pcb_items = mixed.footprints(self.board)
        self.assertEqual(base_items.keys(), pcb_items.keys())
        for ref, old in base_items.items():
            new = pcb_items[ref]
            if new == old:
                continue
            legacy, = (expr for kind, expr in mixed.children(old) if kind == 'property'
                       and mixed.field(expr, kind) == 'Reference' and mixed.field(expr, 'layer').endswith('.SilkS'))
            modified, = (expr for kind, expr in mixed.children(new) if kind == 'property'
                         and mixed.field(expr, kind) == 'Reference')
            self.assertEqual(modified.replace(' (hide yes)', '', 1), legacy, ref)
            self.assertEqual(mixed.replace_once(new, modified, legacy), old, ref)
        stable = lambda board: [(k, e) for k, e in mixed.children(board) if k != 'footprint' and not (
            k in ('gr_text', 'gr_line') and mixed.field(e, 'layer').endswith('.SilkS'))]
        self.assertEqual(stable(self.board), stable(self.baseline))
        self.assertEqual(sha256(self.baseline.encode()).hexdigest(),
                         '4e3b5df2497947eafcaee25e324860f1f58b1549abc85890ccc5f98e829ab200')

    def test_art_respects_text_line_and_obstacle_clearances(self):
        blank = Artwork(self.baseline, self.ink)
        text = {side: [] for side in 'FB'}
        for key, (label, side, x, y, angle, size) in self.art.labels.items():
            self.assertGreaterEqual(size, .80, label)
            box = text_box(label, x, y, angle, size, self.ink.text_stroke)
            under_ports = bool(re.fullmatch(r'F/CH[1-4]/(FAN|ARGB)[1-4]|(ref|F/pin)/[1-4]J[12]', key))
            self.assertTrue(blank.clear(side, box, under_ports=under_ports), label)
            text[side].append(box)
        for boxes in text.values():
            for a, b in combinations(boxes, 2):
                self.assertGreaterEqual(gap(a, b) + .0001, self.ink.gap)
        lines = {mixed.field(e, 'uuid'): e for e in self.art.added if e.startswith('(gr_line')}
        for key, record in self.art.strokes.items():
            side = key[0]
            for i in range(len(record['kept'])):
                f = dict(mixed.children(lines[art_id(f'{key}/{i}')]))
                a, b = numbers(f['start']), numbers(f['end'])
                self.assertTrue(a[0] == b[0] or a[1] == b[1], key)
                box = expand((*a, *b), self.ink.line_stroke/2)
                self.assertGreaterEqual(min(gap(box, other) for other in blank.line_obstacles[side]+text[side]),
                                        self.ink.gap, key)

    def test_saved_channel_cells_repeat_without_trim_and_headers_share_baselines(self):
        graphics = {mixed.field(expr, 'uuid'): (expr, dict(mixed.children(expr)))
                    for kind, expr in mixed.children(self.board) if kind in ('gr_line', 'gr_text')}
        for side in 'FB':
            for first in (1, 5):
                template = None
                for ch in range(first, first+4):
                    key = f'{side}/CH{ch}'
                    x = (ch-first)*24.35
                    rails = {}
                    for rail in ('cap', 'left', 'right', 'FAN-ARGB'):
                        name = f'{key}/{rail}'
                        self.assertIn(name, self.art.strokes, name)
                        record = self.art.strokes[name]
                        self.assertEqual(record['kept'], [tuple(record['nominal'])], name)
                        _, f = graphics[art_id(f'{name}/0')]
                        self.assertEqual(mixed.field(f['layer'], 'layer'), f'{side}.SilkS')
                        a, b = (numbers(f[point]) for point in ('start', 'end'))
                        rails[rail] = tuple((round(u-x, 4), v) for u, v in (a, b))
                    (left, y), (right, y_end) = rails['cap']
                    self.assertEqual(y, y_end, key)
                    self.assertAlmostEqual(right-left, 22.80, places=4, msg=key)
                    mid = rails['FAN-ARGB'][0][0]
                    self.assertAlmostEqual(mid-left, right-mid, places=3, msg=key)
                    self.assertGreater(24.35-(right-left), self.ink.line_stroke, key)
                    for rail, u in [('left', left), ('FAN-ARGB', mid), ('right', right)]:
                        self.assertIn((u, y), rails[rail], key)
                        self.assertEqual(rails[rail][0][0], rails[rail][1][0], key)
                    self.assertEqual(rails['left'][0][1], rails['right'][0][1], key)
                    self.assertEqual(rails['left'][1][1], rails['right'][1][1], key)
                    headers = []
                    for kind, lo, hi in [('FAN', left, mid), ('ARGB', mid, right)]:
                        expr, f = graphics[art_id(f'{key}/{kind}{ch}')]
                        self.assertEqual(mixed.field(expr, 'gr_text'), f'{kind}{ch}')
                        self.assertEqual(mixed.field(f['layer'], 'layer'), f'{side}.SilkS')
                        u, v, *angle = numbers(f['at'])
                        self.assertIn(angle, ([], [0.0]), key)
                        self.assertLess(lo, u-x, key)
                        self.assertLess(u-x, hi, key)
                        self.assertLess(abs(u-x-(lo+hi)/2), 1.0, key)
                        ref = f'{ch}J{1 if kind == "FAN" else 2}'
                        self.assertLess(abs(u-float(mixed.footprint_pose(self.art.items[ref])[0])), 0.8, ref)
                        if side == 'F' and first == 1:
                            _, ref_fields = graphics[art_id(f'ref/{ref}')]
                            self.assertEqual(numbers(ref_fields['at']), (u, 135.55, 0.0), ref)
                        headers.append((round(u-x, 4), v, f['effects']))
                    self.assertEqual(headers[0][1:], headers[1][1:], key)
                    if template is None:
                        template = rails, headers
                    self.assertEqual((rails, headers), template, key)

    def test_marker_is_nearest_to_the_connector_pin_it_names(self):
        self.assertEqual({ref for side, ref in self.art.markers if side == 'F'}, mixed.CONNECTORS)
        self.assertEqual({ref for side, ref in self.art.markers if side == 'B'}, mixed.CONNECTORS - {'J1', 'J4'})
        dc = [ref for ref in self.art.pins if re.fullmatch(r'[1-4]J[12]', ref)]
        for (side, ref), (x, y, _, _) in self.art.markers.items():
            centers = envelope(ref, self.art.items[ref])[-1]
            pin = 'A1' if ref == 'J4' else '1'
            self.assertEqual(self.art.labels[f'{side}/pin/{ref}'][0], pin)
            self.assertEqual(min(centers, key=lambda n: dist((x, y), centers[n])), pin)
            if side == 'F' and ref in dc:
                self.assertEqual(min(dc, key=lambda r: dist((x, y), self.art.pins[r])), ref)

    def test_a_rail_hitting_a_pad_is_rejected_instead_of_fragmented(self):
        art = Artwork(self.baseline, self.ink)
        x, y = art.pins['5J1']
        with self.assertRaisesRegex(ValueError, 'Blocked silk rule'):
            art.whole_rule('mask-probe', 'F', (x-2, y), (x+2, y))
        self.assertEqual(art.added, [])
