import hashlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pages_preview


class PagesPreviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.inputs = self.root / "inputs"
        self.inputs.mkdir()
        self.board = self.inputs / "NotOnlyFans.kicad_pcb"
        self.board.write_bytes(b"(kicad_pcb " + b"(footprint \"test\")" * 242 + b")")
        digest = patch.object(pages_preview, "BOARD_SHA256", hashlib.sha256(self.board.read_bytes()).hexdigest())
        digest.start()
        self.addCleanup(digest.stop)
        (self.inputs / "kicanvas.js").write_text("// test bundle")
        (self.inputs / "LICENSE.md").write_text("MIT")
        self.archive = self.root / "review"
        self.archive.mkdir()
        (self.archive / "index.html").write_text('<a href="status.json">Altium</a>')
        (self.archive / "status.json").write_text('{"rules_pass": false}')
        self.site = self.root / "pages"

    def test_root_is_lc25_and_existing_review_is_unchanged_under_archive(self):
        def cli_export(args, **kwargs):
            if args[-1] == "--version":
                return subprocess.CompletedProcess(args, 0, stdout="10.0.8\n")
            self.assertEqual(Path(args[-1]).read_bytes(), self.board.read_bytes())
            destination = Path(args[args.index("-o") + 1])
            self.assertEqual("--mirror" in args, destination.name == "back.svg")
            destination.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1">'
                                   '<path d="M0 0L1 1"/></svg>')

        with patch.object(pages_preview.subprocess, "run", side_effect=cli_export):
            pages_preview.build_pages(self.inputs, self.archive, self.site)
        page = (self.site / "index.html").read_text()
        for text in ("LC25 4+4", "НЕ ДЛЯ ВИРОБНИЦТВА", 'src="viewer/index.html"',
                     'src="front.svg"', 'src="back.svg"', 'href="archive/index.html"'):
            self.assertIn(text, page)
        self.assertEqual((self.site / "archive/index.html").read_bytes(), (self.archive / "index.html").read_bytes())
        self.assertEqual((self.site / "archive/status.json").read_bytes(), (self.archive / "status.json").read_bytes())
        viewer = self.site / "viewer"
        self.assertIn('src="./kicanvas.js"', (viewer / "index.html").read_text())
        self.assertEqual((viewer / "files" / self.board.name).read_bytes(), self.board.read_bytes())
        provenance = json.loads((self.site / "provenance.json").read_text())
        self.assertEqual(provenance["board_sha256"], pages_preview.BOARD_SHA256)
        self.assertEqual(provenance["source_commit"], pages_preview.SOURCE_COMMIT)
        self.assertRegex(provenance["source_commit"], r"^[0-9a-f]{40}$")
        self.assertEqual(provenance["footprints"], 242)
        self.assertFalse(provenance["rules_pass"])

    def test_tampered_bytes_fail_before_export(self):
        self.board.write_bytes(self.board.read_bytes() + b"\n")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            pages_preview.build_pages(self.inputs, self.archive, self.site)
        self.assertFalse(self.site.exists())

    def test_placed_board_requires_242_footprints_and_no_routing(self):
        original = self.board.read_bytes()
        for data in (b"(kicad_pcb (footprint \"test\"))", original[:-1] + b"(via))",
                     original[:-1] + b"(zone))"):
            with self.subTest(data=data[-30:]):
                self.board.write_bytes(data)
                with patch.object(pages_preview, "BOARD_SHA256", hashlib.sha256(data).hexdigest()):
                    with self.assertRaisesRegex(ValueError, "242 footprints and no routing"):
                        pages_preview.build_pages(self.inputs, self.archive, self.site)
        self.assertFalse(self.site.exists())

    def test_missing_viewer_assets_prevent_publication(self):
        (self.inputs / "kicanvas.js").unlink()
        with self.assertRaisesRegex(ValueError, "kicanvas.js"):
            pages_preview.build_pages(self.inputs, self.archive, self.site)
        self.assertFalse(self.site.exists())

    def test_empty_svg_prevents_publication(self):
        def cli_export(args, **kwargs):
            if args[-1] == "--version":
                return subprocess.CompletedProcess(args, 0, stdout="10.0.8\n")
            Path(args[args.index("-o") + 1]).write_text('<svg xmlns="http://www.w3.org/2000/svg"/>')

        with patch.object(pages_preview.subprocess, "run", side_effect=cli_export):
            with self.assertRaisesRegex(ValueError, "Empty.*SVG"):
                pages_preview.build_pages(self.inputs, self.archive, self.site)
        self.assertFalse((self.site / "index.html").exists())

    def test_export_must_not_rewrite_board_used_by_viewer(self):
        def cli_export(args, **kwargs):
            if args[-1] == "--version":
                return subprocess.CompletedProcess(args, 0, stdout="10.0.8\n")
            Path(args[-1]).write_bytes(self.board.read_bytes() + b"\n")
            Path(args[args.index("-o") + 1]).write_text(
                '<svg xmlns="http://www.w3.org/2000/svg"><path d="M0 0L1 1"/></svg>')

        with patch.object(pages_preview.subprocess, "run", side_effect=cli_export):
            with self.assertRaisesRegex(ValueError, "changed during SVG export"):
                pages_preview.build_pages(self.inputs, self.archive, self.site)
        self.assertFalse((self.site / "index.html").exists())
