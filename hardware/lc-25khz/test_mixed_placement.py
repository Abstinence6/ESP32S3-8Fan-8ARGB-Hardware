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

    def test_repeated_translated_channels(self):
        for group in (mixed.DC_PWM, mixed.PWM_ONLY):
            for previous, ch in zip(group, group[1:]):
                self.assertEqual(channel_offsets(self.placed, group[0]), channel_offsets(self.placed, ch), ch)
                self.assertEqual(pose(self.placed[ch + "J1"])[0] - pose(self.placed[previous + "J1"])[0],
                                 mixed.Decimal("24.2"))

    def test_tall_components_on_front(self):
        tall = {ch + part for ch in mixed.DC_PWM for part in ("L1", "C2", "JP1")}
        tall |= {ch + part for ch in mixed.DC_PWM + mixed.PWM_ONLY for part in ("J1", "J2")}
        tall |= set("J1 J2 J3 J4 U1 SW1 C2".split())
        self.assertEqual([ref for ref in sorted(tall) if pose(self.placed[ref])[3] != '(layer "F.Cu")'], [])

    def test_placement_has_no_electrical_or_mechanical_side_effects(self):
        self.assertEqual(len(self.placed), 242)
        self.assertEqual(self.legacy.keys(), self.placed.keys())
        shifted = {ch + part for ch in mixed.DC_PWM for part in ("J1", "J2")} | {"J3"}
        for ref in self.placed:
            self.assertEqual(local_pads(self.placed[ref]), local_pads(self.legacy[ref]), ref)
            stable = {"model", "embedded_files", "zone", "attr", "uuid"}
            self.assertEqual([g for k, g in mixed.children(self.placed[ref]) if k in stable],
                             [g for k, g in mixed.children(self.legacy[ref]) if k in stable], ref)
            if ref in shifted:
                x, y, angle, layer = pose(self.placed[ref])
                old_x, old_y, old_angle, old_layer = pose(self.legacy[ref])
                self.assertEqual((x, angle, layer), (old_x, old_angle, old_layer), ref)
                self.assertTrue(y < old_y if ref == "J3" else y > old_y, ref)
            elif (not ref[0].isdigit() and ref not in {"U7", "C11"}) or (
                    ref[0] in mixed.PWM_ONLY and ref[1:] in {"J1", "J2"}):
                self.assertEqual(self.placed[ref], self.legacy[ref], ref)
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


if __name__ == "__main__":
    unittest.main()
