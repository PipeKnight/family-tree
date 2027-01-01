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
        omsk = {
            "p3399": "Иван Романович Немыкин",
            "p3400": "Павел Романович Немыкин",
            "p3401": "Федор Павлович Немыкин",
        }
        # The Kozlov records give a cemetery, without specifying the place of death.
        lobkovo = {
            "p4519": ("28 JAN 1914", "29 JAN 1914"),
            "p4520": ("2 SEP 1913", "5 SEP 1913"),
            "p4521": ("23 JUL 1910", "24 JUL 1910"),
            "p4522": ("17 FEB 1899", "19 FEB 1899"),
            "p4523": ("12 AUG 1900", "14 AUG 1900"),
        }
        for ref, (death, burial) in lobkovo.items():
            self.assertEqual(people[ref]["death"], {"date": death, "place": ""})
            self.assertEqual(people[ref]["burial"], {
                "date": burial, "place": "Калитниковое кладбище, Москва, Московская губерния",
            })
        # Яузская больница, 203/776/951, жен. № 86. Название кладбища исправлено в книге.
        self.assertEqual(people["p4436"]["death"], {"date": "24 APR 1903", "place": ""})
        self.assertEqual(people["p4436"]["burial"], {
            "date": "26 APR 1903", "place": "Калитниковое кладбище, Москва, Московская губерния",
        })
        self.assertIn({"id": "p4436", "kind": "IDENTITY"}, people["p4575"]["researchLinks"])
        self.assertIn({"id": "p4433", "kind": "IDENTITY"}, people["p4574"]["researchLinks"])
        # Острицы, 1901, жен. № 6. Место смерти Веры в книге отдельно не указано.
        self.assertEqual(people["p4468"]["birth"], {"date": "26 SEP 1900", "place": ""})
        self.assertEqual(people["p4468"]["death"], {"date": "29 JAN 1901", "place": ""})
        self.assertEqual(people["p4468"]["burial"], {
            "date": "31 JAN 1901",
            "place": "приходское кладбище Благовещенской церкви, село Острицы, Гжатский уезд, Смоленская губерния",
        })
        self.assertEqual(actual, expected | historical_deaths.keys() | omsk.keys() | lobkovo.keys() | {
            "p4468",
            "p4572", "p4573", "p4430", "p4436", "p4576", "p4580", "p4603", "p4236", "p4238", "p4310", "p4326", "p4328", "p4424",
            "p2374", "p2384", "p2394", "p4189", "p4191", "p4206",
            "p4132", "p4150", "p4152", "p4154", "p4180", "p4182", "p4185",
            "p4090", "p4098", "p4047", "p2605", "p2633", "p2636", "p2665", "p2809", "p2839",
            "p2867", "p2869", "p2872", "p2883", "p2891", "p2940", "p2947", "p2965", "p2996", "p3009",
            "p936", "p1185", "p1333", "p1334", "p1365", "p1639", "p1765", "p1805", "p1807", "p1809", "p1811", "p1892",
            "p3247", "p3254", "p3263", "p3268", "p3272", "p3334", "p3390", "p3515", "p3834", "p3845", "p3893", "p3916", "p3931", "p3937", "p3940", "p3953", "p3957", "p2019", "p2027", "p2041", "p2195", "p2199", "p2206", "p2214", "p2218", "p2500", "p2507", "p2508", "p2509",
        })
        for ref, name, death, burial in (
            ("p2374", "Александр Дмитриевич Неустроев", "17 JUL 1942",
             "около деревни Кулотино, Демянский район, Новгородская область"),
            ("p2384", "Григорий Антонович Неустроев", "3 MAR 1944",
             "дивизионное кладбище, деревня Красная Горка, Псковский район, Ленинградская область"),
            ("p2394", "Петр Павлович Неустроев", "23 JUL 1943",
             "братская могила у шахты, Боково-Антрацитовский район, Ворошиловградская область"),
            ("p4189", "Максим Нефедович Неустроев", "23 DEC 1943",
             "балка севернее хутора Стаханова, Запорожская область"),
            ("p4191", "Николай Макарович Неустроев", "15 DEC 1944",
             "Дрегейпаланк, Венгрия"),
            ("p4206", "Иван Иванович Неустроев", "10 MAY 1943",
             "юго-западнее Красного Бора, Тосненский район, Ленинградская область"),
            ("p4132", "Иван Иванович Немыкин", "29 MAY 1942", "с. Муром"),
            ("p4150", "Никифор Фатеевич Немыкин", "1 JAN 1944", "с. Иверское"),
            ("p4152", "Тимофей Антонович Немыкин", "17 MAR 1944", "Ивангород"),
            ("p4154", "Михаил Гаврилович Немыкин", "12 SEP 1943", "у хутора Комсомолец"),
            ("p4180", "Гаврил Степанович Неустроев", "2 FEB 1942",
             "кладбище деревни Богданово, Дзержинский район, Смоленская область"),
            ("p4182", "Василий Иванович Неустроев", "20 AUG 1942",
             "у села Абганерово, Ворошиловский район, Сталинградская область"),
            ("p4185", "Александр Нефедович Неустроев", "5 MAR 1945",
             "военное кладбище у усадьбы Амари, Латвийская ССР"),
            ("p4090", "Павел Григорьевич Немыкин", "23 JAN 1943", "Славута"),
            ("p4098", "Филипп Павлович Немыкин", "11 MAR 1945", "Гросс-Хартмансдорф"),
        ):
            self.assertEqual(people[ref]["name"], name)
            self.assertEqual(people[ref]["death"], {"date": death, "place": ""})
            self.assertEqual(people[ref]["burial"], {"date": "", "place": burial})
        # Both missing-person lists concern the same father. Neither gives a death.
        self.assertEqual(people["p4062"]["name"], "Федор Петрович Немыкин")
        self.assertEqual(people["p4062"]["death"], {"date": "", "place": ""})
        self.assertEqual(people["p4047"]["name"], "Яков Андреевич Немкин")
        self.assertEqual(people["p4047"]["death"], {"date": "21 DEC 1942", "place": ""})
        self.assertEqual(people["p4047"]["burial"], {
            "date": "", "place": "в районе деревни Громово, Великолукский район, Калининская область, РСФСР, СССР",
        })
        # Три церкви Замоскворецкого сорока, часть III. У Александра приписка к рождению расходится с актом.
        for ref, death, burial in (
            ("p4572", "13 MAR 1893", "15 MAR 1893"),
            ("p4573", "21 APR 1894", "23 APR 1894"),
            ("p4430", "24 DEC 1888", "26 DEC 1888"),
            ("p4576", "5 JUL 1898", "7 JUL 1898"),
            ("p4580", "2 JUL 1893", "3 JUL 1893"),
        ):
            self.assertEqual(people[ref]["death"], {"date": death, "place": ""})
            self.assertEqual(people[ref]["burial"], {
                "date": burial, "place": "Даниловское кладбище, Москва, Московская губерния",
            })
        # ЦГА Москвы, 203/776/427, кадр 151. Разница в возрасте пока не объяснена.
        self.assertEqual(people["p4424"]["name"], "Анна Васильева")
        self.assertEqual(people["p4424"]["death"], {"date": "20 JAN 1899", "place": ""})
        self.assertEqual(people["p4424"]["burial"], {
            "date": "22 JAN 1899", "place": "Даниловское кладбище, Москва, Московская губерния",
        })
        self.assertEqual(people["p4421"]["birth"], {"date": "9 JUL 1897", "place": ""})
        self.assertFalse(people["p4421"].get("deathRecorded"))
        self.assertEqual(people["p4421"]["death"], {"date": "", "place": ""})
        self.assertIn({"id": "p4424", "kind": "IDENTITY"}, people["p4421"]["researchLinks"])
        # ЦГА Москвы, 2122/2/151, кадры 304 и 325. Место смерти не выведено из места погребения.
        for ref, name, death, burial in (
            ("p4326", "Евдокия Степанова", "7 JUL 1915", "8 JUL 1915"),
            ("p4328", "Константин Степанов", "3 APR 1915", "5 APR 1915"),
        ):
            self.assertEqual(people[ref]["name"], name)
            self.assertEqual(people[ref]["death"], {"date": death, "place": ""})
            self.assertEqual(people[ref]["burial"], {
                "date": burial, "place": "Семёновское кладбище, Москва, Московская губерния",
            })
        # ЦГА Москвы, 203/776/665, № 73 и 203/776/1015, № 5. Возраст 2 недели.
        self.assertEqual(people["p4310"]["name"], "Мария Родионова")
        self.assertEqual(people["p4310"]["birth"], {"date": "26 FEB 1888", "place": ""})
        self.assertEqual(people["p4310"]["death"], {"date": "11 MAR 1888", "place": ""})
        self.assertEqual(people["p4310"]["burial"], {
            "date": "13 MAR 1888", "place": "Лазарево кладбище, Москва, Московская губерния",
        })
        # ЦГА Москвы, 203/782/249, кадр 77 и 2122/2/8, кадр 230, жен. № 94.
        # ЦГА Москвы, 108/3/1675, кадр 394, № 15904. Рыбино — место воспитания.
        self.assertEqual(people["p4238"]["name"], "Татьяна Петрова Голубева")
        self.assertEqual(people["p4238"]["birth"], {"date": "11 JAN 1886", "place": ""})
        self.assertIn("Татиана Петрова", people["p4238"]["aliases"])
        self.assertIn("Татиана Петрова Чогунова?", people["p4238"]["aliases"])
        self.assertIn("Татиана Петрова Горшкова", people["p4238"]["aliases"])
        self.assertEqual(people["p4238"]["maidenNames"], [])
        self.assertEqual(people["p4238"]["death"], {"date": "2 MAY 1917", "place": ""})
        self.assertEqual(people["p4238"]["burial"], {
            "date": "6 MAY 1917", "place": "Семёновское кладбище, Москва, Московская губерния",
        })
        # У дочери указан приход, точное место смерти и кладбище не названы.
        self.assertEqual(people["p4261"]["death"], {"date": "6 FEB 1913", "place": ""})
        self.assertEqual(people["p4261"]["burial"], {"date": "7 FEB 1913", "place": ""})
        # ЦГА Москвы, 2126/2/86, кадр 193, жен. № 50. Место смерти не указано.
        self.assertEqual(people["p4236"]["death"], {"date": "18 JUN 1907", "place": ""})
        self.assertEqual(people["p4236"]["burial"], {
            "date": "20 JUN 1907", "place": "Пятницкое кладбище, Москва, Московская губерния",
        })
        # ЦГА Москвы, 203/780/4402, кадр 473, № 177. Указано только место погребения.
        self.assertEqual(people["p4603"]["name"], "Иоанн")
        self.assertEqual(people["p4603"]["death"], {"date": "20 SEP 1913", "place": ""})
        self.assertEqual(people["p4603"]["burial"], {
            "date": "21 SEP 1913",
            "place": "приходское кладбище, село Черкизово, Московский уезд, Московская губерния",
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
        self.assertEqual(people["p1765"]["name"], "Иван Васильевич Выродов")
        self.assertEqual(people["p1765"]["death"], {"date": "1842", "place": ""})
        self.assertEqual(people["p1765"]["burial"], {
            "date": "", "place": "Донской монастырь, Москва",
        })
        # ОБД № 3146461 names the initial burial village. № 61957406 supplies the hospital.
        self.assertEqual(people["p3009"]["name"], "Михаил Георгиевич Бадьев")
        self.assertEqual(people["p3009"]["death"], {"date": "4 AUG 1943", "place": ""})
        self.assertEqual(people["p3009"]["burial"], {
            "date": "", "place": "деревня Хосцы, Козельский район, Смоленская область",
        })
        # ОБД № 4766295 gives the burial town only. The namesake from the exile list is separate.
        self.assertEqual(people["p2996"]["name"], "Михаил Иванович Белкин")
        self.assertEqual(people["p2996"]["death"], {"date": "19 APR 1945", "place": ""})
        self.assertEqual(people["p2996"]["burial"], {"date": "", "place": "город Лебус, Германия"})
        self.assertEqual(people["p2987"]["name"], "Михаил Иванович Белкин")
        self.assertEqual(people["p2987"]["burial"], {"date": "", "place": ""})
        self.assertEqual(people["p2987"]["death"], {"date": "", "place": ""})
        # ОБД № 5411378 identifies only the initial burial, not the place of death.
        self.assertEqual(people["p2947"]["name"], "Василий Герасимович Коробкин")
        self.assertEqual(people["p2947"]["death"], {"date": "14 JUN 1944", "place": ""})
        self.assertEqual(people["p2947"]["burial"], {"date": "", "place": "д. Каснакан"})
        self.assertEqual(people["p2945"]["name"], "Василий Ефимович Коробкин")
        self.assertEqual(people["p2945"]["burial"], {"date": "", "place": ""})
        # ОБД № 2399285 gives only the primary burial place of the soldier from the 237th division.
        self.assertEqual(people["p2940"]["name"], "Виктор Павлович Немыкин")
        self.assertEqual(people["p2940"]["death"], {"date": "18 FEB 1943", "place": ""})
        self.assertEqual(people["p2940"]["burial"], {
            "date": "", "place": "восточнее завода Спартак им. Кирова, Пристенский район, Курская область",
        })
        for ref in ("p2938", "p2939"):
            self.assertEqual(people[ref]["name"], people["p2940"]["name"])
            self.assertEqual(people[ref]["death"], {"date": "", "place": ""})
            self.assertEqual(people[ref]["burial"], {"date": "", "place": ""})
        # The prisoner indexes record burials, not death localities.
        for ref, day, place in (
            ("p2867", "16 MAR 1942", "Цайтхайн II (Якобсталь), Германия"),
            ("p2869", "6 SEP 1942", "Цайтхайн, Германия"),
            ("p2891", "12 NOV 1941", "Цайтхайн (Эренхайн), Германия"),
            ("p2965", "23 OCT 1942", "Цайтхайн II (Якобсталь), Германия"),
        ):
            self.assertEqual(people[ref]["death"], {"date": day, "place": ""})
            self.assertEqual(people[ref]["burial"], {"date": "", "place": place})
        self.assertEqual(people["p2965"]["name"], "Геннадий Никитич Данилов")
        self.assertEqual(people["p2877"]["burial"], {"date": "", "place": ""})
        self.assertEqual(people["p2872"]["death"]["date"], "8 SEP 1942")
        self.assertEqual(people["p2872"]["burial"], {
            "date": "9 SEP 1942", "place": "Цайтхайн II (Якобсталь), Германия",
        })
        self.assertEqual(people["p2839"]["death"], {"date": "1973", "place": ""})
        self.assertEqual(people["p2839"]["burial"], {
            "date": "", "place": "село Парбиг, Бакчарский район, Томская область",
        })
        for ref, place, day in (
            ("p3953", "западнее хутора Нижне-Потаповка", "21 JAN 1943"),
            ("p3957", "севернее города Выборга", "2 JUL 1944"),
            ("p2633", "колония Бжесце", "19 AUG 1944"),
            ("p2636", "деревня Паульская", "3 FEB 1945"),
            ("p2809", "западнее села Куцеволовка, Онуфриевский район, Кировоградская область, Украинская ССР, СССР", "7 OCT 1943"),
        ):
            self.assertEqual(people[ref]["death"], {"date": day, "place": ""})
            self.assertEqual(people[ref]["burial"], {"date": "", "place": place})
        # The missing-person report for the soldier of the 98th division gives no death.
        # The award, veteran and Bitki household entries are possible namesakes.
        for ref in ("p2808", "p3827", "p3564"):
            self.assertEqual(people[ref]["name"], people["p2809"]["name"])
            self.assertEqual(people[ref]["death"], {"date": "", "place": ""})
            self.assertEqual(people[ref]["burial"], {"date": "", "place": ""})
        self.assertEqual(people["p2635"]["death"], {"date": "", "place": ""})
        # Separate the loss report from the postwar household and the June 1945 award.
        self.assertEqual(people["p2665"]["death"], {"date": "11 FEB 1944", "place": ""})
        self.assertEqual(people["p2665"]["burial"], {
            "date": "", "place": "близ деревни Новики, Лиозненский район, Витебская область, Белорусская ССР",
        })
        for ref in ("p2649", "p2658", "p2666"):
            self.assertEqual(people[ref]["death"], {"date": "", "place": ""})
            self.assertEqual(people[ref]["burial"], {"date": "", "place": ""})
        # Both died on the same day. Neither a death place nor a burial is known.
        self.assertEqual(people["p2438"]["birth"]["date"], "BET 1921 AND 1922")
        self.assertFalse(people["p2439"]["birth"]["date"])
        for parent in ("p2438", "p2439"):
            self.assertEqual(people[parent]["death"], {"date": "24 JAN 1996", "place": ""})
            self.assertEqual(people[parent]["burial"], {"date": "", "place": ""})
        # The veterans' list places the burial in Suzun, with years of life only.
        veteran = people["p2605"]
        self.assertEqual(veteran["name"], "Валентин Александрович Неустроев")
        self.assertEqual(veteran["birth"]["date"], "1926")
        self.assertEqual(veteran["death"], {"date": "1980", "place": ""})
        self.assertEqual(veteran["burial"], {"date": "", "place": "Сузун"})
        for other in ("p3267", "p3499", "p3667"):
            self.assertEqual(people[other]["name"], veteran["name"])
            self.assertFalse(people[other]["burial"]["place"])
            self.assertFalse(people[other]["death"]["date"])
        # OBD 300477360 only gives Bergen-Belsen as the first burial site.
        self.assertEqual(people["p2507"]["name"], "Григорий Севастьянович Неустроев")
        self.assertEqual(people["p2507"]["birth"], {"date": "5 MAY 1898", "place": "Андроново"})
        self.assertEqual(people["p2507"]["death"], {"date": "11 OCT 1943", "place": ""})
        self.assertEqual(people["p2507"]["burial"], {"date": "", "place": "Берген-Бельзен"})
        # Finnish index p10120 and OBD 262055289 agree on the burial, not a death place.
        self.assertEqual(people["p2508"]["name"], "Пётр Васильевич Немыкин")
        self.assertEqual(people["p2508"]["death"], {"date": "29 DEC 1941", "place": ""})
        self.assertEqual(people["p2508"]["burial"], {"date": "", "place": "Айоссаари, Кеми, Финляндия"})
        self.assertEqual(people["p2509"]["name"], "Константин Григорьевич Неустроев")
        self.assertEqual(people["p2509"]["death"], {"date": "30 JUN 1942", "place": "Rasalahti"})
        self.assertEqual(people["p2509"]["burial"], {"date": "", "place": "Тиенхаара, Выборг"})
        # OBD 261134435 records the memorial at Lavry. The year of birth differs
        # from the 1936 register of special settlers, where no death is recorded.
        self.assertEqual(people["p2500"]["name"], "Владимир Егорович Неустроев")
        self.assertEqual(people["p2500"]["birth"]["date"], "1916")
        self.assertEqual(people["p2500"]["death"], {"date": "4 AUG 1944", "place": "Эстонская ССР"})
        self.assertEqual(people["p2500"]["burial"], {
            "date": "", "place": "п. Лавры, Печорский район, Псковская область, Россия",
        })
        self.assertEqual(people["p1987"]["name"], people["p2500"]["name"])
        self.assertEqual(people["p1987"]["birth"]["date"], "1915")
        self.assertEqual(people["p1987"]["death"], {"date": "", "place": ""})
        self.assertEqual(people["p1987"]["burial"], {"date": "", "place": ""})
        # Suzun #4388 explicitly corrects the wartime report. No new burial is given.
        self.assertEqual(people["p2392"]["name"], "Николай Михайлович Неустроев")
        self.assertEqual(people["p2392"]["burial"], {"date": "", "place": ""})
        self.assertEqual(people["p2392"]["birth"], {"date": "3 DEC 1924", "place": "Маюрово"})
        self.assertEqual(people["p2392"]["death"], {
            "date": "18 OCT 2004", "place": "село Шарчино, Сузунский район, Новосибирская область, Россия",
        })
        self.assertEqual(people["p2464"]["name"], people["p2392"]["name"])
        self.assertEqual(people["p2464"]["birth"], {"date": "1924", "place": "Маюрово"})
        self.assertEqual(people["p2464"]["burial"], {"date": "", "place": ""})
        self.assertEqual(people["p2464"]["death"], {"date": "", "place": ""})
        # OBD 3568149 and 1151536956 disagree on the dates and burial localities.
        for key, born, died, village in (
            ("p2195", "1908", "28 NOV 1943", "Высокое"),
            ("p2199", "1903", "5 DEC 1943", "Красная Буда"),
        ):
            with self.subTest(key=key):
                self.assertEqual(people[key]["name"], "Фома Федосеевич Неустроев")
                self.assertEqual(people[key]["birth"]["date"], born)
                self.assertEqual(people[key]["death"], {"date": died, "place": ""})
                self.assertEqual(people[key]["burial"], {
                    "date": "",
                    "place": f"деревня {village}, Чаусский район, Могилёвская область, Белорусская ССР",
                })
        # OBD 300513860 and 56233142 give burial places without dates of burial.
        for key, name, died, place in (
            ("p2214", "Алексей Федорович Немыкин", "5 JAN 1944", "Скробов"),
            ("p2218", "Федор Михайлович Немыкин", "31 MAR 1944",
             "у деревни Красная Буда, Чаусский район, Могилёвская область, Белорусская ССР"),
        ):
            with self.subTest(key=key):
                self.assertEqual(people[key]["name"], name)
                self.assertEqual(people[key]["death"], {"date": died, "place": ""})
                self.assertEqual(people[key]["burial"], {"date": "", "place": place})
        # OBD 1738126 and 50270609 disagree on the village. Only the region is common.
        semyon = people["p2206"]
        self.assertEqual(semyon["name"], "Семен Иванович Немыкин")
        self.assertEqual(semyon["death"], {"date": "30 DEC 1941", "place": ""})
        self.assertEqual(semyon["burial"], {"date": "", "place": "Орловская область"})
        # OBD 51985756 gives the initial burial site without a burial date or place of death.
        self.assertEqual(people["p2041"]["name"], "Николай Петрович Немыкин")
        nikolay = people["p2041"]
        self.assertEqual(nikolay["death"], {"date": "3 FEB 1942", "place": ""})
        self.assertEqual(nikolay["burial"], {"date": "", "place": "д. Сычово, Ленинградская область"})
        # TsAMO 58/18002/161, entry 18 repeats the burial locality and date of death from entry 15.
        self.assertEqual(people["p2019"]["name"], "Александр Федорович Немыкин")
        self.assertEqual(people["p2019"]["death"], {"date": "29 SEP 1943", "place": ""})
        self.assertEqual(people["p2019"]["burial"], {
            "date": "", "place": "село Луковица, Киевская область, Украинская ССР",
        })
        # TsAMO 58/18002/806 and 7902/64540s/1 conflict on the day. Keep only the month of death.
        self.assertEqual(people["p2027"]["name"], "Александр Константинович Безсонов")
        self.assertEqual(people["p2027"]["death"], {"date": "AUG 1944", "place": ""})
        self.assertEqual(people["p2027"]["burial"], {
            "date": "", "place": "окрестности посёлка Суни",
        })
        # The Omsk index names the burial city, with no date or cemetery.
        for ref, name in omsk.items():
            with self.subTest(ref=ref):
                self.assertEqual(people[ref]["name"], name)
                self.assertEqual(people[ref]["death"], {"date": "18 NOV 1937", "place": "Омск, Омская область"})
                self.assertEqual(people[ref]["burial"], {"date": "", "place": "Омск"})
        # Both casualty lists give the first burial, not the place of death.
        self.assertEqual(people["p3893"]["name"], "Василий Тимофеевич Пирожков")
        self.assertEqual(people["p3893"]["death"], {"date": "15 NOV 1943", "place": ""})
        self.assertEqual(people["p3893"]["burial"], {
            "date": "", "place": "Турбовка, Корнинский район, Житомирская область, Украинская ССР",
        })
        # The local biography and the burial list identify the burial localities.
        for key, name, date, place in (
            ("p3916", "Василий Андреевич Левин", "12 OCT 1943", "Григоровка"),
            ("p3931", "Василий Фёдорович Врясов", "3 MAR 1945", "Корнево"),
        ):
            self.assertEqual(people[key]["name"], name)
            self.assertEqual(people[key]["death"], {"date": date, "place": ""})
            self.assertEqual(people[key]["burial"], {"date": "", "place": place})
        # Suzun Memorial 4734 gives a date range and only a burial locality.
        self.assertEqual(people["p3845"]["name"], "Федор Минеевич Пирожков")
        self.assertEqual(people["p3845"]["death"], {"date": "BET 1944 AND 1945", "place": ""})
        self.assertEqual(people["p3845"]["burial"], {"date": "", "place": "д. Дзинь-Чжоу, Маньчжурия"})
        # TsAMO 58/18001/220 locates the initial burial. The death locality is unknown.
        self.assertEqual(people["p3834"]["name"], "Василий Логинович Неустроев")
        self.assertEqual(people["p3834"]["death"], {"date": "6 MAR 1943", "place": ""})
        self.assertEqual(people["p3834"]["burial"], {
            "date": "", "place": "город Балаклея, Балаклейский район, Харьковская область, Украинская ССР, СССР",
        })
        # ОБД 6526619, row 19. The burial column gives no date.
        self.assertEqual(people["p3940"]["name"], "Никита Сергеевич Неустроев")
        self.assertEqual(people["p3940"]["death"], {"date": "24 FEB 1945", "place": ""})
        self.assertEqual(people["p3940"]["burial"], {
            "date": "", "place": "мыза Орданга, Латвийская ССР",
        })
        # Two lists give only the initial. The comparison with p3845 is unresolved.
        self.assertEqual(people["p3937"]["name"], "Ф Пирожников")
        self.assertEqual(people["p3937"]["death"], {"date": "1946", "place": ""})
        self.assertEqual(people["p3937"]["burial"], {"date": "", "place": "Цзиньчжоу, Далянь, Китай"})
        # Loss report 4968 identifies the original burial, not the place of death.
        self.assertEqual(people["p3515"]["name"], "Михаил Иванович Сумин")
        self.assertEqual(people["p3515"]["death"], {"date": "21 JAN 1943", "place": ""})
        self.assertEqual(people["p3515"]["burial"], {
            "date": "", "place": "хутор Каныгин, Семикаракорский район, Ростовская область, РСФСР, СССР",
        })
        # The wartime dates conflict. The search party recorded the later burial.
        self.assertTrue(people["p3390"]["deathRecorded"])
        self.assertEqual(people["p3390"]["death"], {"date": "", "place": ""})
        self.assertEqual(people["p3390"]["burial"], {
            "date": "MAY 1996", "place": "деревня Давыдово, Старорусский район, Новгородская область, Россия",
        })
        self.assertEqual(people["p3334"]["death"], {"date": "22 JUL 1898", "place": ""})
        self.assertEqual(people["p3334"]["burial"], {
            "date": "24 JUL 1898", "place": "Верхне-Тагильский завод, Екатеринбургский уезд, Пермская губерния",
        })
        self.assertEqual(people["p3247"]["burial"], {
            "date": "", "place": "рабочий посёлок Сузун, Сузунский район, Новосибирская область, Россия",
        })
        self.assertEqual(people["p3272"]["burial"], {
            "date": "", "place": "юго-восточнее деревни Слободы, Старорусский район, Ленинградская область, РСФСР, СССР",
        })
        self.assertEqual(people["p3272"]["death"], {"date": "15 MAR 1943", "place": ""})
        self.assertEqual(people["p3254"]["burial"], {"date": "", "place": "Настола, Финляндия"})
        self.assertEqual(people["p3268"]["death"], {"date": "27 JUN 1942", "place": ""})
        self.assertEqual(people["p3268"]["burial"], {
            "date": "", "place": "около деревни Мясной Бор, Новгородский район, Ленинградская область",
        })
        # Both columns give the same day. Only the burial column names a place.
        self.assertEqual(people["p3263"]["burial"], {"date": "30 JAN 1877", "place": "деревня Маюрова"})
        self.assertEqual(people["p3263"]["death"], {"date": "30 JAN 1877", "place": ""})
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
