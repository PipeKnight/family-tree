from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_sibling_hypotheses as siblings
import render


class SiblingHypotheses(unittest.TestCase):
    def collect(self, first="HYPOTHESIS", second="CONFIRMED"):
        return siblings.collect(render.parse(f"""0 HEAD
0 @S@ INDI
1 SEX M
0 @M@ INDI
1 SEX F
0 @A@ INDI
0 @B@ INDI
0 @C@ INDI
0 @D@ INDI
1 FAMC @F4@
2 PEDI ADOPTED
0 @F1@ FAM
1 HUSB @S@
1 CHIL @A@
1 _STATUS {first}
0 @F2@ FAM
1 HUSB @S@
1 CHIL @B@
1 _STATUS {second}
0 @F3@ FAM
1 WIFE @M@
1 CHIL @B@
1 CHIL @C@
1 _STATUS HYPOTHESIS
0 @F4@ FAM
1 HUSB @S@
1 CHIL @D@
1 _STATUS HYPOTHESIS
0 TRLR
"""))

    def test_one_uncertain_common_father_is_a_lead_not_recursive(self):
        self.assertEqual(self.collect(), [
            ("@A@", "@B@", "@S@", "father"),
            ("@B@", "@C@", "@M@", "mother"),
        ])

    def test_confirmed_common_father_is_not_a_sibling_hypothesis(self):
        self.assertEqual(self.collect("CONFIRMED"), [("@B@", "@C@", "@M@", "mother")])
