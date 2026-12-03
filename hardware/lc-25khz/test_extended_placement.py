"""Regression gates for the separate LC25 mechanical revision."""
from hashlib import sha256
import unittest

import build_mixed as mixed
from check_mixed_placement import measure, verify_clearance
from test_mixed_placement import local_pads, pose


class ExtendedPlacement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.compact = mixed.build(None)[0][mixed.SOURCE_BOARD]
        cls.extended = mixed.build_extended(cls.compact)
        cls.before = mixed.footprints(cls.compact)
        cls.after = mixed.footprints(cls.extended)

    def test_only_mechanical_footprints_added_without_altering_existing_pads(self):
        self.assertEqual(self.after.keys() - self.before.keys(), {'H1', 'H2', 'H3', 'H4'})
        self.assertEqual({r for r in self.before if self.before[r] != self.after[r]},
                         {ch + ref for ch in mixed.DC_PWM for ref in ('JP1', 'R15')})
        for ref, old in self.before.items():
            with self.subTest(ref=ref):
                self.assertEqual(local_pads(self.after[ref]), local_pads(old))
                stable = {"model", "embedded_files", "zone", "attr", "uuid"}
                self.assertEqual([g for k, g in mixed.children(self.after[ref]) if k in stable],
                                 [g for k, g in mixed.children(old) if k in stable])
        self.assertFalse({k for k, _ in mixed.children(self.extended)} & {"segment", "arc", "via"})

    def test_saved_candidate_is_byte_identical_to_generated(self):
        self.assertEqual((mixed.EXTENDED_DIR / mixed.SOURCE_BOARD).read_bytes(), self.extended.encode())
        self.assertEqual((mixed.EXTENDED_DIR / 'NotOnlyFans.kicad_dru').read_bytes(), mixed.MOUNT_RULES.encode())

    def test_connectors_match_compact_and_frozen_digest(self):
        refs = sorted(mixed.CONNECTORS)
        self.assertEqual(len(refs), 20)
        self.assertEqual([self.after[ref] for ref in refs], [self.before[ref] for ref in refs])
        # SHA-256 of NUL-joined, reference-sorted footprint expressions from 4429411901e8864ba8cc36bc0995c3690533c582.
        self.assertEqual(sha256('\0'.join(self.after[ref] for ref in refs).encode()).hexdigest(),
                         'c55d53a8fc88ac7ac5ff64b268ef04c1702fe68ab9948a5a079de53179cdbda8')

    def test_corner_mounts_and_mating_access(self):
        stats = measure(self.extended)
        verify_clearance(stats)
        mech = stats['mechanical']
        self.assertEqual(mech['size_mm'], [116.2, 69.85])
        self.assertEqual(mech['corner_offset_mm'], 5)
        self.assertEqual(mech['mount_span_mm'], [106.2, 59.85])
        self.assertEqual(set(mech['entry_by_ref']), mixed.CONNECTORS)
        self.assertTrue(all(row['board_intrusion_mm'] == 0 for row in mech['entry_by_ref'].values()))
        self.assertEqual(mech['entry_by_ref']['J4']['tip_inset_mm'], -0.25)
        self.assertEqual(mech['entry_by_ref']['J1']['tip_inset_mm'], -0.4)
        self.assertEqual(mech['entry_by_ref']['1J1']['tip_inset_mm'], 0.225)
        self.assertLess(mech['individual_strip_gap']['mm'], 0, 'Individual probes are not simultaneous plug claims')

    def test_shunt_row_uses_the_connector_pitch(self):
        points = [pose(self.after[ch + 'JP1']) for ch in mixed.DC_PWM]
        self.assertEqual(len({point[1:] for point in points}), 1)
        self.assertEqual([points[i+1][0]-points[i][0] for i in range(3)], [mixed.Decimal('24.2')]*3)

    def test_gate_rejects_incomplete_bilateral_keepout(self):
        (rule, *_) = (expr for kind, expr in mixed.children(self.extended) if kind == 'zone')
        bad_rule = mixed.replace_once(rule, '(layers "F.Cu" "B.Cu")', '(layer "F.Cu")')
        with self.assertRaisesRegex(ValueError, 'two-sided mounting rule'):
            measure(mixed.replace_once(self.extended, rule, bad_rule))

    def test_gate_rejects_non_netless_mount_pad(self):
        item = self.after['H1']
        bad = mixed.replace_once(item, '(drill 3.2)', '(drill 3.2) (net "GND")')
        with self.assertRaisesRegex(ValueError, 'unconnected centered'):
            measure(mixed.replace_once(self.extended, item, bad))


if __name__ == '__main__':
    unittest.main()
