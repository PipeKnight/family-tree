"""Keep the seven named Kensha index entries discoverable on the public tree."""
import json
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]


class PenzaCensusCoverageTests(unittest.TestCase):
    def test_all_seven_kensha_index_rows_link_to_distinct_people(self):
        note = (ROOT / "research/penza-two-villages-1917.ru.md").read_text(encoding="utf-8")
        rows = re.findall(
            r"(?m)^\| (00179[2-8]) \| \[([^\]]+)\]"
            r"\(https://pipeknight.github.io/family-tree/tree/#(p\d+)\) \|", note,
        )
        self.assertEqual([int(row[0]) for row in rows], list(range(1792, 1799)))
        self.assertEqual(len({row[2] for row in rows}), 7)
        ids = json.loads((ROOT / "data/public-ids.json").read_text(encoding="utf-8"))
        by_alias = {alias: xref for xref, alias in ids["people"].items()}
        ged = (ROOT / "data/public.ged").read_text(encoding="utf-8-sig")
        for position, name, alias in rows:
            with self.subTest(position=position):
                self.assertIn(alias, by_alias)
                record = re.search(
                    rf"(?ms)^0 {re.escape(by_alias[alias])} INDI\n(.*?)(?=^0 )", ged,
                )
                self.assertIsNotNone(record)
                surname = "Лупашина" if position == "001798" else "Лупашин"
                self.assertIn(f"1 NAME {name} /{surname}/\n", record[1])
