"""Advisory ages and fail-closed public export; use only fictitious fixtures."""
from datetime import date
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import check_parent_ages as audit
import render


HEAD = "0 HEAD\n1 GEDC\n2 VERS 5.5.1\n1 CHAR UTF-8\n"


def person(ref, name, born="", extra="", public=False):
    return (f"0 @{ref}@ INDI\n1 NAME {name}\n"
            + ("1 _PUBLIC Y\n" if public else "")
            + (f"1 BIRT\n2 DATE {born}\n" if born else "") + extra)


def family(ref, parent, child, status="CONFIRMED", detail=""):
    return f"0 @{ref}@ FAM\n1 _STATUS {status}\n1 HUSB @{parent}@\n1 CHIL @{child}@\n{detail}"


def fixture_tree(*blocks):
    return render.parse(HEAD + "".join(blocks) + "0 TRLR\n")


def age(born, child):
    return audit.assess(audit.date_span(born), audit.date_span(child))


class ParentAgeBounds(unittest.TestCase):
    def test_exact_days_at_both_inclusive_edges(self):
        born = "15 JUN 1900"
        self.assertEqual(age(born, "14 JUN 1916"), ("too_young", 15, 15))
        self.assertEqual(age(born, "15 JUN 1916"), ("within_range", 16, 16))
        self.assertEqual(age(born, "14 JUN 1943"), ("within_range", 42, 42))
        self.assertEqual(age(born, "15 JUN 1943"), ("too_old", 43, 43))
        self.assertEqual(age(born, "14 JUN 1900"), ("too_young", -1, -1))

    def test_month_and_year_intervals_never_invent_january_first(self):
        self.assertEqual(age("1900", "1916"), ("inconclusive", 15, 16))
        self.assertEqual(age("1900", "1943"), ("inconclusive", 42, 43))
        self.assertEqual(age("FEB 1900", "JAN 1916"), ("too_young", 15, 15))
        self.assertEqual(age("FEB 1900", "MAR 1916"), ("within_range", 16, 16))
        self.assertEqual(age("FEB 1900", "FEB 1916"), ("inconclusive", 15, 16))
        self.assertEqual(audit.date_span("FEB 1904").latest, date(1904, 2, 29))

    def test_closed_and_open_ranges(self):
        self.assertEqual(age("BET 1888 AND 1891", "1920"), ("within_range", 28, 32))
        self.assertEqual(age("FROM 1870 TO 1875", "1920"), ("too_old", 44, 50))
        self.assertEqual(age("BEF 1878", "1922"), ("too_old", 44, None))
        self.assertEqual(age("AFT 1905", "1920"), ("too_young", None, 14))
        self.assertEqual(age("FROM 1901", "1920"), ("inconclusive", None, 19))
        self.assertEqual(age("TO DEC 1900", "1920"), ("inconclusive", 19, None))
        self.assertEqual(audit.date_span("BET 1891 AND 1888"), audit.UNKNOWN)

    def test_abt_and_other_undefined_precisions_are_not_time_bounds(self):
        for value in ("", "ABT 1800", "CAL 1800", "EST 1800", "INT 1800 (about)",
                      "@#DJULIAN@ 1 AUG 1800", "JULIAN 1800", "29 FEB 1900", "(before baby was born)"):
            with self.subTest(value=value):
                self.assertEqual(age(value, "1920"), ("unknown", None, None))
        self.assertEqual(audit.date_span("@#DGREGORIAN@ 15 JUN 1890"),
                         audit.date_span("GREGORIAN 15 JUN 1890"))
        self.assertEqual(age("29 FEB 1904", "28 FEB 1921"), ("within_range", 16, 17))

    def test_conflicting_birth_dates_widen_bounds(self):
        parent = fixture_tree(person("P", "Parent /Example/", "1900", "1 BIRT\n2 DATE 1902\n"))[1]
        broad = audit.birth_span(parent)
        self.assertEqual(broad, audit.Span(date(1900, 1, 1), date(1902, 12, 31)))
        self.assertEqual(audit.assess(broad, audit.date_span("1917")), ("inconclusive", 14, 17))
        parent = fixture_tree(person("P", "Parent /Example/", "1900", "1 BIRT\n2 DATE ABT 1902\n"))[1]
        self.assertEqual(audit.birth_span(parent), audit.UNKNOWN)

    def test_nominal_year_is_not_taken_from_ranges_phrases_or_disagreement(self):
        def year(value, extra=""):
            return audit.stated_birth_year(fixture_tree(person("P", "Parent /Example/", value, extra))[1])
        for value in ("ABT 1800", "CAL 14 FEB 1800", "EST JAN 1800", "JAN 1800", "14 FEB 1800"):
            with self.subTest(value=value):
                self.assertEqual(year(value), 1800)
        for value in ("BET 1800 AND 1801", "BEF 1800", "AFT 1800", "TO 1800", "FROM 1800 TO 1801",
                      "INT 1800 (about)", "ABT JULIAN 1800", "ABT 31 FEB 1800", ""):
            with self.subTest(value=value):
                self.assertIsNone(year(value))
        self.assertIsNone(year("1800", "1 BIRT\n2 DATE ABT 1801\n"))
        self.assertIsNone(year("1800", "1 BIRT\n2 DATE BET 1800 AND 1800\n"))
        self.assertEqual(year("1800", "1 BIRT\n2 DATE ABT 14 FEB 1800\n"), 1800)


class AuditScopeAndCLI(unittest.TestCase):
    def test_biological_claims_dedup_without_upgrading_hypothesis(self):
        roots = fixture_tree(person("P", "Parent /Example/", "1830"), person("Q", "Other /Example/", "1850"),
                          person("C", "Child /Example/", "1890"), person("D", "Younger /Example/", "1893"),
                          family("F", "P", "C"), family("G", "P", "C", "HYPOTHESIS"),
                          family("H", "Q", "C", "HYPOTHESIS"), family("I", "Q", "D", "UNVERIFIED"))
        result = audit.audit(roots)
        self.assertEqual(result["audited_links"], 3)
        self.assertEqual(result["counts"]["confirmed"]["too_old"], 1)
        self.assertEqual(result["counts"]["hypothesis"]["within_range"], 1)
        self.assertEqual(result["counts"]["unverified"]["inconclusive"], 1)
        self.assertNotIn("findings", result)
        self.assertNotIn("Example", json.dumps(result))

    def test_nonbiological_links_and_partner_only_families_do_not_count(self):
        roots = fixture_tree(person("P", "Parent /Example/", "1830"), person("Q", "Other /Example/", "1850"),
                          person("C", "Child /Example/", "1890", "1 FAMC @A@\n2 PEDI ADOPTED\n"
                                 "1 FAMC @F@\n2 PEDI FOSTER\n1 ADOP\n2 FAMC @E@\n3 ADOP HUSB\n"
                                 "1 FAMC @B@\n2 PEDI BIRTH\n"),
                          family("A", "P", "C"), family("B", "Q", "C"), family("F", "P", "C"),
                          family("E", "P", "C"), family("S", "P", "C", detail="2 _PARENTAGE STEP\n"),
                          "0 @M@ FAM\n1 HUSB @P@\n1 WIFE @Q@\n1 MARR Y\n", "0 @R@ FAM\n1 CHIL @C@\n")
        report = audit.audit(roots)
        self.assertEqual(report["audited_links"], 1)
        self.assertEqual(report["excluded_nonbiological_assertions"], 4)

    def test_member_uncertainty_never_upgrades_a_family(self):
        def evidence(family_status, member_status):
            roots = fixture_tree(person("P", "Parent /Example/", "1830"), person("C", "Child /Example/", "1890"),
                              family("F", "P", "C", family_status, f"2 _STATUS {member_status}\n"))
            return audit.parent_claims(roots)[1][("@P@", "@C@")]
        self.assertEqual(evidence("CONFIRMED", "HYPOTHESIS"), "hypothesis")
        self.assertEqual(evidence("UNVERIFIED", "HYPOTHESIS"), "hypothesis")
        self.assertEqual(evidence("HYPOTHESIS", "CONFIRMED"), "hypothesis")
        self.assertEqual(evidence("CONFIRMED", "UNVERIFIED"), "unverified")

    def test_estimates_only_for_unresolved_links_and_only_outside_16_to_42(self):
        def compare(parent_date, child_date):
            return audit.audit(fixture_tree(person("P", "Parent /Example/", parent_date), person(
                "C", "Child /Example/", child_date), family("F", "P", "C", "HYPOTHESIS")))
        for borndate, childdate, base, estimate in (
                ("ABT 1830", "1845", "unknown", "estimated_too_young"),
                ("1830", "1873", "inconclusive", "estimated_too_old"),
                ("1830", "ABT 1874", "unknown", "estimated_too_old"),
                ("ABT 1830", "1846", "unknown", None),
                ("ABT 1830", "1872", "unknown", None),
                ("BET 1830 AND 1831", "ABT 1876", "unknown", None),
                ("1830", "1874", "too_old", None),
                ("1 JAN 1830", "15 DEC 1845", "too_young", None)):
            with self.subTest(borndate=borndate, childdate=childdate):
                report = compare(borndate, childdate)
                self.assertEqual(report["audited_links"], 1)
                self.assertEqual(report["counts"]["hypothesis"][base], 1)
                self.assertEqual(report["estimated_counts"]["hypothesis"], {
                    key: int(key == estimate) for key in audit.ESTIMATED_OUTCOMES})
                self.assertNotIn("findings", report)

    def test_public_cli_returns_stable_urls_while_private_default_returns_counts(self):
        public_source = HEAD + person("P", "Parent /Example/", "1830", public=True) + person(
            "C", "Child /Example/", "1890", public=True) + family("F", "P", "C") + "0 TRLR\n"
        with tempfile.TemporaryDirectory() as workdir:
            path = Path(workdir) / "sample.ged"
            path.write_text(public_source, encoding="utf-8")
            path.with_name("sample-ids.json").write_text(json.dumps({
                "people": {"@P@": "p17", "@C@": "p90"}, "redirects": {}}), encoding="utf-8")
            base = [sys.executable, "-B", str(SCRIPTS / "check_parent_ages.py"), "--json", str(path)]
            proc = subprocess.run(base, capture_output=True, encoding="utf-8", check=True)
            self.assertNotIn("Example", proc.stdout)
            self.assertNotIn("findings", json.loads(proc.stdout))
            proc = subprocess.run(base + ["--public"], capture_output=True, encoding="utf-8", check=True)
            row, = json.loads(proc.stdout)["findings"]
            self.assertEqual(row["parent"]["url"], audit.TREE_URL + "p17")
            self.assertEqual(row["child"]["url"], audit.TREE_URL + "p90")
            self.assertEqual(row["outcome"], "too_old")
            self.assertNotIn("nominal_age", row)
            path.write_text(public_source.replace("2 DATE 1830", "2 DATE ABT 1830"), encoding="utf-8")
            proc = subprocess.run(base + ["--public"], capture_output=True, encoding="utf-8", check=True)
            row, = json.loads(proc.stdout)["findings"]
            self.assertEqual(row["outcome"], "estimated_too_old")
            self.assertEqual(row["nominal_age"], 60)
            self.assertIsNone(row["age_min"])
            self.assertIsNone(row["age_max"])
            path.write_text(public_source.replace("1 _PUBLIC Y\n", ""), encoding="utf-8")
            proc = subprocess.run(base + ["--public"], capture_output=True, encoding="utf-8")
            self.assertEqual(proc.returncode, 2)
            self.assertNotIn("Example", proc.stderr)
            self.assertFalse(proc.stdout)
