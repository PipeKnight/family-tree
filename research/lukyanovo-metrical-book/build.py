#!/usr/bin/env python3
import csv
import re
from pathlib import Path


BOOK = Path(__file__).resolve().parent
TABLES = BOOK.parent / "lukyanovo-surnames"
JOURNAL = "../lukyanovo-archive-session-2026-12-12.ru.md"
CATALOGUE = "https://archive.admoblkaluga.ru/private/metric?oid=101369477"
ARCHIVE = "https://archive.admoblkaluga.ru/gako/object/"

SECTIONS = (
    ("births", "Рождения и крещения"),
    ("marriages", "Венчания"),
    ("deaths", "Смерти и погребения"),
)

COVERAGE = {
    1874: "Мужская запись о смерти № 17 дополняет консисторскую выписку из приходского экземпляра.",
    1884: "В книге повторяется запись о смерти воспитанника Ивана Николаева. В таблице сохранены обе строки источника.",
    1886: "В книге повторяется нумерация. Годовой итог смертей расходится с числом выписанных строк.",
    1887: "Женские номера повторяются при переходе от марта к апрелю. Годовой итог смертей расходится с числом строк.",
    1888: "Одни номера пропущены, другие повторяются. Таблица отражает видимые строки.",
    1889: "В записях о смертях номер одной воспитанницы повторяется при разных датах.",
    1897: "Все 61 рождение, 8 венчаний и 140 смертей сверены по нумерации и годовым итогам двух экземпляров.",
    1908: "60 рождений, 6 венчаний и 62 смерти сопоставлены по номерам приходского и консисторского экземпляров. Уточнения приведены у записей.",
    1915: "В обоих экземплярах отсутствует отдельная часть о венчаниях. В годовой ведомости графа браков пуста.",
    1919: "Сохранившаяся часть заканчивается в марте. Вложения закрывают часть полей. Дополнительные записи жителей села есть в [гражданских книгах Ильинской волости](https://archive.admoblkaluga.ru/gako/object/7772993).",
}

ADDITIONS = {
    1896: (
        "28 августа ст. ст. к православию через миропомазание присоединена 30-летняя "
        "боровская мещанка Александра Стефанова Мелетина? из австрийского противоокружнического согласия. "
        "Восприемница — боровская мещанка Анна Макарова Карнеева? Запись находится в первой части книги "
        "под жен. № 24 и выделена отдельной строкой в годовом итоге. "
        "[Ф-33/6/1359, л. 146 об.–147, кадр 181](https://archive.admoblkaluga.ru/gako/object/7772543) · "
        "[Ф-33/4/413, л. 374 об.–375, кадр 379](https://archive.admoblkaluga.ru/gako/object/38392677)."
    ),
}


def read_tsv(path):
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream, delimiter="\t")
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f"{path.name}, строка {reader.line_num}: число полей расходится с заголовком")
            yield row


def write(path, lines):
    path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def markdown_table(headers, rows):
    for row in (headers, ["---"] * len(headers), *rows):
        cells = [str(value or "—").replace("|", r"\|").replace("\n", "<br>") for value in row]
        yield "| " + " | ".join(cells) + " |"


def case_link(case, frame=""):
    code, archive_id = case
    label = f"{code}, кадр {frame}" if frame else code
    return f"[{label}]({ARCHIVE}{archive_id})"


def references(row, cases):
    links = []
    for name in ("parish", "consistory"):
        frame = row.get(f"{name}_frame")
        if not frame and name in cases:
            code = cases[name][0].replace("Ф-", "f", 1).replace("/", "_")
            frame = row.get(f"frame_{code}")
        if frame:
            links.append(case_link(cases[name], frame))
    if cause_frame := row.get("cause_frame"):
        links.append(case_link(cases["parish"], cause_frame) + " (причина)")
    if not links:
        raise ValueError(f"Нет кадра для записи {row['act_no']} в таблице с шифрами {cases}")
    return " · ".join(links)


def date_ru(value):
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return ".".join(reversed(value.split("-")))
    return value


def person_at_marriage(row, role):
    name = row[f"{role}_as_written"]
    locality = row[f"{role}_locality"]
    age = row[f"{role}_age"]
    order = row[f"{role}_marriage_no"]
    return ", ".join(filter(None, (name, locality, f"возраст {age}" if age else "", f"брак № {order}" if order else "")))


def event_row(section, row, cases):
    number = f"№ {row['act_no']}"
    if sex := {"M": "муж.", "F": "жен."}.get(row.get("sex")):
        number = f"{sex} {number}"
    source = references(row, cases)
    if section == "births":
        return (
            number, date_ru(row["birth_os"]), date_ru(row["baptism_os"]), row["child_as_written"],
            row["locality_as_written"], row["father_as_written"], row["mother_as_written"],
            row["godparents_as_written"], source, row["notes"],
        )
    if section == "marriages":
        return (
            number, date_ru(row["date_os"]), person_at_marriage(row, "groom"),
            person_at_marriage(row, "bride"), source,
            ". ".join(filter(None, (row.get("witnesses_as_written"), row["notes"]))),
        )
    age = " ".join(filter(None, (row["age"], row["age_unit"])))
    return (
        number, date_ru(row["death_os"]), date_ru(row["burial_os"]), row["deceased_as_written"],
        row["locality_as_written"], row["relative_as_written"], age, row["cause_as_written"],
        source, row["notes"],
    )


HEADERS = {
    "births": ("Запись", "Рождение", "Крещение", "Ребёнок", "Селение", "Отец", "Мать", "Восприемники", "Источник", "Примечание"),
    "marriages": ("Запись", "Венчание", "Жених", "Невеста", "Источник", "Поручители и примечания"),
    "deaths": ("Запись", "Смерть", "Погребение", "Умерший", "Селение", "Родство по записи", "Возраст", "Причина", "Источник", "Примечание"),
}


def chapter(year, files, records, cases):
    links = [
        f"[{heading}](#{heading.lower().replace(' ', '-')})"
        for section, heading in SECTIONS if section in records
    ]
    dates = (
        "Даты приведены по старому стилю, если в примечании не указано другое."
        if year < 1918 else
        "Даты даны по выписке. Сведения о двойных датах и календарном стиле сохранены в примечаниях."
    )
    lines = [
        f"# Феодоровская церковь села Лукьянова. {year} год",
        "",
        " · ".join(["[Оглавление по годам](README.ru.md)", *links]),
        "",
        f"Рабочая поимённая выписка по всему приходу. {dates} Знак вопроса отмечает неуверенное чтение.",
        "",
    ]
    if year in COVERAGE:
        lines += [COVERAGE[year], ""]
    archive_links = " · ".join(case_link(case) for case in cases.values())
    lines += [
        f"Ссылка у записи открывает карточку дела в ГАКО. Нужный кадр указан в подписи ссылки. {archive_links} · [Журнал сверки]({JOURNAL}#журнал-работы).",
    ]
    for section, heading in SECTIONS:
        if section not in records:
            continue
        lines += ["", f"## {heading}", "", f"[Скачать таблицу TSV](../lukyanovo-surnames/{files[section].name})", ""]
        lines += list(markdown_table(
            HEADERS[section], [event_row(section, row, cases) for row in records[section]],
        ))
    if year in ADDITIONS:
        lines += ["", "## Другие записи книги", "", ADDITIONS[year]]
    write(BOOK / f"{year}.ru.md", lines)


def build():
    cases_by_year = {
        int(row["year"]): {
            kind: (row[f"{kind}_code"], row[f"{kind}_id"])
            for kind in ("parish", "consistory") if row[f"{kind}_id"]
        }
        for row in read_tsv(BOOK / "cases.tsv")
    }
    early_years = {int(row["year"]): (row["cases"], row["folios"]) for row in read_tsv(BOOK / "early-coverage.tsv")}
    contents = [
        "# Метрические книги Феодоровской церкви села Лукьянова",
        "",
        "Рабочее оглавление на 1774–1925 годы. Приходские книги охватывают несколько селений Ильинской волости. В готовых главах можно искать имена и переходить к архивному делу. Для ранних лет приведены известные шифры.",
        "",
        "Числа в оглавлении показывают число строк в выписках. Нумерация и итоги книг местами расходятся. Сомнительные чтения, недостающие записи и совпадения указаны в примечаниях. "
        f"[Указатель ГАКО]({CATALOGUE}) · [План и журнал сверки]({JOURNAL}) · [Ранние гражданские акты](civil.ru.md) · [Сводные списки и графики](../lukyanovo-surnames/analysis.ru.md).",
        "",
        "Главы и оглавление собираются из поимённых таблиц командой `python3 research/lukyanovo-metrical-book/build.py`.",
        "",
        "## Оглавление по годам",
        "",
    ]
    index = []
    for year in range(1774, 1926):
        files = {section: TABLES / f"{year}-{section}.tsv" for section, _ in SECTIONS}
        records = {section: list(read_tsv(path)) for section, path in files.items() if path.exists()}
        label = str(year)
        if records:
            chapter(year, files, records, cases_by_year[year])
            label = f"[{year}]({year}.ru.md)"
            detail = COVERAGE.get(year, "Первичная выписка с пометками о сверке")
        elif year in early_years:
            codes, folios = early_years[year]
            detail = f"{codes}. Образы по этим шифрам в кабинете не найдены"
            if folios:
                detail += f". Листы по указателю — {folios}"
        elif year < 1920:
            detail = "Год отсутствует в тематическом указателе"
        elif year == 1920:
            detail = "[Сохранившийся участок гражданских рождений](civil.ru.md#1920)"
        elif year == 1921:
            detail = "[Рождения и смерти в гражданской книге](civil.ru.md#1921)"
        elif year == 1922:
            detail = "[Рождения, браки и смерти в гражданской книге, выписки в работе](civil.ru.md#1922)"
        elif year == 1923:
            detail = "[Гражданские акты Ленинской волости, выписки в работе](civil.ru.md#1923)"
        elif year == 1924:
            detail = "[Гражданские акты Ленинской и Абрамовской волостей](civil.ru.md#1924)"
        else:
            detail = "[Рождения Абрамовской волости и проверка соседних книг](civil.ru.md#1925)"
        counts = [
            f"[{len(records[section])}](../lukyanovo-surnames/{files[section].name})" if section in records else None
            for section, _ in SECTIONS
        ]
        index.append((label, *counts, detail))
    contents += list(markdown_table(("Год", "Рождения", "Венчания", "Смерти", "Доступность"), index))
    write(BOOK / "README.ru.md", contents)


if __name__ == "__main__":
    build()
