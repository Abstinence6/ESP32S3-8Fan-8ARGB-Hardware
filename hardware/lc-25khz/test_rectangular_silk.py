"""Printed reference coverage for the rounded variant (Fab text does not count)."""
from collections import Counter
from hashlib import sha256
from itertools import combinations
from math import dist
import unittest

import build_mixed as mixed
from check_mixed_placement import envelope, gap, numbers
from rectangular_silk import Artwork, Ink, art_id, expand, free_intervals, rectangular_art, text_box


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
        for label, side, x, y, angle, size in self.art.labels.values():
            self.assertGreaterEqual(size, .80, label)
            box = text_box(label, x, y, angle, size, self.ink.text_stroke)
            self.assertTrue(blank.clear(side, box), label)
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

    def test_four_rails_and_two_identified_subzones_in_each_separated_cell(self):
        for side in 'FB':
            previous_right = None
            for ch in range(1, 9):
                key = f'{side}/CH{ch}'
                for rail in ('top', 'bottom', 'left', 'right', 'FAN-ARGB'):
                    self.assertTrue(self.art.strokes[f'{key}/{rail}']['kept'], f'{key}/{rail}')
                for kind in ('FAN', 'ARGB'):
                    label, face, x, *_ = self.art.labels[f'{key}/{kind}{ch}']
                    self.assertEqual((label, face), (f'{kind}{ch}', side))
                    connector = self.art.items[f'{ch}J{1 if kind == "FAN" else 2}']
                    limit = 8.0 if (side, label) == ('F', 'FAN1') else 7.0  # H4 washer reserve
                    self.assertLess(abs(x-float(mixed.footprint_pose(connector)[0])), limit)
                left, right = (self.art.strokes[f'{key}/{rail}']['fixed'] for rail in ('left', 'right'))
                self.assertLess(left, self.art.strokes[f'{key}/FAN-ARGB']['fixed'])
                self.assertLess(self.art.strokes[f'{key}/FAN-ARGB']['fixed'], right)
                if ch not in (1, 5):
                    self.assertGreater(left-previous_right, self.ink.line_stroke)
                previous_right = right

    def test_marker_is_nearest_to_the_connector_pin_it_names(self):
        self.assertEqual({ref for side, ref in self.art.markers if side == 'F'}, mixed.CONNECTORS)
        self.assertEqual({ref for side, ref in self.art.markers if side == 'B'}, mixed.CONNECTORS - {'J1', 'J4'})
        for (side, ref), (x, y, _, _) in self.art.markers.items():
            centers = envelope(ref, self.art.items[ref])[-1]
            pin = 'A1' if ref == 'J4' else '1'
            self.assertEqual(self.art.labels[f'{side}/pin/{ref}'][0], pin)
            self.assertEqual(min(centers, key=lambda n: dist((x, y), centers[n])), pin)

    def test_trim_removes_mask_intervals_and_unprintable_fragments(self):
        self.assertEqual(list(free_intervals(0, 10, [(3, 6), (4, 7), (-2, .5), (9.5, 12)], 1)),
                         [(.5, 3), (7, 9.5)])
