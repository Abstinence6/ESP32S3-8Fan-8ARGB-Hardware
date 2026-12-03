"""Independent placement, electrical-preservation and fit gates for the rectangular PCB."""
from itertools import pairwise
from math import dist, sqrt
import unittest

import build_mixed as mixed
from check_mixed_placement import measure, numbers, verify_clearance
from test_mixed_placement import local_pads, pose


class RectangularPlacement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ears = mixed.build_extended(mixed.build(None)[0][mixed.SOURCE_BOARD])
        cls.board = mixed.build_rectangular(cls.ears)
        cls.before = mixed.footprints(cls.ears)
        cls.after = mixed.footprints(cls.board)
        cls.stats = measure(cls.board, rectangular=True)

    def test_saved_candidate_and_mount_rules_match_generation(self):
        self.assertEqual((mixed.RECTANGULAR_DIR / mixed.SOURCE_BOARD).read_bytes(), self.board.encode())
        self.assertEqual((mixed.RECTANGULAR_DIR / 'NotOnlyFans.kicad_dru').read_bytes(), mixed.MOUNT_RULES.encode())

    def test_exact_closed_outline_and_four_bilateral_mounts(self):
        edges = [(kind, {k: numbers(e) for k, e in mixed.children(expr) if k in {'start', 'mid', 'end'}})
                 for kind, expr in mixed.children(self.board) if '(layer "Edge.Cuts")' in expr]
        self.assertEqual([kind for kind, _ in edges], ['gr_line', 'gr_arc'] * 4)
        for i, ((_, edge), (_, following)) in enumerate(pairwise(edges + edges[:1])):
            self.assertEqual(edge['end'], following['start'])
            if i % 2:
                a, b = edge['start'], edge['end']
                before = edges[i-1][1]['start']
                center = (a[0], b[1]) if before[1] == a[1] else (b[0], a[1])
                self.assertAlmostEqual(dist(center, a), 4)
                self.assertAlmostEqual(dist(center, b), 4)
                self.assertAlmostEqual(dist(center, edge['mid']), 4, places=6)
                for coordinate in range(2):
                    expected = center[coordinate] + (a[coordinate]+b[coordinate]-2*center[coordinate])/sqrt(2)
                    self.assertAlmostEqual(edge['mid'][coordinate], expected, places=6)
        mech = self.stats['mechanical']
        self.assertEqual(mech['size_mm'], [116.2, 69.85])
        self.assertEqual(mech['rule_edge_min_mm'], 0.469)
        self.assertEqual(mech['rule_arc_min_mm'], 0.568)
        self.assertEqual(mech['mount_span_mm'], [106.2, 59.85])
        self.assertEqual(mech['centers_mm'], {'H1': (95.4011, 75.0786), 'H2': (201.6011, 75.0786),
                                              'H3': (201.6011, 134.9286), 'H4': (95.4011, 134.9286)})
        for ref in mech['centers_mm']:
            self.assertEqual(self.after[ref], self.before[ref])  # Ø3.20 NPTH, Ø8 F/B Fab circles
        zones = lambda board: [e for k, e in mixed.children(board) if k == 'zone']
        self.assertEqual(zones(self.board), zones(self.ears))  # Exact washer-rule shape and paired layers

    def test_four_top_output_cells_fit(self):
        for part, xs, y, angle in (
                ('L1', '108.95 133.15 157.35 181.55', '121.9', -90),
                ('C2', '96.95 121.15 145.35 169.55', '120.2', 0),
                ('JP1', '120.50 144.70 168.90 193.10', '126.25', 0)):
            with self.subTest(part=part):
                self.assertEqual([pose(self.after[ch+part]) for ch in '1234'],
                                 [(x, mixed.Decimal(y), angle, '(layer "F.Cu")') for x in mixed.pos(xs)])
        for ch in '1234':
            value, = (e for k, e in mixed.children(self.after[ch+'L1'])
                      if k == 'property' and mixed.field(e, k) == 'Value')
            self.assertTrue(value.startswith('(property "Value" "680uH'), value)
        self.assertEqual(self.before['U1'], self.after['U1'])
        verify_clearance(self.stats)

    def test_pwm_cells_are_centered_on_connector_pairs_on_both_sides(self):
        for i, ch in enumerate('5678'):
            x = mixed.Decimal('111.9761') + i*mixed.Decimal('24.35')
            expected = {'C1': ('0', '83.2'), 'Q3': ('0', '86.5'), 'R11': ('-4.1', '86.5'),
                        'R10': ('4.1', '86.5'), 'R6': ('-4.1', '90'), 'R12': ('0', '90'),
                        'R13': ('4.1', '90'), 'D3': ('-2.5', '93.4'), 'D4': ('2.5', '93.4')}
            for part, (offset, y) in expected.items():
                self.assertEqual(pose(self.after[ch+part]), (x+mixed.Decimal(offset), mixed.Decimal(y),
                                                            0, '(layer "B.Cu")'), ch+part)
            for part, y in [('R1', '83.6'), ('SJ1', '85.45')]:
                self.assertEqual(pose(self.after[ch+part]), (x+mixed.Decimal('6.0875'), mixed.Decimal(y),
                                                            0, '(layer "F.Cu")'), ch+part)

    def test_dc_resistor_and_shared_probe_alignment(self):
        for i, ch in enumerate('1234'):
            self.assertEqual(pose(self.after[ch+'R1']), (mixed.Decimal('121.4')+i*mixed.Decimal('24.2'),
                                                        mixed.Decimal('115.45'), 0, '(layer "F.Cu")'))
        self.assertEqual([pose(self.after[ref]) for ref in ('TP2', 'TP3')],
                         [(mixed.Decimal('135.5945'), mixed.Decimal(y), 0, '(layer "F.Cu")')
                          for y in ('110.5', '113')])

    def test_bilateral_fan_labels_anchor_to_the_matching_bank(self):
        labels = {(mixed.field(e, k), mixed.field(dict(mixed.children(e))['layer'], 'layer')): e
                  for k, e in mixed.children(self.board) if k == 'gr_text'}
        for i, ch in enumerate('12345678'):
            x = mixed.Decimal('105.8886') + (i % 4)*mixed.Decimal('24.35')
            for layer, (dx, y, angle) in zip(('F.SilkS', 'B.SilkS'),
                                            [('5.9125', '134.75', 90), ('0', '137.15', 0)] if i < 4 else
                                            [('0', '84.55', 0), ('6.0875', '96.5', 0)]):
                label = labels['FAN'+ch, layer]
                self.assertEqual(mixed.at_coords(label), (x+mixed.Decimal(dx), mixed.Decimal(y), angle))
                self.assertEqual('(justify mirror)' in label, layer.startswith('B'))

    def test_connector_poses_match_the_previous_rectangular_board(self):
        expected = {'J1': '101.2511 98.5 -90', 'J2': '196.6011 91 0',
                    'J3': '200.2511 118 90', 'J4': '206.2511 104.75 90'}
        for bank, y, fan_angle, rgb_angle, rgb_dx in [('1234', '129.9286', -90, 0, '11.945'),
                                                       ('5678', '80.0786', 90, 180, '12.405')]:
            for i, ch in enumerate(bank):
                x = mixed.Decimal('105.8886') + i*mixed.Decimal('24.35')
                expected[ch+'J1'] = f'{x} {y} {fan_angle}'
                expected[ch+'J2'] = f'{x+mixed.Decimal(rgb_dx)} {y} {rgb_angle}'
        for ref, xyz in expected.items():
            self.assertEqual(pose(self.after[ref]), (*mixed.pos(xyz), '(layer "F.Cu")'), ref)

    def test_preserves_footprint_geometry_nets_and_inherited_embedded_models(self):
        self.assertEqual(self.after.keys(), self.before.keys())
        self.assertTrue(all(self.before[r] != self.after[r] for r in mixed.CONNECTORS))
        for ref, old in self.before.items():
            new = self.after[ref]
            with self.subTest(ref=ref):
                self.assertEqual(local_pads(new), local_pads(old))
                self.assertEqual(pose(new)[-1], pose(old)[-1])
                stable = lambda part: [e for k, e in mixed.children(part)
                                       if k not in {'at', 'pad', 'property', 'fp_text', 'model'}
                                       or (k == 'model' and mixed.field(e, k).startswith('kicad-embed://'))]
                self.assertEqual(stable(new), stable(old))
        self.assertFalse({k for k, _ in mixed.children(self.board)} & {'segment', 'arc', 'via'})
        self.assertEqual([e for k, e in mixed.children(self.board) if k in {'setup', 'layers', 'embedded_files'}],
                         [e for k, e in mixed.children(self.ears) if k in {'setup', 'layers', 'embedded_files'}])
        with self.assertRaisesRegex(ValueError, 'Connector .+ pose'):
            measure(self.board)  # Mutable poses are never silently accepted by legacy gates.

    def test_populated_packages_have_portable_models(self):
        no_package = ({f'H{i}' for i in '1234'} | {f'TP{i}' for i in '123'}
                      | {f'{i}SJ1' for i in '12345678'} | {f'{i}R15' for i in '1234'})
        embedded, = (e for k, e in mixed.children(self.board) if k == 'embedded_files')
        names = {mixed.field(e, 'name') for k, e in mixed.children(embedded) if k == 'file'}
        for ref, footprint in self.after.items():
            with self.subTest(ref=ref):
                models = [mixed.field(e, k) for k, e in mixed.children(footprint) if k == 'model']
                if ref in no_package:
                    self.assertFalse(models)
                else:
                    self.assertEqual(len(models), 1)
                    path = models[0]
                    if path.startswith('kicad-embed://'):
                        self.assertIn(path.removeprefix('kicad-embed://'), names)
                    else:
                        self.assertTrue(path.startswith('${KIPRJMOD}/models/'), path)
                        step = mixed.RECTANGULAR_DIR / path.removeprefix('${KIPRJMOD}/')
                        self.assertTrue(step.read_bytes().startswith(b'ISO-10303-21;'), path)

    def test_stock_model_rotations_match_the_lands(self):
        for ch in '1234':
            for part, angle in (('L1', 90), ('C2', 180), ('U2', 180)):
                with self.subTest(ref=ch+part):
                    model, = (e for k, e in mixed.children(self.after[ch+part]) if k == 'model')
                    self.assertEqual(dict(mixed.children(model))['rotate'], f'(rotate (xyz 0 0 {angle}))')

    def test_actual_port_tip_planes_and_reflected_bank_pitch(self):
        entries = self.stats['mechanical']['entry_by_ref']
        self.assertEqual(entries.keys(), mixed.CONNECTORS)
        for ref, entry in entries.items():
            self.assertEqual(entry['tip_inset_mm'], 0.10, ref)
            self.assertEqual(entry['body_setback_mm'], 0.10, ref)
            self.assertEqual(entry['board_intrusion_mm'], 0, ref)
            self.assertGreaterEqual(entry['neighbor_gap_mm'], 0.50, ref)
        for port, edge in [('J1', 90.4011), ('J2', 206.6011), ('J3', 206.6011), ('J4', 206.6011)]:
            self.assertEqual(entries[port]['edge_plane_mm'], edge)
        start_x = 105.8886
        for channels, edge in [('1234', 139.9286), ('5678', 70.0786)]:
            for i, ch in enumerate(channels):
                for j, port in enumerate(('J1', 'J2')):
                    entry = entries[ch+port]
                    x, _, u, _ = entry['strip_mm']
                    self.assertAlmostEqual((x+u)/2, start_x + (2*i+j)*12.175)
                    self.assertEqual(entry['edge_plane_mm'], edge)
                    self.assertEqual(entry['numbered_pad_setback_mm'], [10.0, 10.0])
        self.assertLess(self.stats['mechanical']['individual_strip_gap']['mm'], 0,
                        'Individual margin strips cannot qualify simultaneous plugs')

    def test_fit_rejects_changed_outline_row_missing_hole_and_overhang(self):
        def displaced(ref, dx, dy):
            old = self.after[ref]
            x, y, a, _ = mixed.footprint_pose(old)
            new = mixed.move_footprint(old, x+mixed.Decimal(dx), y+mixed.Decimal(dy), a, fab_ref=False)
            return mixed.replace_once(self.board, old, new)

        _, edge = next((k, e) for k, e in mixed.children(self.board) if k == 'gr_arc' and '"Edge.Cuts"' in e)
        mid = dict(mixed.children(edge))['mid']
        x, y = numbers(mid)
        bad_arc = mixed.replace_once(self.board, edge, edge.replace(mid, f'(mid {x} {y+0.1})'))
        bad_outline = mixed.replace_once(self.board, edge, '')
        for bad, error in ((bad_outline, 'closed 8-piece'), (bad_arc, 'tangent R4'),
                           (displaced('2L1', '0', '0.01'), 'L1 needs a straight'),
                           (displaced('J4', '0.20', '0'), 'J4 mating-plane inset'),
                           (mixed.replace_once(self.board, self.after['H4'], ''), 'Missing corner mounting holes')):
            with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                measure(bad, rectangular=True)
        with self.assertRaisesRegex(ValueError, 'placement needs'):
            verify_clearance(measure(displaced('1R1', '1.7', '0.2'), rectangular=True))


if __name__ == '__main__':
    unittest.main()
