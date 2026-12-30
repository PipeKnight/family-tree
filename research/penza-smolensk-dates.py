"""Сверка записей о двух датах в таблице А. А. Шведа и соавторов.

python3 research/penza-smolensk-dates.py список.xlsx > даты.tsv
Источник https://cloud.mail.ru/public/iymX/HDtroCeWs, требуется openpyxl.
Выгружаются только номера строк, ссылки на ОБД и пары дат из столбца E.
"""
import csv
from datetime import datetime
import hashlib
from pathlib import Path
import re
import sys

import openpyxl

SHA256 = "0ccca7d5adf4481fb748f7f45470b5068e15e79334c49fa7d04922d2e6c899e1"
ID = re.compile(r"obd-memorial\.ru/(?:html|memorial)/info\.htm\?id=(\d+)")
DATE = r"([0-3]\d\.[01]\d\.194[1-3])"
PAIR = re.compile(r"\s*" + DATE + r"[\s,]*" + DATE + r"\s*")


def check(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA256:
        raise ValueError("Версия файла отличается. Сначала проверьте лист и столбцы.")
    book = openpyxl.load_workbook(path, read_only=True)
    try:
        table = book["Лист1"]
        out = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
        out.writerow(["Строка", "ОБД J", "ОБД L", "Дата 1 в E", "Дата 2 в E", "Разница в сутках"])
        count = linked = clean = adjacent = 0
        for num, row in enumerate(table.iter_rows(min_row=2, max_row=7304, max_col=12,
                                                 values_only=True), 2):
            count += 1
            first, second = (ID.findall(str(row[k])) for k in (9, 11))
            if len(first) != 1 or len(second) != 1 or first == second:
                continue
            linked += 1
            # В некоторых ячейках даты записаны слитно. Текстовые вставки исключаем.
            match = PAIR.fullmatch(str(row[4]))
            if not match:
                continue
            try:
                a, b = [datetime.strptime(s, "%d.%m.%Y").date() for s in match.groups()]
            except ValueError:
                continue
            diff = abs((a - b).days)
            clean += 1
            adjacent += diff == 1
            out.writerow([num, first[0], second[0], a, b, diff])
        print(f"Всего {count}, с двумя разными ссылками {linked}, "
              f"с парой дат {clean}, с разницей в сутки {adjacent}", file=sys.stderr)
    finally:
        book.close()


if __name__ == "__main__":
    check(Path(sys.argv[1]))
