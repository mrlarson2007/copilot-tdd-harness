import copy
import importlib.util
import json
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

SCRIPT = Path(__file__).with_name("build-project-pages.py")
spec = importlib.util.spec_from_file_location("build_project_pages", SCRIPT)
pages = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pages)


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.refs = []
        self.h1 = 0

    def handle_starttag(self, tag, attrs):
        if tag == "h1":
            self.h1 += 1
        for name, value in attrs:
            if name in ("href", "src") and value:
                self.refs.append(value)


class ProjectPagesTests(unittest.TestCase):
    def test_offline_snapshot_build_preserves_all_public_reports(self):
        with tempfile.TemporaryDirectory() as temporary:
            out = Path(temporary)/"preview"
            meta = pages.build(out)
            self.assertEqual(meta["run"], "40000257798")
            self.assertEqual(meta["complete"], 1)
            self.assertEqual({f.name for f in out.glob("*.html")},
                {"index.html","results.html","tdd-evals.html","methodology.html","jev.html","promptfoo.html"})
            for page in out.glob("*.html"):
                parser = Links()
                parser.feed(page.read_text())
                self.assertEqual(parser.h1, 1, page.name)
                for ref in parser.refs:
                    parsed = urlsplit(ref)
                    if not parsed.scheme and parsed.path:
                        self.assertTrue((out/parsed.path).is_file(), f"{page.name}: {ref}")
            self.assertIn("26/32", (out/"results.html").read_text())
            self.assertIn("17/32", (out/"results.html").read_text())
            self.assertIn("28.1 pts", (out/"results.html").read_text())
            self.assertIn("data-panel=\"Codex\"", (out/"results.html").read_text())
            self.assertIn("1.95", (out/"tdd-evals.html").read_text())
            for name in pages.REPORTS:
                original = (pages.ARCHIVE/name).read_bytes()
                raw = out/"report-data"/name.replace(".html",".txt")
                self.assertEqual(raw.read_bytes(), original)
                self.assertIn(meta["revision"], (out/name).read_text())
                self.assertIn("Recorded", (out/name).read_text())
                self.assertIn("assets/site.css", (out/name).read_text())
            self.assertEqual((out/"data/results.json").read_bytes(), (pages.PROJECT/"data/results.json").read_bytes())
            with self.assertRaises(ValueError):
                pages.build(out)

    def test_public_projection_refuses_script_and_external_links(self):
        source=(pages.ARCHIVE/"jev.html").read_text()
        for addition in ['<script>alert(1)</script>', '<img src="https://invalid.example/leak">', '<a href="https://invalid.example">external</a>', '<p onclick="alert(1)">click</p>', '<meta http-equiv="refresh" content="0;url=evil">', '<svg onload="alert(1)"></svg>']:
            with self.subTest(addition=addition):
                with self.assertRaises(ValueError):
                    pages.inspect_report(source.replace("</body>",addition+"</body>"))

    def test_mismatched_report_runs_fail_without_writing_output(self):
        with tempfile.TemporaryDirectory() as temporary:
            p=Path(temporary)
            reports=p/"reports"
            reports.mkdir()
            for name in pages.REPORTS:
                src=(pages.ARCHIVE/name).read_text()
                if name=="promptfoo.html":
                    src=src.replace("40000257798","40000257799")
                (reports/name).write_text(src)
            with self.assertRaises(ValueError):
                pages.build(p/"out",jev_dir=reports)
            self.assertFalse((p/"out").exists())

    def test_aggregate_counts_reconcile_and_bad_counts_fail(self):
        original=json.loads((pages.PROJECT/"data/results.json").read_text())
        self.assertEqual(pages.validate_data(original)["combined"]["skill"]["seeded_detected"],26)
        corrupt=copy.deepcopy(original)
        corrupt["experiments"][-1]["combined"]["skill"]["seeded_detected"]=99
        with self.assertRaises(ValueError):
            pages.validate_data(corrupt)
        corrupt=copy.deepcopy(original)
        corrupt["experiments"][-1]["per_smell"][0]["skill"]=0
        with self.assertRaises(ValueError):
            pages.validate_data(corrupt)

    def test_fresh_report_paths_reuse_provenance_and_old_scorecard_is_not_promoted(self):
        with tempfile.TemporaryDirectory() as temporary:
            p=Path(temporary)
            reports=p/"reports"
            reports.mkdir()
            for name in pages.REPORTS:
                src=(pages.ARCHIVE/name).read_text().replace("40000257798","40000257799")
                (reports/name).write_text(src)
            meta=pages.build(p/"out",jev_dir=reports)
            self.assertEqual(meta["run"],"40000257799")
            tdd=(p/"out"/"tdd-evals.html").read_text()
            self.assertIn("newer Jev run",tdd)
            self.assertNotIn("1.95",tdd)
            self.assertIn("40000257799", (p/"out"/"jev.html").read_text())

if __name__ == "__main__":
    unittest.main()
