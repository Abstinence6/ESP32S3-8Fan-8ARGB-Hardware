"""Independent placement, electrical-preservation and fit gates for the rectangular PCB."""
import unittest

import build_mixed as mixed
from check_mixed_placement import edge_segments, measure, verify_clearance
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
        corners = [(90.4011, 70.0786), (206.6011, 70.0786), (206.6011, 139.9286), (90.4011, 139.9286)]
        self.assertEqual(edge_segments(self.board), list(zip(corners, corners[1:] + corners[:1])))
        mech = self.stats['mechanical']
        self.assertEqual(mech['size_mm'], [116.2, 69.85])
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

    def test_move_only_preserves_footprint_geometry_net_and_models(self):
        self.assertEqual(self.after.keys(), self.before.keys())
        self.assertTrue(all(self.before[r] != self.after[r] for r in mixed.CONNECTORS))
        for ref, old in self.before.items():
            new = self.after[ref]
            with self.subTest(ref=ref):
                self.assertEqual(local_pads(new), local_pads(old))
                self.assertEqual(pose(new)[-1], pose(old)[-1])
                stable = lambda part: [e for k, e in mixed.children(part) if k not in {'at', 'pad', 'property', 'fp_text'}]
                self.assertEqual(stable(new), stable(old))
        self.assertFalse({k for k, _ in mixed.children(self.board)} & {'segment', 'arc', 'via'})
        self.assertEqual([e for k, e in mixed.children(self.board) if k in {'setup', 'layers', 'embedded_files'}],
                         [e for k, e in mixed.children(self.ears) if k in {'setup', 'layers', 'embedded_files'}])
        with self.assertRaisesRegex(ValueError, 'Connector .+ pose'):
            measure(self.board)  # Mutable poses are never silently accepted by legacy gates.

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

        bad_outline = self.board.replace('(start 90.4011 70.0786)', '(start 91.4011 70.0786)')
        for bad, error in ((bad_outline, 'closed 4-edge'),
                           (displaced('2L1', '0', '0.01'), 'L1 needs a straight'),
                           (displaced('J4', '0.20', '0'), 'J4 mating-plane inset'),
                           (mixed.replace_once(self.board, self.after['H4'], ''), 'Missing corner mounting holes')):
            with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                measure(bad, rectangular=True)
        with self.assertRaisesRegex(ValueError, 'placement needs'):
            verify_clearance(measure(displaced('1R1', '1.7', '0.2'), rectangular=True))


if __name__ == '__main__':
    unittest.main()
