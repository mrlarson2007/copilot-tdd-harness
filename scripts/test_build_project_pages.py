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

    def test_homepage_explains_purpose_and_surfaces_meaningful_results(self):
        with tempfile.TemporaryDirectory() as temporary:
            out = Path(temporary)/"preview"
            pages.build(out)
            homepage = (out/"index.html").read_text()
            for expected in ("Why I built this", "Progressive disclosure",
                             "Verification and agent hooks", "Refactoring with intent",
                             "Verified TDD cycles", "17/32", "26/32",
                             'href="results.html"', 'href="tdd-evals.html"',
                             'href="#install"', 'id="install"'):
                self.assertIn(expected, homepage)
            self.assertNotIn("recorded Jev execution", homepage)
            self.assertIn("My original design explored lifecycle hooks", homepage)

    def test_code_smell_pages_reference_the_research_separately_from_our_results(self):
        with tempfile.TemporaryDirectory() as temporary:
            out = Path(temporary)/"preview"
            pages.build(out)
            for file in ("index.html", "results.html"):
                text = (out/file).read_text()
                self.assertIn('href="https://arxiv.org/abs/2401.14176v2"', text)
                self.assertIn("Zhang et al. (2024)", text)
            results = (out/"results.html").read_text()
            self.assertIn("34.4% fix rate", results)
            self.assertIn("87.1% when the specific smell was named", results)
            self.assertIn("Our evaluation measures detection, not fixing.", results)

    def test_public_projection_refuses_script_and_external_links(self):
        source=(pages.ARCHIVE/"jev.html").read_text()
        for addition in ['<script>alert(1)</script>', '<img src="https://invalid.example/leak">', '<a href="https://invalid.example">external</a>', '<p onclick="alert(1)">click</p>', '<meta http-equiv="refresh" content="0;url=evil">', '<svg onload="alert(1)"></svg>']:
            with self.subTest(addition=addition):
                with self.assertRaises(ValueError):
                    pages.inspect_report(source.replace("</body>",addition+"</body>"))

    def test_report_rejects_marked_declarations_and_unfinished_markup(self):
        source = (pages.ARCHIVE/"jev.html").read_text()
        malformed = (
            '<![CDATA[><script>window.reportValidationBypass=true</script>]]>',
            '<img src=x onerror=alert(1) alt="',
            '<section aria-label="Run metadata">',
            '<!-- unfinished',
        )
        for fragment in malformed:
            with self.subTest(fragment=fragment), self.assertRaises(ValueError):
                pages.inspect_report(source.replace("</body>", fragment + "</body>"))

    def test_report_composition_serializes_only_validated_tokens(self):
        source = (pages.ARCHIVE/"jev.html").read_text()
        escaped = source.replace("</body>", "<p>&lt;script&gt;quoted example&lt;/script&gt;</p></body>")
        pages.inspect_report(escaped)
        content = pages.report_content(escaped)
        self.assertIn("&lt;script&gt;quoted example&lt;/script&gt;", content)
        self.assertNotIn("<script>", content)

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

    def test_per_platform_categories_reconcile_with_platform_and_combined_totals(self):
        original = json.loads((pages.PROJECT/"data/results.json").read_text())
        for bad_count in (99, -1, True, None):
            corrupt = copy.deepcopy(original)
            corrupt["experiments"][-1]["per_smell"][0]["Copilot"]["skill"] = bad_count
            with self.subTest(bad_count=bad_count), self.assertRaises(ValueError):
                pages.validate_data(corrupt)
        corrupt = copy.deepcopy(original)
        row = corrupt["experiments"][-1]["per_smell"][0]
        row["Copilot"]["skill"], row["Codex"]["skill"] = 0, 2
        # The combined category still matches, but the platform totals do not.
        with self.assertRaises(ValueError):
            pages.validate_data(corrupt)
        corrupt = copy.deepcopy(original)
        corrupt["experiments"][-1]["per_smell"][0]["Copilot"]["opportunities_per_arm"] = 3
        with self.assertRaises(ValueError):
            pages.validate_data(corrupt)

    def test_publish_workflows_build_from_current_default_branch_under_shared_lock(self):
        workflows = pages.ROOT/".github"/"workflows"
        jev = (workflows/"jev-live-eval.yml").read_text()
        static = (workflows/"project-pages.yml").read_text()
        before, publish = jev.split("\n  publish:\n", 1)
        self.assertNotIn("build-project-pages.py", before)
        self.assertIn("group: tdd-project-pages-deployment", publish)
        self.assertIn("ref: ${{ github.event.repository.default_branch }}", publish)
        self.assertIn("name: jev-public-reports", before)
        self.assertIn("name: jev-public-reports", publish)
        self.assertLess(publish.index("Checkout current approved site source"), publish.index("build-project-pages.py"))
        self.assertIn("tdd-project-pages-deployment", static)
        self.assertIn("github.event_name == 'pull_request' && github.sha || github.event.repository.default_branch", static)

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
