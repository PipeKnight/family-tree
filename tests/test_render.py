from pathlib import Path
import importlib.util
import json
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "render.py"
FIXTURE = ROOT / "data" / "example.ged"
spec = importlib.util.spec_from_file_location("tree_renderer", SCRIPT)
renderer = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = renderer
spec.loader.exec_module(renderer)


class RendererTests(unittest.TestCase):
    def setUp(self):
        self.example = FIXTURE.read_text(encoding="utf-8")

    def build(self, source=None, public=True):
        return renderer.build_data(renderer.parse(source or self.example), public)

    def test_graph_from_demo_is_ordered_and_keeps_disconnected_people(self):
        tree = self.build()
        self.assertEqual(len(tree["people"]), 6)
        self.assertEqual(tree["families"]["f1"]["partners"], ["p2", "p1"])
        self.assertEqual(tree["families"]["f2"]["status"], "hypothesis")
        self.assertEqual(tree["people"]["p3"]["asChild"], ["f1"])
        self.assertEqual(tree["people"]["p3"]["asParent"], ["f2"])
        self.assertEqual(tree["people"]["p5"]["status"], "hypothesis")
        self.assertEqual(tree["people"]["p6"]["asChild"], [])
        self.assertEqual(tree["people"]["p6"]["asParent"], [])

    def test_public_gate_rejects_unreviewed_or_recent_records(self):
        for changed in (
            self.example.replace("1 _PUBLIC Y\n", "", 1),
            self.example.replace("1848", "2008", 1),
            self.example.replace("12 MAR 1848", "AFT 1850", 1),
            self.example.replace("1 _PUBLIC Y\n", "1 RESN PRIVACY\n1 _PUBLIC Y\n", 1),
            self.example.replace("1 _PUBLIC Y\n", "1 _PUBLIC Y\n1 _PUBLIC Y\n", 1),
            self.example.replace("2 DATE 12 MAR 1848\n", "2 DATE 12 MAR 1848\n2 DATE 12 MAR 2018\n", 1),
            self.example.replace("1 _STATUS HYPOTHESIS\n0 TRLR", "1 RESN PRIVACY\n0 TRLR"),
        ):
            with self.subTest(changed=changed):
                with self.assertRaises(ValueError):
                    self.build(changed)

    def test_historical_birth_cutoffs(self):
        for value in ("1921", "ABT 1918"):
            with self.subTest(value=value):
                self.build(self.example.replace("12 MAR 1848", value, 1))
        for value in ("1922", "ABT 1919", "AFT 1890"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.build(self.example.replace("12 MAR 1848", value, 1))

    def test_local_render_does_not_require_public_marker(self):
        edited = self.example.replace("1 _PUBLIC Y\n", "", 1)
        self.assertEqual(len(self.build(edited, public=False)["people"]), 6)

    def test_bad_family_link_and_malformed_file_rejected(self):
        for changed in (
            self.example.replace("1 CHIL @DEMO3@", "1 CHIL @UNKNOWN@"),
            self.example.replace("1 FAMC @DF1@\n", "1 FAMC @DF2@\n"),
            self.example.replace("2 DATE 1846", "5 DATE 1846"),
            self.example.removesuffix("0 TRLR\n"),
            self.example.replace("0 @DEMO6@ INDI", "0 @DEMO1@ INDI"),
        ):
            with self.subTest(changed=changed):
                with self.assertRaises(ValueError):
                    self.build(changed)

    def test_escape_and_do_not_embed_arbitrary_gedcom_notes(self):
        malicious = "</script><img src=x onerror=alert(1)>"
        source = self.example.replace("Деревня Примерная", malicious, 1)
        source = source.replace("1 _PUBLIC Y", "1 NOTE SECRET-PRIVATE-DO-NOT-EMBED\n1 _PUBLIC Y", 1)
        with tempfile.TemporaryDirectory() as tmp:
            input_path = Path(tmp, "input.ged")
            output = Path(tmp, "index.html")
            input_path.write_text(source, encoding="utf-8")
            renderer.render(input_path, output, public=True)
            result = output.read_text(encoding="utf-8")
        self.assertNotIn(malicious, result)
        self.assertNotIn("SECRET-PRIVATE-DO-NOT-EMBED", result)
        embedded = re.search(r'<script type="application/json" id="tree-data">(.*?)</script>', result)
        self.assertEqual(json.loads(embedded[1])["people"]["p1"]["birth"]["place"], malicious)

    def test_cli_build_is_deterministic_with_no_external_assets(self):
        with tempfile.TemporaryDirectory() as tmp:
            first, second = [Path(tmp, name, "index.html") for name in ("first", "second")]
            for output in (first, second):
                run = subprocess.run([sys.executable, SCRIPT, "--demo", FIXTURE, output],
                                     check=True, capture_output=True, text=True)
                self.assertIn("6 individuals and 2 family records", run.stdout)
            self.assertEqual(first.read_bytes(), second.read_bytes())
            self.assertNotRegex(first.read_text(encoding="utf-8"), r'<(?:script|link) [^>]*(?:src|href)=')


if __name__ == "__main__":
    unittest.main()
