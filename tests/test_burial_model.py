"""Burial remains separate from death and minimized approvals remain narrow."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import render


def parse_project(src):
    return render.build_data(render.parse(src), public=True)


class BurialModelTests(unittest.TestCase):
    def setUp(self):
        self.public = (ROOT / 'data/public.ged').read_text(encoding="utf-8")

    def test_confirmed_cemetery_entries_and_no_unapproved_burials(self):
        bookmarks = json.loads((ROOT / "data/public-ids.json").read_text(encoding="utf-8"))
        people = render.build_data(render.parse(self.public), public=True, bookmarks=bookmarks)["people"]
        expected = {"p7", "p48", "p96", "p97", "p98", "p99", "p181"}
        death_dates = {
            "p7": "1992", "p48": "2 NOV 2013", "p97": "9 AUG 2019",
            "p181": "1951",
            "p96": "INT 1991 (чтение надгробия)",
            "p99": "INT 1981 (чтение надгробия)",
        }
        actual = {ref for ref, person in people.items() if person["burial"]["place"]}
        historical_deaths = {
            "p923": "2 MAY 1919", "p925": "11 AUG 1919", "p1096": "10 DEC 1919",
        }
        self.assertEqual(actual, expected | historical_deaths.keys() | {"p936", "p1185", "p1333", "p1334", "p1365", "p1639", "p1765", "p1805", "p1807", "p1809", "p1811", "p1892"})
        self.assertEqual(people["p1765"]["name"], "Иван Васильевич Выродов")
        self.assertEqual(people["p1765"]["death"], {"date": "1842", "place": ""})
        self.assertEqual(people["p1765"]["burial"], {
            "date": "", "place": "Донской монастырь, Москва",
        })
        self.assertEqual(people["p1639"]["name"], "Матвей Иванов")
        self.assertEqual(people["p1639"]["death"], {"date": "22 APR 1783", "place": ""})
        self.assertEqual(people["p1639"]["burial"], {
            "date": "23 APR 1783", "place": "Новодевичий монастырь, Москва",
        })
        self.assertEqual(people["p1365"]["death"], {"date": "11 OCT 1879", "place": ""})
        self.assertEqual(people["p1365"]["burial"], {
            "date": "", "place": "Митрофаньевское кладбище, Санкт-Петербург",
        })
        vyshegorod = "село Вышегород, Верейский уезд, Московская губерния"
        for ref, death, burial in [("p1333", "28 JUN 1809", "29 JUN 1809"), ("p1334", "12 APR 1813", "")]:
            self.assertEqual(people[ref]["death"], {"date": death, "place": vyshegorod})
            self.assertEqual(people[ref]["burial"], {"date": burial, "place": vyshegorod})
        self.assertEqual(people["p1892"]["name"], "Иван Васильевич Шибаев")
        self.assertEqual(people["p1892"]["death"], {"date": "7 APR 1945", "place": ""})
        self.assertEqual(people["p1892"]["burial"], {"date": "", "place": "город Бютов"})
        self.assertEqual(people["p1893"]["name"], "Мария Шибаева")
        self.assertEqual(people["p1893"]["burial"], {"date": "", "place": ""})
        self.assertEqual(people["p1811"]["name"], "Федор Максимович Бирюков")
        self.assertEqual(people["p1811"]["burial"], {
            "date": "", "place": "деревня Васильевка, Сталинская область, Украинская ССР",
        })
        self.assertEqual(people["p1811"]["death"], {"date": "15 SEP 1943", "place": ""})
        self.assertEqual(people["p1812"]["name"], "Александра Максимовна Бирюкова")
        for key, when, locality in [
            ("p1807", "26 JAN 1944", "Кандалакшский район, Мурманская область"),
            ("p1809", "7 SEP 1944", "посёлок Сеннозеро, Карело-Финская ССР"),
        ]:
            self.assertEqual(people[key]["name"], "Иван Васильевич Жиляев")
            self.assertEqual(people[key]["burial"], {"date": "", "place": locality})
            self.assertEqual(people[key]["death"], {"date": when, "place": ""})
        self.assertEqual(people["p1805"]["name"], "Тимофей Николаевич Желяев")
        self.assertEqual(people["p1805"]["burial"], {
            "date": "", "place": "деревня Кропотово, Сычёвский район, Смоленская область",
        })
        self.assertEqual(people["p1805"]["death"], {"date": "27 NOV 1942", "place": ""})
        self.assertEqual(people["p936"]["burial"], {
            "date": "", "place": "кладбище села Лукьянова, Ленинская волость, Боровский уезд, Калужская губерния",
        })
        self.assertEqual(people["p936"]["death"], {
            "date": "13 OCT 1921", "place": "село Лукьяново, Ленинская волость, Боровский уезд, Калужская губерния",
        })
        self.assertEqual(people["p1185"]["burial"], {"date": "", "place": "Лукьяновское кладбище, Калужская губерния"})
        self.assertEqual(people["p1185"]["death"], {
            "date": "20 AUG 1922", "place": "село Лукьяново, Ленинская волость, Боровский уезд, Калужская губерния",
        })
        historical_locality = "село Лукьяново, Ильинская волость, Боровский уезд, Калужская губерния"
        for ref, death_date in historical_deaths.items():
            self.assertEqual(people[ref]["burial"], {"date": "", "place": historical_locality})
            self.assertEqual(people[ref]["death"], {"date": death_date, "place": historical_locality})
        for ref in expected:
            self.assertEqual(people[ref]["burial"], {"date":"", "place":"деревня Лукьяново, Малоярославецкий район, Калужская область, Россия"})
            death = {"date": death_dates.get(ref, ""), "place": ""}
            if ref == "p7":
                death["detail"] = "2-е число; месяц не читается"
            self.assertEqual(people[ref]["death"], death)
            self.assertTrue(people[ref]["deathRecorded"])

    def test_partially_read_stones_explicitly_label_uncertain_dates(self):
        bookmarks = json.loads((ROOT / "data/public-ids.json").read_text(encoding="utf-8"))
        people = render.build_data(render.parse(self.public), public=True, bookmarks=bookmarks)["people"]
        self.assertEqual(people["p181"]["name"], "Наталья Евдокимовна Барышникова")
        self.assertEqual(people["p181"]["birth"], {"date": "22 AUG 1879", "place": ""})
        self.assertEqual(people["p181"]["death"]["date"], "1951")
        self.assertEqual(people["p7"]["birth"]["date"], "7 APR 1908")
        self.assertEqual(people["p96"]["birth"]["date"], "INT 1929 (возможно 1923)")
        self.assertEqual(people["p99"]["birth"]["date"], "INT 1939 (чтение надгробия)")
        self.assertEqual(people["p97"]["birth"]["date"], "5 JAN 1931")

    def test_unapproved_interpretation_text_never_renders(self):
        for changed in (
            self.public.replace("INT 1929 (возможно 1923)", "INT 1929 (непроверенный адрес)"),
            self.public.replace("2-е число; месяц не читается", "личные сведения"),
        ):
            with self.subTest(changed=changed != self.public), self.assertRaises(ValueError):
                parse_project(changed)

    def test_minimized_permission_not_generalized(self):
        for burial in ("1 BURI\n2 PLAC Другое село\n", "1 BURI\n2 PLAC деревня Лукьяново, Малоярославецкий район, Калужская область, Россия\n2 DATE 2020\n",
                       "1 BURI\n2 PLAC деревня Лукьяново, Малоярославецкий район, Калужская область, Россия\n3 NOTE unwanted\n"):
            with self.subTest(burial=burial), self.assertRaisesRegex(ValueError, "individually approved locality"):
                parse_project(self.public.replace("1 BURI\n2 PLAC деревня Лукьяново, Малоярославецкий район, Калужская область, Россия\n", burial, 1))
        for ref in ("@I109@", "@I49@", "@I52@"):
            supplied = self.public.replace(f"0 {ref} INDI\n",f"0 {ref} INDI\n1 BURI\n2 PLAC деревня Лукьяново, Малоярославецкий район, Калужская область, Россия\n",1)
            with self.subTest(ref=ref), self.assertRaisesRegex(ValueError, "unsupported"):
                parse_project(supplied)

    def test_historical_death_place_and_burial_place_remain_distinct(self):
        ref = "@I136@"
        supplied = self.public.replace(f"0 {ref} INDI\n",f"0 {ref} INDI\n1 DEAT\n2 PLAC Екатеринбург\n1 BURI\n2 DATE 1870\n2 PLAC Верхний Тагил\n",1)
        p = next(p for p in parse_project(supplied)["people"].values() if p["burial"]["place"] == "Верхний Тагил")
        self.assertEqual(p["death"], {"date":"", "place":"Екатеринбург"})
        self.assertEqual(p["burial"], {"date":"1870", "place":"Верхний Тагил"})
        with self.assertRaisesRegex(ValueError, "burial place must be a locality"):
            parse_project(supplied.replace("2 DATE 1870\n2 PLAC Верхний Тагил\n","2 DATE 1870\n2 PLAC улица Городская\n",1))


if __name__ == "__main__":
    unittest.main()
