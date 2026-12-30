"""Разбивка выписки 1786 года для поиска в 1778 и 1782 годах. Вывод в stdout."""

import csv
from pathlib import Path
import sys


def main():
    source = Path(__file__).resolve().parents[1] / "research" / "lukyanovo-surnames"
    with (source / "confession-1786-people.tsv").open(encoding="utf-8") as file:
        people = list(csv.DictReader(file, delimiter="\t"))
    groups = {}
    for person in people:
        number = int(person["двор"])
        if person["пол"] not in ("м", "ж") or int(person["возраст_лет"]) < 0:
            raise ValueError(f"Проверить возраст и пол в дворе {number}")
        groups.setdefault(number, []).append(person)

    writer = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
    writer.writerow(["двор_1786", "первое_имя_в_дворе", "листы_1786", "кадры_1786",
                     "м_всего", "ж_всего", "м_от_5", "ж_от_5", "ровно_4_года",
                     "м_от_9", "ж_от_9", "ровно_8_лет"])
    for number, rows in sorted(groups.items()):
        def counts(age):
            return [sum(r["пол"] == sex and int(r["возраст_лет"]) >= age for r in rows)
                    for sex in ("м", "ж")]

        def boundary(age):
            return ", ".join(f'{r["имя"]} ({r["пол"]} № {r["номер"]})'
                             for r in rows if int(r["возраст_лет"]) == age) or "—"

        def refs(key):
            return ", ".join(dict.fromkeys(r[key] for r in rows))

        writer.writerow([number, rows[0]["имя"], refs("лист"), refs("кадр"),
                         *counts(0), *counts(5), boundary(4), *counts(9), boundary(8)])


if __name__ == "__main__":
    main()
