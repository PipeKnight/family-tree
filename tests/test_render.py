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

    def test_masks_and_nameonly_reject_extra_information(self):
        old = "1 NAME Зоя /Примерова/\n1 BIRT\n2 DATE 1875"
        mask = "1 NAME З***я /П***а/\n1 _PUBLIC_MODE MASKED"
        name_only = "1 NAME Зоя /Примерова/\n2 ROMN Zoya /Primerova/\n3 TYPE Cyrillic transliteration\n3 GIVN Zoya\n3 SURN Primerova\n1 _PUBLIC_MODE NAMEONLY"
        self.assertTrue(self.build(self.example.replace(old, mask))["people"]["p6"]["masked"])
        self.assertEqual(self.build(self.example.replace(old, name_only))["people"]["p6"]["romanized"], ["Zoya Primerova"])
        for value in (
            mask.replace("З***я", "Зоя"),
            mask.replace("П***а", "Примерова"),
            mask.replace("З***я", "З***"),
            mask.replace("П***а", "П***"),
            mask.replace("З***я", "З***яя"),
            mask.replace("П***а", "Пр***а"),
            mask + "\n1 SEX F",
            mask + "\n1 RESI Лукьяново",
            mask + "\n1 SOUR @S1@",
            mask + "\n1 _STATUS unrelated personal data",
            mask.replace("1 _PUBLIC_MODE", "2 ROMN Zoya /Primerova/\n1 _PUBLIC_MODE"),
            name_only + "\n1 DEAT\n2 DATE 1920",
            name_only + "\n1 NOTE free-form text",
            name_only + "\n1 NOTE",
            name_only + "\n1 _PUBLIC_MODE MASKED",
            name_only.replace("Zoya /Primerova/", "Zoya /<script>/"),
            name_only.replace("Zoya /Primerova/", "Zoya /Primerova/\n3 NOTE extra"),
            name_only.replace("3 TYPE Cyrillic transliteration\n", ""),
            name_only.replace("3 TYPE Cyrillic transliteration", "3 TYPE private extra"),
            name_only.replace("3 GIVN Zoya", "3 GIVN Zoya Other"),
            name_only.replace("3 SURN Primerova", "3 SURN Primerova\n4 NOTE extra"),
            name_only.replace("3 SURN Primerova", "3 SURN Primerova\n3 SURN Primerova"),
            name_only.replace("2 ROMN", "2 GIVN Different\n2 ROMN"),
        ):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.build(self.example.replace(old, value))

    def test_nameonly_can_have_no_known_surname(self):
        old = "1 NAME Зоя /Примерова/\n1 BIRT\n2 DATE 1875"
        new = ("1 NAME Зоя\n2 GIVN Зоя\n2 ROMN Zoya\n"
               "3 TYPE Cyrillic transliteration\n3 GIVN Zoya\n1 _PUBLIC_MODE NAMEONLY")
        person = self.build(self.example.replace(old, new))["people"]["p6"]
        self.assertEqual(person["name"], "Зоя")
        self.assertEqual(person["romanized"], ["Zoya"])
        with self.assertRaises(ValueError):
            self.build(self.example.replace(old, new + "\n2 SURN invented"))

    def test_plain_public_index_excludes_masks_and_escapes_legacy_names(self):
        source_text = self.example.replace("1 NAME Варвара /Вымышленная/",
                                           "1 NAME Варвара & <пример> /Вымышленная/\n2 ROMN Varvara /Vymyshlennaya/")
        source_text = source_text.replace("1 NAME Зоя /Примерова/\n1 BIRT\n2 DATE 1875",
                                          "1 NAME З***я /П***а/\n1 _PUBLIC_MODE MASKED")
        with tempfile.TemporaryDirectory() as tmp:
            source, output = Path(tmp, "input.ged"), Path(tmp, "index.html")
            source.write_text(source_text, encoding="utf-8")
            renderer.render(source, output, public=True)
            result = output.read_text(encoding="utf-8")
            renderer.render(source, output, public=True, demo=True)
            demo = output.read_text(encoding="utf-8")
        directory = re.search(r'<nav [^>]+id="name-index"[^>]*>.*?</nav>', result)
        self.assertIsNotNone(directory)
        self.assertIn('href="#p1"', directory[0])
        self.assertIn("Варвара &amp; &lt;пример&gt; Вымышленная", directory[0])
        self.assertIn("Varvara Vymyshlennaya", directory[0])
        self.assertNotIn("З***", directory[0])
        self.assertNotIn('href="#p6"', directory[0])
        self.assertIn("З***", result)
        self.assertIn('name="robots" content="index,follow"', result)
        self.assertIn('name="robots" content="noindex,nofollow"', demo)
        self.assertNotIn('id="name-index"', demo)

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
