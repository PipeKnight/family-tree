#!/usr/bin/env python3
import csv
import re
import sys
from pathlib import Path

from name_search import write_index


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


AGE_FORMS = (
    ("год", "года", "лет"),
    ("месяц", "месяца", "месяцев"),
    ("неделя", "недели", "недель"),
    ("день", "дня", "дней"),
)


def age_at_death(age, unit):
    for forms in AGE_FORMS:
        if unit in forms and re.fullmatch(r"[0-9]+", age):
            number = int(age)
            last_digit = number % 10
            if 11 <= number % 100 <= 14:
                unit = forms[2]
            elif last_digit == 1:
                unit = forms[0]
            elif 2 <= last_digit <= 4:
                unit = forms[1]
            else:
                unit = forms[2]
            break
    return " ".join(filter(None, (age, unit)))


def person_at_marriage(row, role):
    name = row[f"{role}_as_written"]
    locality = row[f"{role}_locality"]
    age = row[f"{role}_age"]
    order = row[f"{role}_marriage_no"]
    return ", ".join(filter(None, (name, locality, f"возраст {age}" if age else "", f"брак № {order}" if order else "")))


def search_column(aliases, *roles):
    lines = []
    for role, label in roles:
        item = aliases.get(role)
        if item and (forms := item.search_forms()):
            lines.append(f"{label} · {forms}" if label else forms)
    return "\n".join(lines)


def event_row(section, row, cases, aliases):
    number = f"№ {row['act_no']}"
    if sex := {"M": "муж.", "F": "жен."}.get(row.get("sex")):
        number = f"{sex} {number}"
    source = references(row, cases)
    if section == "births":
        forms = search_column(aliases, ("child", ""), ("father", "Отец"), ("mother", "Мать"))
        return (
            number, date_ru(row["birth_os"]), date_ru(row["baptism_os"]), row["child_as_written"], forms,
            row["locality_as_written"], row["father_as_written"], row["mother_as_written"],
            row["godparents_as_written"], source, row["notes"],
        )
    if section == "marriages":
        forms = search_column(aliases, ("groom", "Жених"), ("bride", "Невеста"))
        return (
            number, date_ru(row["date_os"]), person_at_marriage(row, "groom"), person_at_marriage(row, "bride"),
            forms, source, ". ".join(filter(None, (row.get("witnesses_as_written"), row["notes"]))),
        )
    return (
        number, date_ru(row["death_os"]), date_ru(row["burial_os"]), row["deceased_as_written"],
        search_column(aliases, ("deceased", "")), row["locality_as_written"], row["relative_as_written"],
        age_at_death(row["age"], row["age_unit"]), row["cause_as_written"], source, row["notes"],
    )


HEADERS = {
    "births": ("Запись", "Рождение", "Крещение", "Ребёнок", "Полное имя для поиска", "Селение", "Отец", "Мать", "Восприемники", "Источник", "Примечание"),
    "marriages": ("Запись", "Венчание", "Жених", "Невеста", "Полное имя для поиска", "Источник", "Поручители и примечания"),
    "deaths": ("Запись", "Смерть", "Погребение", "Умерший", "Полное имя для поиска", "Селение", "Родство по записи", "Возраст на момент смерти", "Причина", "Источник", "Примечание"),
}


def chapter(year, files, records, cases, search_names):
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
        f"Рабочая поимённая выписка по всему приходу. {dates} Знак вопроса отмечает неуверенное чтение. "
        "Колонка «Полное имя для поиска» даёт редакционные варианты имени. [Именной указатель и правила](README.ru.md#поиск-по-именам).",
        "",
    ]
    if year in COVERAGE:
        lines += [COVERAGE[year], ""]
    archive_links = " · ".join(case_link(case) for case in cases.values())
    lines += [
        f"Ссылка у записи открывает карточку дела в ГАКО. Нужный кадр указан в подписи ссылки. {archive_links} · [Журнал сверки]({JOURNAL}#журнал-работы).",
    ]
    if year in (1901, 1904):
        lines[-1] += " **Рождение, жен. № 18.** Отчество Вассы дано по [главной книге Московского воспитательного дома](../lukyanovo-vera-care.ru.md#проверка-качества-выписок). В метрической выписи отец не назван."
    if year == 1906:
        lines += ["", "**Венчание № 1.** Фамилия Голубева взята из [книг Московского воспитательного дома](../lukyanovo-foundling-home.ru.md). В них у Татьяны Петровой из Рыбина указана та же дата замужества. Чтение фамилии в самой метрике остаётся спорным."]
    if year == 1907:
        lines += ["", "**В другой общине.** [Матрона Осиповна Медведева из деревни Замыцка](../borovsk-old-believers.ru.md) умерла 6 января 1907 года. Запись первой Покровской старообрядческой общины Боровска не входит в итог Феодоровской церкви."]
    if year == 1909:
        lines += ["", "**К записи о Серафиме, муж. № 16.** В таблице у отца прочитано «Андрей Герасимов», в выписке 6 декабря — «Андрей Евдокимов». [Оба чтения и проверка по документам моряка](../maternal-open-records.ru.md#серафим-андреевич-волков)."]
    for section, heading in SECTIONS:
        if section not in records:
            continue
        lines += ["", f"## {heading}", ""]
        if section == "deaths":
            lines += ["В разделе записаны умершие всех возрастов. Возраст на момент смерти приведён в единицах, указанных в выписке.", ""]
        lines += [f"[Скачать таблицу TSV](../lukyanovo-surnames/{files[section].name})", ""]
        rows = []
        roles = ("child", "father", "mother") if section == "births" else (
            ("groom", "bride") if section == "marriages" else ("deceased",)
        )
        for line, row in enumerate(records[section], 2):
            aliases = {role: search_names[key] for role in roles
                       if (key := (files[section].name, line, role)) in search_names}
            rows.append(event_row(section, row, cases, aliases))
        lines += list(markdown_table(HEADERS[section], rows))
    if year in ADDITIONS:
        lines += ["", "## Другие записи книги", "", ADDITIONS[year]]
    care_notes = {
        1885: "Умерший 9 июля Иван Яковлев и воспитанник № 7173. Возраст по дате рождения отличается от записанного.",
        1889: "Смерть 4 мая, жен. № 20. В московских книгах № 2689 и № 2189 относятся к разным девочкам.",
        1905: "Рождение Феодосии, жен. № 20. В выписи № 62 другие день рождения и отчества матери и крёстной.",
        1906: "Венчание № 10. Установлены номера обоих воспитанников. Отдельно разобраны рождения у Артамоновых и крёстный Евфимий Ломанов.",
        1908: "Крещение Евфросинии Ломановой, жен. № 20. Поиск Марии Никитиной у Веры Васильевой.",
        1910: "Смерть Марии Никитиной, жен. № 21. Сравнить номера 1335 и 1355 за 1907 год.",
        1911: "Крещение Василия, муж. № 1. Марию Никитину Иванову пока нельзя отождествить с крёстной Евфросинии Ломановой.",
        1915: "Смерть Анны, жен. № 10. Совпали номер, дата и имя воспитательницы.",
        1917: "Смерть 2 апреля, жен. № 10. Сравнить Елену № 6140 и Феклу № 6160.",
        1918: "Смерть Михаила Иванова, муж. № 6. Воспитание и усыновление в семье Рябининых.",
    }
    if year in care_notes:
        lines += ["", "[Сверка с книгами Московского воспитательного дома](../lukyanovo-vera-care.ru.md). " + care_notes[year]]
    write(BOOK / f"{year}.ru.md", lines)


def build():
    # The index and chapters use the same local transcriptions and archive locators.
    sys.path.insert(0, str(TABLES))
    from build_summary import records as source_records

    search_names = write_index(BOOK / "name-search.tsv", source_records())
    cases_by_year = {
        int(row["year"]): {
            kind: (row[f"{kind}_code"], row[f"{kind}_id"])
            for kind in ("parish", "consistory") if row[f"{kind}_id"]
        }
        for row in read_tsv(BOOK / "cases.tsv")
    }
    early_years = {int(row["year"]): (row["cases"], row["folios"]) for row in read_tsv(BOOK / "early-coverage.tsv")}
    early_catalog = {row["case"]: row["url"] for row in read_tsv(BOOK / "early-catalog.tsv")}
    parish_index = {int(row["year"]): row for row in read_tsv(BOOK / "early-parish-index.tsv")}
    contents = [
        "# Метрические книги Феодоровской церкви села Лукьянова",
        "",
        "Рабочее оглавление на 1774–1925 годы. Приходские книги охватывают несколько селений Ильинской волости. В готовых главах можно искать имена и переходить к архивному делу. Для ранних лет приведены известные шифры.",
        "",
        "Числа в оглавлении показывают число строк в выписках. Нумерация и итоги книг местами расходятся. Сомнительные чтения, недостающие записи и совпадения указаны в примечаниях. "
        f"[Указатель ГАКО]({CATALOGUE}) · [План и журнал сверки]({JOURNAL}) · [Ранние гражданские акты](civil.ru.md) · [Сводные списки и графики](../lukyanovo-surnames/analysis.ru.md).",
        "",
        "Ссылки за 1774–1865 годы в строках без выписок ведут к описаниям дел. "
        "[Сверка шифров](early-catalog.tsv) · [Что искать до и после пожара](../maternal-pechora-kaluga.ru.md#лукьяново-до-и-после-пожара).",
        "",
        "Главы и оглавление собираются из поимённых таблиц командой `python3 research/lukyanovo-metrical-book/build.py`.",
        "",
        "## Поиск по именам",
        "",
        "[Скачать именной указатель TSV](name-search.tsv). В нём собраны выписанные рождения, браки и смерти по приходу и ранние гражданские акты. "
        "Ищите по столбцам `as_written`, `search_name` и `modern_search_name`. "
        "По `source_file`, `source_line` и архивному шифру можно вернуться к записи. Восприемники, поручители и родственники "
        "попадают в указатель по доступной выписке. Сложные фрагменты сохраняются целиком.",
        "",
        "Колонка «Полное имя для поиска» в главе даёт редакционные формы рядом с исходной выпиской. "
        "Если восстанавливается лишь часть имени, в колонке приводится доступная форма. "
        "Если в записи ясно назван отец, по нему может быть восстановлено отчество и предложен поисковый вариант фамилии. "
        "Фамилия по отцу остаётся гипотезой. Современная форма отчества также помогает найти запись. "
        "У Марии из женской записи № 4 за 1908 год ищутся «Мария Григорьева Горшкова» и «Мария Григорьевна Горшкова». "
        "В самой графе о ребёнке записано «Мария». [Глава 1908 года](1908.ru.md#рождения-и-крещения).",
        "",
        "Основание указано отдельно для отчества и фамилии. `recorded` означает, что часть имени есть в выписке. "
        "`other_record` означает, что вариант взят из другого документа. См. [отчества двух Васс за 1901 и 1904 годы](../lukyanovo-vera-care.ru.md#проверка-качества-выписок) и [фамилию Татьяны Голубевой в венчании № 1 за 1906 год](../lukyanovo-foundling-home.ru.md). "
        "`from_named_father` указывает на редакционную форму по имени отца. "
        "`father_surname_search_hypothesis` помечает фамилию для поиска. При сомнительном чтении и недостатке сведений часть имени остаётся пустой. "
        "Два слова в старой записи могут означать имя с отчеством или имя с фамилией, поэтому исходное сочетание сохраняется без разбора. "
        "Указатель описывает упоминания в записях, один человек может встречаться несколько раз.",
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
            chapter(year, files, records, cases_by_year[year], search_names)
            label = f"[{year}]({year}.ru.md)"
            detail = COVERAGE.get(year, "Первичная выписка с пометками о сверке")
        elif year in early_years:
            codes, folios = early_years[year]
            links = " · ".join(f"[{code}]({early_catalog[code]})" for code in codes.split(" · "))
            detail = f"{links}. Образы по этим шифрам в кабинете не найдены"
            if year in parish_index:
                entry = parish_index[year]
                code = entry["case"]
                if code not in codes.split(" · "):
                    detail += f". Дополнительно по описи [{code}]({early_catalog[code]})"
                number = code.rsplit("/", 1)[1]
                detail += (f". В [справочнике](../lukyanovo-shishkin-pravlenie.ru.md#метрики-до-и-после-пожара)"
                           f" за этот год «{entry['wording']}». Проверить д. {number}")
            if year in (1818, 1821, 1856):
                detail += ". В заголовке дела о Боровске уезд отдельно не назван"
            if year == 1842:
                detail += ". В заголовке д. 88 указан 1841 год. Лукьяново названо в д. 93"
            if year == 1852:
                detail += (". В музее хранится [выписка для бракосочетания](https://exponat-online.ru/exhibit/16698907/)"
                           " с датой 02.09.1852 под печатью. [ММКП 3457/6](../../requests/maloyaroslavets-lukyanovo-1852.md)."
                           " Год события и имена неизвестны")
            if year == 1854:
                detail += ". Д. 1479 описывает приход Никольского. Проверить также " + case_link(("Ф-79/1/130", "96967138"))
            if folios:
                detail += f". Листы по указателю — {folios}"
        elif year == 1800:
            detail = ("Год отсутствует в тематическом указателе. Проверить "
                      f"[Ф-79/1/23]({early_catalog['Ф-79/1/23']}) за 1800–1801 годы, приход не установлен")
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
        if year == 1907:
            detail += ". [Замыцка в книге Покровской общины](../borovsk-old-believers.ru.md)"
        index.append((label, *counts, detail))
    contents += list(markdown_table(("Год", "Рождения", "Венчания", "Смерти", "Доступность"), index))
    write(BOOK / "README.ru.md", contents)


if __name__ == "__main__":
    build()
