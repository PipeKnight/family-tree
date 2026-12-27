"""Keep the Karakan household distinct from the Bitki family with a daughter Lyuda."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import render


class SuminFamilyTests(unittest.TestCase):
    def test_sisters_and_old_card_links(self):
        data = ROOT / "data"
        tree = render.build_data(
            render.parse((data / "public.ged").read_text(encoding="utf-8")),
            public=True,
            bookmarks=json.loads((data / "public-ids.json").read_text(encoding="utf-8")),
        )
        people = tree["people"]
        for old, current in [("p1514", "p1516"), ("p1515", "p1517"), ("p1520", "p1513")]:
            self.assertNotIn(old, people)
            self.assertEqual(tree["redirects"][old], current)

        galina, lyudmila = people["p1513"], people["p1526"]
        self.assertEqual(galina["name"], "Галина Михайловна Неустроева")
        self.assertIn("Галина Михайловна Сумина", galina["aliases"])
        self.assertEqual(galina["surnameEvidence"], "hypothesis")
        self.assertEqual(lyudmila["name"], "Людмила Михайловна Турченкова")
        self.assertEqual(people["p1517"]["name"], "Евдокия Яковлевна Сумина")
        self.assertEqual(galina["asChild"], lyudmila["asChild"])
        self.assertEqual(len(galina["asChild"]), 1)
        family = tree["families"][galina["asChild"][0]]
        self.assertCountEqual(family["partners"], ["p1516", "p1517"])
        self.assertEqual(family["status"], "confirmed")
        self.assertNotIn("p1521", family["children"])
        self.assertIn({"id": "p1521", "kind": "IDENTITY"}, lyudmila["researchLinks"])
        self.assertNotIn("p1520", [link["id"] for link in galina.get("researchLinks", [])])
