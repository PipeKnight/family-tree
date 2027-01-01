"""Synthetic local-only tests; no private data required."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_tree_parity.py"
BASE = """0 HEAD
0 @A@ INDI
1 NAME SyntheticSensitivePerson
1 FAMS @F@
0 @B@ INDI
1 FAMS @F@
0 @C@ INDI
1 FAMC @F@
0 @D@ INDI
0 @F@ FAM
1 HUSB @A@
1 WIFE @B@
1 CHIL @C@
1 _STATUS CONFIRMED
1 MARR Y
0 TRLR
"""


class ParityTest(unittest.TestCase):
    def compare(self, a, b):
        with tempfile.TemporaryDirectory() as tmp:
            left, right = (Path(tmp) / s for s in ("public.ged", "private.ged"))
            left.write_text(a, encoding="utf-8-sig")
            right.write_text(b, encoding="utf-8")
            p = subprocess.run([sys.executable, str(SCRIPT), str(left), str(right)],
                               capture_output=True, text=True, check=False)
            output = p.stdout + p.stderr
            for secret in ("SyntheticSensitivePerson", "do-not-print", "@A@", tmp):
                self.assertNotIn(secret, output)
            return p.returncode, output

    def test_equal_with_different_ancillary_data_and_order(self):
        changed = BASE.replace("SyntheticSensitivePerson",
            "Anonymous\n1 BIRT\n2 DATE do-not-print\n1 ASSO @D@\n2 _HYPOTHESIS KINSHIP")
        changed = changed.replace("1 HUSB @A@\n1 WIFE @B@", "1 WIFE @B@\n1 HUSB @A@")
        changed = changed.replace("1 MARR Y", "1 MARR\n2 DATE do-not-print")
        self.assertEqual(self.compare(BASE, changed)[0], 0)

    def test_same_counts_different_ids_and_roles(self):
        for changed, expected in (
            (BASE.replace("@D@", "@E@"), "people"),
            (BASE.replace("@F@", "@G@"), "families"),
            (BASE.replace("CHIL @C@", "CHIL @D@"), "family_member_roles"),
            (BASE.replace("HUSB @A@", "_PARTNER @A@"), "family_member_roles"),
            (BASE.replace("1 FAMC @F@", "1 FAMS @F@"), "person_family_memberships"),
        ):
            with self.subTest(expected=expected):
                code, msg = self.compare(BASE, changed)
                self.assertEqual(code, 1)
                self.assertIn(expected + ":", msg)

    def test_relationship_flags(self):
        lone = BASE.replace("1 WIFE @B@\n", "").replace("0 @B@ INDI\n1 FAMS @F@", "0 @B@ INDI")
        for a, b, expected in (
            (BASE, BASE.replace("CHIL @C@", "CHIL @C@\n2 _STATUS HYPOTHESIS"), "child_statuses"),
            (BASE, BASE.replace("FAMC @F@", "FAMC @F@\n2 PEDI ADOPTED"), "pedigree_types"),
            (BASE, BASE.replace("FAMC @F@", "FAMC @F@\n1 ADOP\n2 FAMC @F@\n3 ADOP HUSB"), "adoption_links"),
            (BASE, BASE.replace("_STATUS CONFIRMED", "_STATUS HYPOTHESIS"), "family_statuses"),
            (lone, lone.replace("CHIL @C@", "CHIL @C@\n1 _OTHER_PARENT UNKNOWN"), "other_parent_scopes"),
            (BASE, BASE.replace("MARR Y", "MARR\n2 NOTE do-not-print"), "recorded_marriages"),
            (BASE, BASE.replace("CHIL @C@", "CHIL @C@\n2 _INFERRED_COPARENT @B@"), "inferred_coparents"),
        ):
            with self.subTest(expected=expected):
                code, msg = self.compare(a, b)
                self.assertEqual(code, 1)
                self.assertIn(expected + ":", msg)

    def test_invalid_fails_closed_even_when_both_inputs_match(self):
        for bad in (BASE.replace("0 TRLR", ""), BASE.replace("1 WIFE @B@", "1 WIFE @MISSING@"),
                    BASE.replace("0 @D@ INDI", "0 @A@ INDI"), "not a GEDCOM"):
            self.assertEqual(self.compare(bad, bad)[0], 2)


if __name__ == "__main__":
    unittest.main()
