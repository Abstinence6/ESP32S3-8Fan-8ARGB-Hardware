"""Regression tests for the applied placement, independent of the template tables."""
import unittest

import build_mixed as mixed
from check_mixed_placement import measure, verify_clearance


def pose(item):
    fields = dict(mixed.children(item))
    x, y, *angle = mixed.at_coords(fields["at"])
    return x, y, (angle[0] if angle else 0) % 360, fields["layer"]


def channel_offsets(footprints, ch):
    x, y, _, _ = pose(footprints[ch + "J1"])
    return {ref[1:]: (u - x, v - y, angle, layer)
            for ref, item in footprints.items() if ref.startswith(ch)
            for u, v, angle, layer in [pose(item)]}


def local_pads(item):
    """Remove only the rigid pose/side transformation from the pad expressions."""
    _, _, angle, side = mixed.footprint_pose(item)
    direction = 1 if side == "F" else -1
    result = []
    for kind, pad in mixed.children(item):
        if kind != "pad":
            continue
        fields = dict(mixed.children(pad))
        x, y, *angles = mixed.at_coords(fields["at"])
        pad_angle = (angles[0] if angles else 0) - angle
        normalized = pad.replace(fields["at"], "(at)").replace(f'"{side}.', '"SIDE.')
        result.append((x, y * direction, (pad_angle * direction + 720) % 360, normalized))
    return result


class MixedPlacement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.legacy_board = mixed.make_board(mixed.source(mixed.SOURCE_BOARD))[0]
        cls.board = mixed.build(None)[0][mixed.SOURCE_BOARD]
        cls.legacy = mixed.footprints(cls.legacy_board)
        cls.placed = mixed.footprints(cls.board)

    def test_24_2_mm_pitch_and_translated_channel_parts(self):
        dc_exceptions = {
            "1": set("C2 C4 C5 C7 D1 D2 D5 JP1 L1 Q1 R1 R14 R4 SJ1 U2".split()),
            "2": set(),
            "3": {"JP1", "SJ1"},
            "4": set("C4 C7 D1 D2 D5 JP1 Q1 Q4 R1 R14 R4 SJ1 U2".split()),
        }
        for group, anchor, exceptions in ((mixed.DC_PWM, "2", dc_exceptions),
                                          (mixed.PWM_ONLY, "5", {})):
            template = channel_offsets(self.placed, anchor)
            for ch in group:
                offsets = channel_offsets(self.placed, ch)
                self.assertEqual(offsets.keys(), template.keys(), ch)
                self.assertEqual({ref for ref in template if offsets[ref] != template[ref]},
                                 exceptions.get(ch, set()), ch)
            for previous, ch in zip(group, group[1:]):
                for header in ("J1", "J2"):
                    self.assertEqual(pose(self.placed[ch + header])[0] - pose(self.placed[previous + header])[0],
                                     mixed.Decimal("24.2"), ch + header)

    def test_visible_lc_and_jumper_rows(self):
        rows = (
            ("234", "L1", "133.15 157.35 181.55", "121.9", -90, "F"),
            ("234", "C2", "121.15 145.35 169.55", "120.2", 0, "F"),
            ("1234", "JP1", "118.32 144.10 169.88 195.66", "126.25", 0, "F"),
            ("1234", "R15", "120.15 144.35 168.55 192.75", "135.6", 180, "B"),
            ("1", "L1", "128", "92.4", -90, "F"),
            ("1", "C2", "116", "92", 0, "F"),
        )
        for channels, part, xs, y, angle, side in rows:
            with self.subTest(channels=channels, part=part):
                self.assertEqual([pose(self.placed[ch + part]) for ch in channels],
                                 [(x, mixed.Decimal(y), angle, f'(layer "{side}.Cu")') for x in mixed.pos(xs)])

    def test_saved_and_generated_connectors_match_original_footprints(self):
        refs = {ch + ref for ch in mixed.DC_PWM + mixed.PWM_ONLY for ref in ("J1", "J2")}
        refs |= {"J1", "J2", "J3", "J4"}
        saved = mixed.footprints((mixed.LC25 / "mixed-4x4" / mixed.SOURCE_BOARD).read_text())
        for ref in sorted(refs):
            for board in (saved, self.placed):
                with self.subTest(ref=ref, saved=board is saved):
                    self.assertEqual(pose(board[ref]), pose(self.legacy[ref]))
                    self.assertTrue(board[ref] == self.legacy[ref], f"Connector {ref} footprint changed")

    def test_placement_check_rejects_connector_pose_changes(self):
        ref = "J3"
        original = self.legacy[ref]
        fields = dict(mixed.children(original))
        for key, changed in (("at", "(at 192.001101 117.4036 90)"),
                             ("at", "(at 192.0011 117.403601 90)"),
                             ("at", "(at 192.0011 117.4036 90.000001)"),
                             ("layer", '(layer "B.Cu")')):
            moved = mixed.replace_once(original, fields[key], changed)
            with self.subTest(changed=changed), self.assertRaisesRegex(ValueError, "Connector J3 pose"):
                measure(mixed.replace_once(self.legacy_board, original, moved))

    def test_tall_components_on_front(self):
        tall = {ch + part for ch in mixed.DC_PWM for part in ("L1", "C2", "JP1")}
        tall |= {ch + part for ch in mixed.DC_PWM + mixed.PWM_ONLY for part in ("J1", "J2")}
        tall |= set("J1 J2 J3 J4 U1 SW1 C2".split())
        self.assertEqual([ref for ref in sorted(tall) if pose(self.placed[ref])[3] != '(layer "F.Cu")'], [])

    def test_placement_has_no_electrical_or_mechanical_side_effects(self):
        self.assertEqual(len(self.placed), 242)
        self.assertEqual(self.legacy.keys(), self.placed.keys())
        for ref in self.placed:
            self.assertEqual(local_pads(self.placed[ref]), local_pads(self.legacy[ref]), ref)
            stable = {"model", "embedded_files", "zone", "attr", "uuid"}
            self.assertEqual([g for k, g in mixed.children(self.placed[ref]) if k in stable],
                             [g for k, g in mixed.children(self.legacy[ref]) if k in stable], ref)
            if not ref[0].isdigit() and ref not in {"U7", "C11"}:
                expected = self.legacy[ref]
                if ref == "R9":  # Only a reference annotation is allowed to change on this fixed footprint.
                    label = next(s for k, s in mixed.children(expected) if k == "property"
                                 and mixed.field(s, k) == "Reference")
                    expected = mixed.replace_once(expected, label, label.replace('(layer "F.SilkS")', '(layer "F.Fab")'))
                self.assertEqual(self.placed[ref], expected, ref)
        for board in (self.legacy_board, self.board):
            self.assertFalse({k for k, _ in mixed.children(board)} & {"segment", "arc", "via", "zone"})
        stable_board_objects = lambda board: [s for k, s in mixed.children(board) if k not in {"footprint", "gr_text"}]
        self.assertEqual(stable_board_objects(self.legacy_board), stable_board_objects(self.board))

    def test_clearance_gate_rejects_overlap_without_a_courtyard(self):
        item = self.placed["1JP1"]
        x, y, angle, _ = mixed.footprint_pose(self.placed["1C2"])
        colliding = mixed.move_footprint(item, x, y, angle)
        with self.assertRaisesRegex(ValueError, "placement needs"):
            verify_clearance(measure(mixed.replace_once(self.board, item, colliding)))

    def test_generated_placement_passes_clearance_gate(self):
        verify_clearance(measure(self.board))


if __name__ == "__main__":
    unittest.main()
