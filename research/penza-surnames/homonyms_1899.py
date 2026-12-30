"""Find homonyms of the 1917 Lupashin household heads in the 1899 list."""

import csv
from pathlib import Path

HERE = Path(__file__).resolve().parent
HEADS = {
    340: (("Василий",), "Алексеев"),
    325: (("Гаврил", "Гаврила", "Гавриил"), "Сергеев"),
    268: (("Григорий",), "Петров"),
    224: (("Иван",), "Сергеев"),
    269: (("Федор",), "Петров"),
    320: (("Федор",), "Сергеев"),
}


def matches():
    with (HERE / "chernozerye-1899-names.tsv").open(encoding="utf-8") as src:
        buyers = list(csv.DictReader(src, delimiter="\t"))
    numbers = sorted(int(r["номер"]) for r in buyers)
    if numbers != [n for n in range(1, 325) if n != 34]:
        raise ValueError("Проверить нумерацию списка 1899 года")
    for household, (names, patronymic) in HEADS.items():
        for r in buyers:
            first, second = r["имя"], r["отчество"]
            if first.rstrip("?").replace("ё", "е") not in names:
                continue
            if second.rstrip("?").replace("ё", "е") != patronymic:
                continue
            yield (household, r["номер"], r["лист"], r["кадр"], r["первое_чтение"],
                   r["второе_чтение"], first, second)


if __name__ == "__main__":
    with (HERE / "chernozerye-1899-homonyms.tsv").open("w", encoding="utf-8", newline="") as out:
        writer = csv.writer(out, delimiter="\t", lineterminator="\n")
        writer.writerow(("двор_1917", "строка_1899", "лист", "кадр", "первое_чтение",
                         "второе_чтение", "имя", "отчество"))
        writer.writerows(matches())
