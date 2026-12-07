"""The ancestors projection retains distinct family evidence and stable public IDs."""
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from render import build_data, parse, render


class AncestorsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ged = ROOT / "data/public.ged"
        cls.bookmarks = json.loads((ROOT / "data/public-ids.json").read_text(encoding="utf-8"))
        cls.roots = parse(cls.ged.read_text(encoding="utf-8"))

    def test_multiple_parent_records_and_parentless_groups(self):
        tree = build_data(self.roots, public=True, bookmarks=self.bookmarks, include_ancestors=True)
        people, links = tree["people"], tree["ancestorLinks"]
        def members(id):
            return {(people[p["id"]]["name"], p["role"], p["status"]) for p in links[id]}

        self.assertIn(("Александра Антоновна Лупашина", 1, "confirmed"), members("p94"))
        self.assertIn(("Сергей Андреевич Иванов", -1, "hypothesis"), members("p94"))
        self.assertIn(("Матрёна Яковлева", 1, "confirmed"), members("p78"))
        self.assertIn(("Федот Стефанов Маслеников", -1, "confirmed"), members("p78"))
        self.assertIn(("Федот Стефанов Маслеников", -1, "hypothesis"), members("p86"))
        self.assertFalse(any(role == 1 for _, role, _ in members("p86")))
        # An explicit sibling hypothesis is a real board edge, not ancestry.
        self.assertNotIn("p387", {p["id"] for p in links.get("p1091", [])})
        for row in links.values():
            for parent in row:
                self.assertIn(parent["id"], people)
                self.assertEqual(set(parent), {"id", "role", "status"})

    def test_qualified_non_birth_parentage_is_excluded(self):
        roots = parse("""0 HEAD
0 @I1@ INDI
1 NAME Ребёнок
1 FAMC @F1@
2 PEDI ADOPTED
1 FAMC @F2@
0 @I2@ INDI
1 NAME Иван
0 @I3@ INDI
1 NAME Анна
0 @F1@ FAM
1 HUSB @I2@
1 CHIL @I1@
0 @F2@ FAM
1 WIFE @I3@
1 CHIL @I1@
1 _STATUS CONFIRMED
0 TRLR
""")
        tree = build_data(roots, include_ancestors=True)
        self.assertEqual(tree["ancestorLinks"]["p1"], [{"id": "p3", "role": 1, "status": "confirmed"}])

    def test_ancestor_route_and_offline_embed_links_without_duplicating_index(self):
        with tempfile.TemporaryDirectory() as temp:
            dist = Path(temp)
            render(self.ged, dist / "index.html", public=True, site=True)
            render(self.ged, dist / "offline.html", public=True)
            def payload(path):
                html = path.read_text(encoding="utf-8")
                raw = re.search(r'<script type="application/json" id="tree-data">(.*?)</script>', html, re.S)
                return html, json.loads(raw.group(1))
            page, data = payload(dist / "ancestors/index.html")
            self.assertEqual(data["page"], "ancestors")
            self.assertIn("ancestorLinks", data)
            natalia = data["people"]["p181"]
            self.assertEqual(natalia["displayName"], "Наталья Евдокимовна Барышникова (Волкова ?)")
            self.assertIn("Наталия Евдокимова Горшкова", natalia["aliases"])
            self.assertIn('content="noindex,nofollow"', page)
            self.assertNotIn('id="name-index"', page)
            self.assertNotIn("Показать гипотезы", page)
            for removed in ("anc-root", "anc-open-tree", "anc-depth"):
                self.assertNotIn(f'id="{removed}"', page)
            self.assertIn('id="anc-shell"', page)
            self.assertEqual(page.count('id="graph-details"'), 1)
            self.assertEqual(page.count('id="detail-content"'), 1)
            self.assertNotIn("ancestorLinks", payload(dist / "tree/index.html")[1])
            self.assertEqual(payload(dist / "offline.html")[1]["ancestorLinks"], data["ancestorLinks"])
