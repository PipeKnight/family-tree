"""Guardrails for deliberately materialized indirect co-parent claims."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import render

PEOPLE = ["A", "B", "C", "D", "X", "Y", "Z"]
HEAD = "0 HEAD\n1 GEDC\n2 VERS 5.5.1\n1 CHAR UTF-8\n"
REASON = "2 NOTE Same locality and named sibling; verify the birth entry.\n"


def fam(ref, parents, children, status="HYPOTHESIS", extra=""):
    lines = f"0 @{ref}@ FAM\n1 _STATUS {status}\n"
    lines += "".join(f"1 {tag} @{p}@\n" for tag, p in zip(("HUSB", "WIFE", "_PARTNER"), parents))
    lines += "".join(f"1 CHIL @{child}@\n{detail}" for child, detail in children)
    return lines + extra


def member(child, candidate, note=REASON, source="Household register"):
    citation = f"2 SOUR {source}\n" if source else ""
    return child, f"2 _INFERRED_COPARENT @{candidate}@\n{note}{citation}"


def build(*families, records=None):
    people = "".join(f"0 @{p}@ INDI\n1 NAME Person /{p}/\n" + (records or {}).get(p, "") for p in PEOPLE)
    return render.build_data(render.parse(HEAD + people + "".join(families) + "0 TRLR\n"))


class InferredCoparentTests(unittest.TestCase):
    def test_allowed_with_independent_hypothetical_sibling_and_note_not_exposed(self):
        group = fam("F1", "AB", [member("X", "B"), ("Y", "")])
        data = build(group)
        self.assertEqual(data["families"]["f1"]["children"], ["p5", "p6"])
        self.assertEqual(data["families"]["f1"]["status"], "hypothesis")
        self.assertNotIn("birth entry", str(data))

    def test_independent_child_can_be_in_another_family_of_same_pair(self):
        inferred = fam("F1", "AB", [member("X", "B")])
        recorded = fam("F2", "BA", [("Y", "")], "CONFIRMED")
        self.assertEqual(build(inferred, recorded)["people"]["p5"]["asChild"], ["f1"])
        recorded_for_x = fam("F3", "AB", [("X", "")])
        with self.assertRaisesRegex(ValueError, "repeats the same parent pair"):
            build(inferred, recorded, recorded_for_x)

    def test_no_self_support_recursive_inference_or_sibling_closure(self):
        hypothesis = fam("F1", "AB", [member("X", "B")])
        alternatives = (
            (),
            (fam("F2", "AB", [("X", "")]),),
            (fam("F2", "AB", [member("Y", "B")]),),
            (fam("F2", "AC", [("Y", "")]), fam("F3", "BD", [("Y", "")])),
            (fam("F2", "AB", [("Y", "")]),),
        )
        for fields in alternatives[:-1]:
            with self.subTest(fields=fields), self.assertRaisesRegex(ValueError, "another independently recorded"):
                build(hypothesis, *fields)
        with self.assertRaisesRegex(ValueError, "another independently recorded"):
            build(hypothesis, *alternatives[-1], records={"Y": "1 FAMC @F2@\n2 PEDI ADOPTED\n"})

    def test_no_automatic_inference_from_unmarked_sibling_group(self):
        given = fam("F1", "AB", [("Y", "")], "CONFIRMED")
        solo = fam("F2", "A", [("X", "")], "CONFIRMED", "1 _OTHER_PARENT UNKNOWN\n")
        siblings = fam("F3", "", [("X", ""), ("Y", "")], "CONFIRMED")
        data = build(given, solo, siblings)
        self.assertEqual(data["people"]["p5"]["asChild"], ["f2", "f3"])
        self.assertEqual(data["families"]["f2"]["partners"], ["p1"])
        self.assertEqual(data["families"]["f3"]["partners"], [])

    def test_malformed_markers_fail_instead_of_being_ignored(self):
        cases = (
            ([member("X", "C"), ("Y", "")], "HYPOTHESIS", "AB", "", "one named candidate"),
            ([member("X", "B", ""), ("Y", "")], "HYPOTHESIS", "AB", "", "nonempty CHIL.NOTE"),
            ([member("X", "B", source=""), ("Y", "")], "HYPOTHESIS", "AB", "", "nonempty CHIL.SOUR"),
            ([member("X", "B"), ("Y", "")], "CONFIRMED", "AB", "", "biological HYPOTHESIS"),
            ([member("X", "B"), ("Y", "")], "UNVERIFIED", "AB", "", "biological HYPOTHESIS"),
            ([member("X", "B"), ("Y", "")], "HYPOTHESIS", "ABC", "", "two-parent"),
            ([member("X", "B"), ("X", ""), ("Y", "")], "HYPOTHESIS", "AB", "", "unique CHIL"),
            ([member("X", "B", REASON + "2 _INFERRED_COPARENT @A@\n"), ("Y", "")],
             "HYPOTHESIS", "AB", "", "one named candidate"),
            ([("X", ""), ("Y", "")], "HYPOTHESIS", "AB", "1 _INFERRED_COPARENT @B@\n", "child of FAM.CHIL"),
        )
        for children, status, parents, extra, message in cases:
            with self.subTest(children=children, status=status, parents=parents, extra=extra):
                with self.assertRaisesRegex(ValueError, message):
                    build(fam("F1", parents, children, status, extra))
        with self.assertRaisesRegex(ValueError, "biological HYPOTHESIS"):
            build(fam("F1", "AB", [member("X", "B"), ("Y", "")]),
                  records={"X": "1 FAMC @F1@\n2 PEDI FOSTER\n"})

    def test_confirmed_solo_anchor_does_not_upgrade_candidate(self):
        inferred = fam("F1", "AB", [member("X", "B"), ("Y", "")])
        solo = lambda p, status, scope: fam("F2", p, [("X", "")], status, f"1 _OTHER_PARENT {scope}\n")
        data = build(inferred, solo("A", "CONFIRMED", "UNKNOWN"))
        self.assertEqual([data["families"][f]["status"] for f in data["people"]["p5"]["asChild"]],
                         ["hypothesis", "confirmed"])
        for p, status, scope, error in (
                ("B", "CONFIRMED", "UNKNOWN", "conflicts with confirmed"),
                ("A", "CONFIRMED", "DISTINCT_UNION", "redundant one-parent"),
                ("A", "HYPOTHESIS", "UNKNOWN", "redundant one-parent")):
            with self.subTest(p=p, scope=scope, status=status), self.assertRaisesRegex(ValueError, error):
                build(inferred, solo(p, status, scope))

    def test_competing_candidates_need_independently_attributed_hypotheses(self):
        first = fam("F1", "AB", [member("X", "B", source="First search return"), ("Y", "")])
        second = lambda source: fam("F2", "AC", [member("X", "C", source=source), ("Z", "")])
        self.assertEqual(build(first, second("Census entry"))["people"]["p5"]["asChild"], ["f1", "f2"])
        with self.assertRaisesRegex(ValueError, "competing inferred co-parents"):
            build(first, second("First search return"))
        with self.assertRaisesRegex(ValueError, "competing inferred co-parents"):
            build(first, fam("F2", "AC", [("X", "")]))
        with self.assertRaisesRegex(ValueError, "competing inferred co-parents"):
            build(first, fam("F2", "AC", [("X", "2 SOUR Census entry\n")], "UNVERIFIED"))

    def test_one_confirmed_parent_allows_one_unconfirmed_candidate_only(self):
        anchor = fam("F1", "A", [("X", "")], "CONFIRMED")
        bystander = fam("F2", "B", [("X", "")])
        third = fam("F3", "C", [("X", "")])
        self.assertEqual(len(build(anchor, bystander)["people"]["p5"]["asChild"]), 2)
        with self.assertRaisesRegex(ValueError, "more than one candidate for the missing"):
            build(anchor, bystander, third)
        adopted = build(anchor, bystander, third, records={"X": "1 FAMC @F3@\n2 PEDI ADOPTED\n"})
        self.assertTrue(adopted["families"]["f3"]["distinctParentage"])
