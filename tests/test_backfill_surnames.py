from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from backfill_surnames import find_edits, gendered, rewrite
from render import parse


def person(ref, sex, name, extra="", cited=True):
    return f"0 @{ref}@ INDI\n1 SEX {sex}\n1 NAME {name}\n{extra}" + ("1 SOUR @S1@\n" if cited else "")


def family(ref, father, *children, status="CONFIRMED"):
    return f"0 @{ref}@ FAM\n1 HUSB @{father}@\n1 _STATUS {status}\n" + "".join(
        f"1 CHIL @{child}@\n" for child in children)


def ged(*records):
    return "0 HEAD\n1 SOUR TEST\n" + "".join(records) + "0 @S1@ SOUR\n1 TITL Census\n0 TRLR\n"


class BackfillTests(unittest.TestCase):
    def test_cited_son_supplies_father_and_sister_without_overwriting(self):
        raw = ged(person("I990", "M", "Евдоким Васильев"),
                  person("I991", "M", "Козьма /Волков/"),
                  person("I992", "F", "Наталья /Барышникова/"),
                  person("I993", "F", "Анна /Волкова/"),
                  family("F990", "I990", "I991", "I992", "I993")).replace("\n", "\r\n")
        edits, stats = find_edits(parse(raw))
        self.assertEqual({ref: e.surname for ref, e in edits.items()},
                         {"@I990@": "Волков", "@I992@": "Волкова", "@I993@": "Волкова"})
        self.assertEqual((stats["paternal"], stats["maiden"], stats["maiden_role"]), (1, 1, 1))
        output = rewrite(raw, edits)
        self.assertNotIn("\n", output.replace("\r\n", ""))
        nodes = parse(output)
        n = next(p for p in nodes if p.xref == "@I992@")
        first, maiden = n.all("NAME")
        self.assertEqual(first.value, "Наталья /Барышникова/")
        self.assertEqual(maiden.get("TYPE"), "maiden")
        self.assertEqual(maiden.get("_NAME_EVIDENCE"), "HYPOTHESIS")
        self.assertEqual(find_edits(nodes)[0], {})

    def test_conflict_blocks_even_if_second_name_is_uncited(self):
        raw = ged(person("I990", "M", "Пётр /Иванов/"),
                  person("I991", "F", "Анна"),
                  person("I992", "M", "Иван /Петров/", cited=False),
                  family("F990", "I990", "I991", "I992"))
        self.assertEqual(find_edits(parse(raw)), ({}, {"conflicting_family_surnames": 1}))

    def test_untyped_female_surname_is_not_an_anchor(self):
        raw = ged(person("I990", "M", "Пётр"), person("I991", "F", "Анна /Иванова/"),
                  person("I992", "F", "Мария"), family("F990", "I990", "I991", "I992"))
        self.assertEqual(find_edits(parse(raw))[0], {})
        typed = raw.replace("Анна /Иванова/\n", "Анна /Иванова/\n2 TYPE maiden\n")
        self.assertEqual(find_edits(parse(typed))[0]["@I992@"].surname, "Иванова")

    def test_skip_nonbirth_hypothesis_and_mask(self):
        raw = ged(person("I990", "M", "Пётр /Иванов/"),
                  person("I991", "F", "Анна", "1 FAMC @F990@\n2 PEDI ADOPTED\n"),
                  person("I992", "F", "А***а", "1 _PUBLIC_MODE MASKED\n"),
                  person("I993", "M", "Иван"), family("F990", "I990", "I991", "I992"),
                  family("F991", "I990", "I993", status="HYPOTHESIS"))
        self.assertEqual(find_edits(parse(raw))[0], {})

    def test_full_record_can_keep_an_existing_alias(self):
        alias = "1 NAME Анна /Другова/\n2 TYPE aka\n"
        raw = ged(person("I990", "M", "Пётр /Иванов/"),
                  person("I991", "F", "Анна /Петрова/", alias),
                  family("F990", "I990", "I991"))
        edits, _ = find_edits(parse(raw))
        self.assertIn(alias, rewrite(raw, edits))
        self.assertEqual(edits["@I991@"].surname, "Иванова")
        limited = raw.replace(alias, alias + "1 _PUBLIC_MODE NAMEONLY\n")
        self.assertEqual(find_edits(parse(limited))[0], {})

    def test_do_not_cascade(self):
        raw = ged(person("I990", "M", "Пётр /Волков/"), person("I991", "M", "Иван"),
                  person("I992", "F", "Мария"), family("F990", "I990", "I991"), family("F991", "I991", "I992"))
        edits, _ = find_edits(parse(raw))
        self.assertEqual(set(edits), {"@I991@"})
        self.assertEqual(find_edits(parse(rewrite(raw, edits)))[0], {})

    def test_reviewed_spellings_are_local_and_preserve_existing_form(self):
        def sample(father):
            return ged(person(father, "M", "Федот /Маслеников/"),
                       person("I991", "M", "Максим /Масленников/"),
                       person("I992", "F", "Варвара /Масленникова/"),
                       person("I993", "M", "Пётр"),
                       family("F990", father, "I991", "I992", "I993"))
        raw = sample("I129")
        edits, _ = find_edits(parse(raw))
        self.assertEqual(edits["@I992@"].surname, "Масленникова")
        self.assertEqual(edits["@I993@"].surname, "Маслеников")
        self.assertIn("1 NAME Максим /Масленников/", rewrite(raw, edits))
        self.assertEqual(find_edits(parse(sample("I990")))[0], {})

    def test_unverified_similar_lupashin_spellings_do_not_bypass_conflicts(self):
        for other in ("Лупошин", "Лукашин"):
            with self.subTest(other=other):
                raw = ged(person("I990", "M", "Пётр /Лупашин/"),
                          person("I991", "M", f"Иван /{other}/"),
                          person("I992", "F", "Анна"),
                          family("F990", "I990", "I991", "I992"))
                self.assertEqual(find_edits(parse(raw)), ({}, {"conflicting_family_surnames": 1}))

    def test_gendered_names(self):
        self.assertEqual(gendered("Потоцкая", "M"), "Потоцкий")
        self.assertEqual(gendered("Масленников-Шевченко", "F"), "Масленникова-Шевченко")
        self.assertIsNone(gendered("Толстая", "M"))
