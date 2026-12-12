import importlib.util
from pathlib import Path
import sys
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "research" / "lukyanovo-metrical-book" / "name_search.py"
SPEC = importlib.util.spec_from_file_location("lukyanovo_name_search", SCRIPT)
names = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = names
SPEC.loader.exec_module(names)


class LukyanovoNameSearchTests(unittest.TestCase):
    def test_maria_search_forms_keep_name_and_evidence(self):
        maria = names.child_name("Мария", "Григорий Степанов Горшков", "F")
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

    def test_two_words_and_spouse_surnames_are_not_guessed(self):
        for written in ("Наталия Евдокимова", "Мария Воронина"):
            with self.subTest(written=written):
                name = names.written_name(written)
                self.assertEqual(name.display(), written)
                self.assertEqual((name.patronymic, name.surname), ("", ""))
        example = {
            "groom_as_written": "Григорий Степанов Горшков",
            "bride_as_written": "Наталия Евдокимова",
        }
        records = {role: name for role, name, _ in names.record_names("marriages", example)}
        self.assertEqual(records["bride"].display(), "Наталия Евдокимова")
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


if __name__ == "__main__":
    unittest.main()
