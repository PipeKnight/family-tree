"""Synthetic public/private fixtures; no names from the family tree."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_patronymics as checker


def person(ref, name, extra="", *, masked=False):
    mode = "1 _PUBLIC_MODE MASKED\n" if masked else "1 BIRT\n2 DATE 1830\n"
    return f"0 @{ref}@ INDI\n1 NAME {name}\n1 _PUBLIC Y\n{mode}{extra}"


def family(ref, child, parent_slots, status="CONFIRMED", child_fields=""):
    return (f"0 @{ref}@ FAM\n" + "".join(f"1 {tag} @{parent}@\n" for tag, parent in parent_slots)
            + f"1 CHIL @{child}@\n{child_fields}1 _STATUS {status}\n")


def gedcom(*records):
    return "0 HEAD\n" + "".join(records) + "0 TRLR\n"


def audit(*records):
    return checker.audit(checker.render.parse(gedcom(*records)))


class CheckPatronymicsTest(unittest.TestCase):
    def test_masked_patronymic_not_confused_with_surname_or_given_name(self):
        father = person("a", "М***й /Б***с/", masked=True)
        for label, expected in (("И***н /Б***с/", "missing"), ("И***н", "missing"),
                                ("И***н М***ч /Б***с/", "masked"), ("И***н М***ч", "masked")):
            with self.subTest(label=label):
                report = audit(father, person("b", label, masked=True), family("f", "b", [("HUSB", "a")]))
                self.assertEqual(report[expected], 1)
                self.assertEqual(report["unconfirmed_father"], 1)

    def test_modern_historical_and_structured_given_forms(self):
        dad = person("a", "Феодор /Борисов/")
        for name in (
            "Иван Фёдорович /Борисов/", "Иван Фёдоров /Борисов/", "Марья Фёдорова /Борисова/",
            "Пётр /Борисов/\n2 GIVN Пётр Фёдорович", "Анна /Борисова/\n1 NAME Анна Фёдорова /Борисова/",
        ):
            with self.subTest(name=name):
                self.assertEqual(audit(dad, person("b", name), family("f", "b", [("HUSB", "a")]))
                                 ["recorded"], 1)
        self.assertEqual(audit(dad, person("b", "Иван /Фёдоров/"), family("f", "b", [("HUSB", "a")]))
                         ["missing"], 1)

    def test_only_confirmed_biological_father_counts(self):
        dad = person("a", "Феодор /Борисов/")
        for label, row, detail in (
            ("Hypothetical family", family("f", "b", [("HUSB", "a")], "HYPOTHESIS"), ""),
            ("Only a confirmed mother", family("f", "b", [("WIFE", "a")]), ""),
            ("Hypothetical child membership", family("f", "b", [("HUSB", "a")],
                                                     child_fields="2 _STATUS HYPOTHESIS\n"), ""),
            ("Foster child", family("f", "b", [("HUSB", "a")]), "1 FAMC @f@\n2 PEDI FOSTER\n"),
            ("Adopted child", family("f", "b", [("HUSB", "a")]), "1 ADOP\n2 FAMC @f@\n"),
            ("Inferred father", family("f", "b", [("HUSB", "a")],
                                      child_fields="2 _INFERRED_COPARENT @a@\n"), ""),
            ("Unknown partner role", family("f", "b", [("_PARTNER", "a")]), ""),
        ):
            with self.subTest(label=label):
                report = audit(dad, person("b", "Иван /Борисов/", detail), row)
                self.assertEqual(report["missing"], 0)
                self.assertEqual(report["unconfirmed_father"], 2)
        named_male = person("a", "Феодор /Борисов/", "1 SEX M\n")
        self.assertEqual(audit(named_male, person("b", "Иван /Борисов/"),
                               family("f", "b", [("_PARTNER", "a")]))["missing"], 1)

    def test_unresolved_name_or_conflicting_fathers_does_not_invent_a_patronymic(self):
        child = person("b", "Иван /Борисов/")
        dad = family("f", "b", [("HUSB", "a")])
        self.assertEqual(audit(person("a", "Имя неизвестно", masked=True), child, dad)["unnamed_father"], 1)
        self.assertEqual(audit(person("a", "Феодор"), person("c", "Павел"), child, dad,
                               family("f2", "b", [("HUSB", "c")]))["ambiguous_father"], 1)
        self.assertEqual(audit(person("a", "Феодор", "1 SEX F\n"), child, dad)["ambiguous_father"], 1)

    def test_cli_strict_public_blocks_gap_and_preserves_privacy(self):
        father = person("a", "Феодор /Борисов/")
        row = family("f", "b", [("HUSB", "a")])
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "tree.ged"
            path.with_name("tree-ids.json").write_text(json.dumps({
                "people": {"@a@": "p1", "@b@": "p2"}, "redirects": {}}), encoding="utf-8")
            for label, expected in (("Иван /Борисов/", 1), ("Иван Фёдорович /Борисов/", 0),
                                    ("Имя неизвестно", 0)):
                with self.subTest(label=label):
                    path.write_text(gedcom(father, person("b", label), row), encoding="utf-8")
                    stdout = io.StringIO()
                    with contextlib.redirect_stdout(stdout):
                        self.assertEqual(checker.main([str(path), "--strict", "--public", "--json"]), expected)
                    raw = stdout.getvalue()
                    self.assertNotIn("Борисов", raw)
                    report = json.loads(raw)
                    self.assertEqual(report["missing"], expected)
                    self.assertEqual(report["unnamed_person"], int(label == "Имя неизвестно"))
                    self.assertEqual([x["person"] for x in report["findings"]],
                                     [checker.TREE_URL + "p2"] if expected else [])

    def test_cli_is_advisory_and_does_not_require_unmasking(self):
        dad = person("a", "Г***й /Д***в/", masked=True)
        child = person("b", "И***н /Д***в/", masked=True)
        row = family("f", "b", [("HUSB", "a")])
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "tree.ged"
            path.write_text(gedcom(dad, child, row), encoding="utf-8-sig")
            bm = path.with_name("tree-ids.json")
            bm.write_text(json.dumps({"people": {"@a@": "p1", "@b@": "p2"}, "redirects": {}}), encoding="utf-8")
            for flags, expected in (([], 0), (["--strict"], 1), (["--public"], 0),
                                    (["--strict", "--public"], 0)):
                stdout, stderr = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                    rc = checker.main([str(path), "--json", *flags])
                self.assertEqual(rc, expected, stderr.getvalue())
                raw = stdout.getvalue()
                for token in ("Г***й", "И***н", "@a@", "@b@", work):
                    self.assertNotIn(token, raw)
                report = json.loads(raw)
                if "--public" in flags:
                    self.assertEqual(report["missing"], 0)
                    self.assertEqual(report["masked"], 1)
                    self.assertEqual(report["findings"], [])
                else:
                    self.assertEqual(report["missing"], 1)
                    self.assertNotIn("findings", report)
            bm.write_text("null", encoding="utf-8")
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                self.assertEqual(checker.main([str(path), "--public"]), 2)
            self.assertNotIn(work, stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
