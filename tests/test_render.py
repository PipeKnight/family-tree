from pathlib import Path
import importlib.util
import json
import re
import shutil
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

    def grandparent_fixture(self):
        old = "0 @DEMO6@ INDI\n1 NAME Зоя /Примерова/\n1 BIRT\n2 DATE 1875"
        new = ("0 @I44@ INDI\n1 NAME Зоя /Примерова/\n"
               "2 ROMN Zoya /Primerova/\n3 TYPE Cyrillic transliteration\n"
               "3 GIVN Zoya\n3 SURN Primerova\n"
               "1 NAME Зоя /Девичья/\n2 TYPE maiden\n"
               "1 BIRT\n2 DATE 29 FEB 1948\n2 PLAC Лукьяново, Калужская область\n"
               "1 DEAT\n2 DATE 2 NOV 2020\n2 PLAC Малоярославец\n"
               "1 _PUBLIC_MODE GRANDPARENT")
        return self.example.replace(old, new)

    def test_grandparent_event_fields_are_rendered_and_missing_date_is_fine(self):
        fixture = self.grandparent_fixture()
        person = self.build(fixture)["people"]["p6"]
        self.assertEqual(person["aliases"], ["Зоя Девичья"])
        self.assertEqual(person["romanized"], ["Zoya Primerova"])
        self.assertEqual(person["birth"], {"date": "29 FEB 1948", "place": "Лукьяново, Калужская область"})
        self.assertEqual(person["death"], {"date": "2 NOV 2020", "place": "Малоярославец"})
        no_date = fixture.replace("2 DATE 29 FEB 1948\n", "").replace("2 DATE 2 NOV 2020\n", "")
        self.assertEqual(self.build(no_date)["people"]["p6"]["birth"]["date"], "")
        self.assertEqual(self.build(no_date)["people"]["p6"]["death"]["place"], "Малоярославец")
        no_event = fixture.replace("1 BIRT\n2 DATE 29 FEB 1948\n2 PLAC Лукьяново, Калужская область\n", "").replace(
            "1 DEAT\n2 DATE 2 NOV 2020\n2 PLAC Малоярославец\n", ""
        )
        self.assertEqual(self.build(no_event)["people"]["p6"]["birth"], {"date": "", "place": ""})

    def test_grandparent_exceptions_do_not_expose_extra_personal_data(self):
        fixture = self.grandparent_fixture()
        for changed in (
            fixture.replace("@I44@", "@I48@"),
            fixture.replace("GRANDPARENT", "NAMEONLY"),
            fixture.replace("29 FEB 1948", "1 MAR 1951"),
            fixture.replace("29 FEB 1948", "30 FEB 1948"),
            fixture.replace("29 FEB 1948", "AFT 1948"),
            fixture.replace("2 NOV 2020", "2 NOV 2999"),
            fixture.replace("2 NOV 2020", "2 NOV 1947"),
            fixture.replace("2 NOV 2020", "2 NOV 2020\n2 DATE 3 NOV 2020"),
            fixture.replace("2 NOV 2020", "2 NOV 2020\n3 NOTE private"),
            fixture.replace("2 NOV 2020", "2 NOV 2020\n2 ADDR street"),
            fixture.replace("2 PLAC Малоярославец", "2 PLAC Малоярославец, ул. Садовая"),
            fixture.replace("2 PLAC Малоярославец", "2 PLAC Малоярославец, Садовая 12"),
            fixture.replace("2 PLAC Малоярославец", "2 PLAC https://example.com"),
            fixture.replace("1 _PUBLIC_MODE GRANDPARENT", "1 _PUBLIC_MODE GRANDPARENT\n1 NOTE private"),
            fixture.replace("2 TYPE maiden\n", ""),
            fixture.replace("2 TYPE maiden", "2 TYPE married"),
            fixture.replace("2 TYPE maiden", "2 TYPE maiden\n1 NAME Зоя /Ещёодна/\n2 TYPE maiden"),
        ):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                self.build(changed)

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

    def test_graph_uses_recorded_sex_only_and_masks_have_no_sex(self):
        tree = self.build((ROOT / "data/public.ged").read_text())
        self.assertTrue(any(p["sex"] == "F" for p in tree["people"].values()))
        self.assertTrue(any(p["sex"] == "M" for p in tree["people"].values()))
        self.assertTrue(all(not p["sex"] for p in tree["people"].values() if p["masked"]))

    @unittest.skipUnless(shutil.which("node"), "Node optional for JavaScript layout checks")
    def test_pedigree_layout_for_public_tree_and_non_tree_families(self):
        # Exercise the actual inline layout; no DOM, network or package install.
        template = renderer.TEMPLATE.read_text()
        layout = template[template.index("function pedigree("):template.index("const svgNS=")]
        public = self.build((ROOT / "data/public.ged").read_text())
        inputs = json.dumps(public, ensure_ascii=False)
        js = r"""
const assert = require("node:assert/strict"); let {people,families} = MODEL;
LAYOUT
const keys=Object.keys(people), root=keys.filter(i=>people[i].masked && people[i].asChild.length&&!people[i].asParent.length);
assert.equal(root.length,1);
const home=pedigree(root[0],2), visible=new Set(home.nodes.map(n=>n.id));
const parents = id=>people[id].asChild.flatMap(f=>families[f].partners);
const pp=parents(root[0]), gp=pp.flatMap(parents);
assert.equal(pp.length,2);assert.equal(gp.length,4);
assert.deepEqual(visible,new Set([root[0],...pp,...gp]));
assert.equal(home.edges.length,3);
for(const n of home.nodes) assert.equal(n.row,n.id===root[0]?0:pp.includes(n.id)?-1:-2);
for(const id of keys)for(let depth=1;depth<=4;depth++){
  const g=pedigree(id,depth);
  assert(g.nodes.length>=1);assert.equal(g.focus.id,id);
  assert(g.nodes.every(n=>n.x>=0&&n.x<=g.w&&n.y>=0&&n.y<=g.h));
  assert(g.edges.every(e=>families[e.fid]&&e.paths.every(p=>!p.includes("NaN"))));
  const coords=g.nodes.map(p=>p.x+":"+p.y);assert.equal(new Set(coords).size,coords.length);
}
people=Object.fromEntries(["s","a","b","k","l","c"].map(p=>[p,{asParent:[],asChild:[]}]));
families={};
function fam(id,ps,cs){families[id]={partners:ps,children:cs};ps.forEach(p=>people[p].asParent.push(id));cs.forEach(c=>people[c].asChild.push(id));}
fam("first",["s","a"],["k","l"]);fam("second",["s","b"],["c"]);
const multi=pedigree("s",4);
assert.equal(multi.edges.length,2);assert.equal(multi.nodes.filter(n=>n.id==="s").length,2);
assert.equal(multi.nodes.filter(n=>n.repeated).length,1);
const edge1=multi.edges.find(e=>e.fid==="first"),edge2=multi.edges.find(e=>e.fid==="second");
assert(edge1.joint.x<edge2.joint.x);
fam("cycle",["k"],["s"]);fam("alternate",["a"],["s"]);
const cyc=pedigree("s",4);assert(cyc.nodes.length<20);assert(cyc.nodes.some(n=>n.repeated));
assert(cyc.edges.some(e=>e.fid==="cycle"));assert(cyc.edges.some(e=>e.fid==="alternate"));
"""
        subprocess.run(["node", "-e", js.replace("MODEL", inputs).replace("LAYOUT", layout)], check=True)


if __name__ == "__main__":
    unittest.main()
