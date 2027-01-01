import importlib.util
from pathlib import Path
import sys
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "research" / "lukyanovo-metrical-book" / "name_search.py"
SPEC = importlib.util.spec_from_file_location("lukyanovo_name_search", SCRIPT)
names = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = names
SPEC.loader.exec_module(names)
BUILD_SPEC = importlib.util.spec_from_file_location("lukyanovo_metrical_build", SCRIPT.with_name("build.py"))
build = importlib.util.module_from_spec(BUILD_SPEC)
with patch.dict(sys.modules, {"name_search": names}):
    BUILD_SPEC.loader.exec_module(build)


class LukyanovoNameSearchTests(unittest.TestCase):
    def test_maria_search_forms_keep_name_and_evidence(self):
        maria = names.child_name("Мария", "Григорий Степанов Горшков", "F", "Имя восприемницы сверено по дублету.")
        self.assertEqual(maria.as_written, "Мария")
        self.assertEqual(maria.search_name, "Мария Григорьева Горшкова")
        self.assertEqual(maria.modern_search_name, "Мария Григорьевна Горшкова")
        self.assertEqual(maria.patronymic_basis, "from_named_father")
        self.assertEqual(maria.surname_basis, "father_surname_search_hypothesis")

    def test_uncertain_surname_and_foster_relationship(self):
        name = names.child_name("Мария", "Григорий Степанов Горшков?", "F")
        self.assertEqual(name.search_name, "Мария Григорьева")
        self.assertEqual(name.surname, "")
        for father, notes in (("Григорий? Степанов Горшков", ""), ("Григорий Степанов Горшков", "Воспитанница")):
            with self.subTest(father=father, notes=notes):
                self.assertEqual(names.child_name("Мария", father, "F", notes).search_name, "")

    def test_civil_record_keeps_child_surname_when_adding_patronymic(self):
        name = names.child_name("Мария Горбанова", "Лаврентий Сидоров Горбанов", "F", civil=True)
        self.assertEqual(name.modern_search_name, "Мария Лаврентьевна Горбанова")
        self.assertEqual(name.surname_basis, "recorded")

    def test_foundling_patronymic_is_not_a_father_or_surname(self):
        for year, mother, patronymic in ((1901, "Александра Иванова Владимирова", "Иванова"),
                                         (1904, "Анна Филиппова Верина?", "Сергеева")):
            row = {"record_id": f"church-{year}-births-F18", "series": "church", "sex": "F",
                   "child_as_written": "Васса", "mother_as_written": mother}

            def child(**changes):
                return next(names.record_names("births", {**row, **changes}))[1]

            self.assertEqual(child(father_as_written="[отец не указан]"), child())
            self.assertEqual(child().as_written, "Васса")
            self.assertEqual(child().search_name, "Васса " + patronymic)
            self.assertEqual(child().patronymic_basis, "other_record")
            self.assertEqual((child().surname, child().surname_basis), ("", ""))
            self.assertEqual(child(record_id=f"church-{year}-births-F19").search_name, "")
            self.assertEqual(child(mother_as_written="").search_name, "")
            self.assertEqual(child(child_as_written="Мария").search_name, "")
            self.assertNotEqual(child(father_as_written="Петр Ильин").patronymic_basis, "other_record")

    def test_other_record_applies_only_to_the_matching_bride(self):
        row = {"record_id": "church-1906-marriages-1", "groom_as_written": "Афанасий Степанов Горшков",
               "bride_as_written": "Татиана Петрова Чогунова?"}

        def bride(**changes):
            return next(name for role, name, _ in names.record_names("marriages", {**row, **changes})
                        if role == "bride")

        self.assertEqual(bride().as_written, row["bride_as_written"])
        self.assertEqual(bride().search_name, "Татьяна Петрова Голубева")
        self.assertEqual(bride().surname_basis, "other_record")
        self.assertEqual(bride(record_id="church-1906-marriages-2").search_name, "")
        self.assertEqual(bride(bride_as_written="Татиана Петрова").search_name, "")

    def test_two_words_and_spouse_surnames_are_not_guessed(self):
        for written in ("Наталия Евдокимова", "Мария Воронина"):
            with self.subTest(written=written):
                name = names.written_name(written)
                self.assertEqual(name.search_forms(), "")
                self.assertEqual((name.patronymic, name.surname), ("", ""))
        example = {
            "groom_as_written": "Григорий Степанов Горшков",
            "bride_as_written": "Наталия Евдокимова",
        }
        records = {role: name for role, name, _ in names.record_names("marriages", example)}
        self.assertEqual(records["bride"].as_written, "Наталия Евдокимова")
        self.assertEqual(records["bride"].search_forms(), "")
        self.assertEqual(records["groom"].modern_search_name, "Григорий Степанович Горшков")

    def test_death_derives_name_from_clear_paternal_clause_only(self):
        death = {"deceased_as_written": "Мария", "sex": "F"}
        daughter = names.deceased_name({**death, "relative_as_written": "дочь Григория Степанова Горшкова"})
        self.assertEqual(daughter.search_name, "Мария Григорьева Горшкова")
        for compatible in ("Мария Григорьева", "Мария Григорьевна", "Мария Горшкова"):
            with self.subTest(written=compatible):
                name = names.deceased_name({**death, "deceased_as_written": compatible,
                                            "relative_as_written": "дочь Григория Степанова Горшкова"})
                self.assertEqual(name.search_name, "Мария Григорьева Горшкова")
                self.assertEqual(name.as_written, compatible)
        conflict = names.deceased_name({**death, "deceased_as_written": "Мария Петрова",
                                       "relative_as_written": "дочь Григория Степанова Горшкова"})
        self.assertEqual(conflict.search_name, "")
        for relationship in ("жена Григория Степанова Горшкова", "дочь Наталии Евдокимовой", "дочь Григория? Степанова"):
            with self.subTest(relationship=relationship):
                name = names.deceased_name({**death, "relative_as_written": relationship})
                self.assertEqual(name.search_name, "")


class LukyanovoBookFormattingTests(unittest.TestCase):
    def test_age_retains_value_and_unit_category(self):
        for age, unit, expected in (
            ("1", "недель", "1 неделя"), ("7", "месяцев", "7 месяцев"),
            ("21", "лет", "21 год"), ("59", "лет", "59 лет"), ("66", "лет", "66 лет"),
            ("11", "дней", "11 дней"), ("?","[единица уточняется]", "? [единица уточняется]"),
        ):
            with self.subTest(age=age, unit=unit):
                self.assertEqual(build.age_at_death(age, unit), expected)

    def test_birth_search_is_a_separate_column(self):
        raw = {
            "act_no": "4", "sex": "F", "birth_os": "1908-03-25", "baptism_os": "1908-03-26",
            "child_as_written": "Мария", "locality_as_written": "село Лукьяново",
            "father_as_written": "Григорий Степанов Горшков", "mother_as_written": "Наталия Евдокимова",
            "godparents_as_written": "", "notes": "", "parish_frame": "271",
        }
        aliases = {"child": names.child_name("Мария", "Григорий Степанов Горшков", "F")}
        row = build.event_row("births", raw, {"parish": ("Ф-33/6/1360", "7772574")}, aliases)
        self.assertEqual(len(row), len(build.HEADERS["births"]))
        self.assertEqual(row[3], "Мария")
        self.assertEqual(row[4], "Мария Григорьева Горшкова / Мария Григорьевна Горшкова")
        self.assertEqual(row[6], raw["father_as_written"])


if __name__ == "__main__":
    unittest.main()
