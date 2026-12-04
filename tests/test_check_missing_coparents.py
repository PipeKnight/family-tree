"""Co-parent audit fixtures and a smoke test of the public tree."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_missing_coparents as audit


def gedcom(families, extra=None):
    """Use fictitious adults with old dates so the public renderer can validate."""
    extra = extra or {}
    return "0 HEAD\n" + "".join(
        f"0 @{ref}@ INDI\n1 NAME Synthetic-do-not-print /{ref}/\n1 BIRT\n2 DATE 1830\n1 _PUBLIC Y\n"
        + extra.get(ref, "") for ref in "ABCDEFGHXYZ"
    ) + families + "0 TRLR\n"


def family(fid, partners, children=(), *, status="CONFIRMED", fields="", child_fields=""):
    return (f"0 @{fid}@ FAM\n" + "".join(f"1 _PARTNER @{partner}@\n" for partner in partners)
            + "".join(f"1 CHIL @{child}@\n" + child_fields for child in children)
            + f"1 _STATUS {status}\n" + fields)


def collect(contents):
    return audit.collect_leads(audit.render.parse(contents))


SOLO = family("F1", "A", "X", fields="1 _OTHER_PARENT UNKNOWN\n")
MARRIAGE = family("F2", "AB", fields="1 MARR Y\n")


class MissingCoparentTest(unittest.TestCase):
    def test_public_tree_audit_can_run_in_ci(self):
        path = Path(__file__).resolve().parents[1] / "data" / "public.ged"
        if not path.is_file():
            self.skipTest("no public dataset in this checkout")
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(audit.main([str(path), "--public", "--json"]), 0)
        report = json.loads(output.getvalue())
        for row in report["leads"]:
            self.assertIn(row["status"], {"already_candidate", "unexplored"})
            for field in ("child", "known_parent", "candidate"):
                self.assertRegex(row[field], r"^https://pipeknight\.github\.io/family-tree/tree/#p[0-9]+$")

    def test_exactly_one_parent_and_a_documented_spouse(self):
        leads = collect(gedcom(SOLO + MARRIAGE))
        self.assertEqual(leads, [{
            "child": "@X@", "known_parent": "@A@", "candidate": "@B@",
            "status": "unexplored", "other_candidate_already_in_tree": False,
            "reasons": ["documented_marriage"],
        }])

    def test_marriage_alone_cannot_confirm_children(self):
        for union in (
            family("F2", "AB"),  # family roles only
            family("F2", "AB", fields="1 MARR\n2 NOTE Unconfirmed story\n"),
            family("F2", "AB", fields="1 MARR Y\n2 _STATUS HYPOTHESIS\n"),
            family("F2", "AB", status="HYPOTHESIS", fields="1 MARR Y\n"),
        ):
            with self.subTest(union=union):
                self.assertEqual(collect(gedcom(SOLO + union)), [])
        self.assertEqual(collect(gedcom(SOLO.replace("CONFIRMED", "HYPOTHESIS") + MARRIAGE)), [])
        self.assertEqual(collect(gedcom(SOLO.replace("UNKNOWN", "DISTINCT_UNION") + MARRIAGE)), [])

    def test_distinguishes_existing_new_leads_and_records_multiple_unions(self):
        families = (SOLO + MARRIAGE +
                    family("F3", "AB", "Y") +
                    family("F4", "AC", "Z") +
                    family("F5", "AB", "X", status="HYPOTHESIS", child_fields="2 _INFERRED_COPARENT @B@\n"))
        leads = collect(gedcom(families))
        self.assertEqual({row["child"] for row in leads}, {"@X@"})  # Y and Z have two parents.
        by_candidate = {row["candidate"]: row for row in leads}
        self.assertEqual(by_candidate["@B@"]["status"], "already_candidate")
        self.assertEqual(by_candidate["@B@"]["reasons"], ["documented_marriage", "other_confirmed_child"])
        self.assertEqual(by_candidate["@C@"]["status"], "unexplored")
        self.assertEqual(by_candidate["@C@"]["reasons"], ["other_confirmed_child"])
        self.assertTrue(by_candidate["@C@"]["other_candidate_already_in_tree"])

    def test_honors_person_and_family_side_explicit_nonbirth_parentage(self):
        other_child = family("F2", "AB", "Y")
        for extra in (
            {"Y": "1 FAMC @F2@\n2 PEDI ADOPTED\n"},
            {"Y": "1 FAMC @F2@\n2 PEDI FOSTER\n"},
            {"Y": "1 ADOP\n2 FAMC @F2@\n"},
        ):
            with self.subTest(extra=extra):
                self.assertEqual(collect(gedcom(SOLO + other_child, extra)), [])
        self.assertEqual(collect(gedcom(SOLO + other_child.replace(
            "1 CHIL @Y@\n", "1 CHIL @Y@\n2 PEDI OTHER\n"))), [])
        self.assertEqual(collect(gedcom(SOLO + MARRIAGE, {"X": "1 FAMC @F1@\n2 PEDI ADOPTED\n"})), [])
        self.assertEqual(collect(gedcom(SOLO + other_child, {"Y": "1 FAMC @F2@\n2 PEDI BIRTH\n"}))[0]
                         ["reasons"], ["other_confirmed_child"])

    def test_cli_is_aggregate_by_default_and_public_links_only(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "synthetic.ged"
            path.write_text(gedcom(SOLO + MARRIAGE), encoding="utf-8-sig")
            bm = path.with_name("synthetic-ids.json")
            bm.write_text(json.dumps({"people": {f"@{c}@": f"p{i}" for i, c in enumerate("ABCDEFGHXYZ", 1)},
                                      "redirects": {}}), encoding="utf-8")
            for flags in ([], ["--public"]):
                stdout, stderr = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                    rc = audit.main([str(path), "--json", *flags])
                self.assertEqual(rc, 0, stderr.getvalue())
                raw = stdout.getvalue()
                for token in ("Synthetic", "@X@", "1830", work):
                    self.assertNotIn(token, raw)
                report = json.loads(raw)
                self.assertEqual(report["unexplored"], 1)
                self.assertEqual(report["children_with_leads"], 1)
                if flags:
                    self.assertEqual(report["leads"][0]["child"], audit.TREE_URL + "p9")
                else:
                    self.assertNotIn("leads", report)
            bm.write_text("null", encoding="utf-8")
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                self.assertEqual(audit.main([str(path), "--public"]), 2)
            self.assertNotIn(work, stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
