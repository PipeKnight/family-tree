"""Build a search index for transcribed events and derive names within each entry."""

import csv
from dataclasses import dataclass
import re


WORD = r"[А-ЯЁІѢѲ][а-яёіѣѳ]+(?:-[А-ЯЁІѢѲ][а-яёіѣѳ]+)?"
PLAIN_NAME = re.compile(rf"{WORD}(?: {WORD}){{0,2}}")
MODERN_PATRONYMIC = re.compile(
    rf"{WORD}(?<=ович|евич|ёвич|овна|евна|ёвна)|{WORD}(?<=ична)|Ильич|Фомич|Козьмич|Кузьмич"
)
POSSESSIVE_ENDINGS = ("ов", "ев", "ёв", "ин", "ын", "ова", "ева", "ёва", "ина", "ына")
OTHER_PARENTAGE = re.compile(
    r"\b(?:воспитан|воспитатель|при[её]мн|подкидыш|питом|незаконнорожд|внебрач|отчим|усынов)",
    re.IGNORECASE,
)

# Regular consonant stems. Other forms are recorded explicitly so that an unfamiliar
# father's name is never passed through a generic Russian morphology guess.
REGULAR_OV = (
    "Авраам Аким Александр Антип Антон Артамон Архип Борис Гаврил Герасим "
    "Демьян Ермил Ефим Ефрем Захар Иван Игнат Иларион Иоанн Иоаким Иосиф Ипат "
    "Исидор Капитон Карп Кирил Кирилл Клим Константин Ксенофонт Лавр Ларион "
    "Макар Максим Марк Маркел Мартын Мирон Митрофан Назар Никандр "
    "Никифор Никон Нил Полиевкт Потап Прохор Роман Серафим Созон Спиридон "
    "Стефан Степан Тарас Тихон Трифон Трофим Феоктист Филипп Харитон"
).split()
PATRONYMICS = {name: (name + "ов", name + "ович", name + "овна") for name in REGULAR_OV}
PATRONYMICS.update({
    "Адриан": ("Адрианов", "Адрианович", "Адриановна"),
    "Алексей": ("Алексеев", "Алексеевич", "Алексеевна"),
    "Андрей": ("Андреев", "Андреевич", "Андреевна"),
    "Артемий": ("Артемьев", "Артемьевич", "Артемьевна"),
    "Афанасий": ("Афанасьев", "Афанасьевич", "Афанасьевна"),
    "Василий": ("Васильев", "Васильевич", "Васильевна"),
    "Гавриил": ("Гавриилов", "Гавриилович", "Гаврииловна"),
    "Георгий": ("Георгиев", "Георгиевич", "Георгиевна"),
    "Григорий": ("Григорьев", "Григорьевич", "Григорьевна"),
    "Даниил": ("Даниилов", "Даниилович", "Данииловна"),
    "Димитрий": ("Димитриев", "Димитриевич", "Димитриевна"),
    "Дмитрий": ("Дмитриев", "Дмитриевич", "Дмитриевна"),
    "Евгений": ("Евгеньев", "Евгеньевич", "Евгеньевна"),
    "Евсевий": ("Евсевиев", "Евсевиевич", "Евсевиевна"),
    "Евсей": ("Евсеев", "Евсеевич", "Евсеевна"),
    "Евстафий": ("Евстафьев", "Евстафьевич", "Евстафьевна"),
    "Евфимий": ("Евфимиев", "Евфимиевич", "Евфимиевна"),
    "Егор": ("Егоров", "Егорович", "Егоровна"),
    "Емельян": ("Емельянов", "Емельянович", "Емельяновна"),
    "Игнатий": ("Игнатьев", "Игнатьевич", "Игнатьевна"),
    "Илья": ("Ильин", "Ильич", "Ильинична"),
    "Илия": ("Ильин", "Ильич", "Ильинична"),
    "Иаков": ("Иаковлев", "Иаковлевич", "Иаковлевна"),
    "Козма": ("Козмин", "Козьмич", "Козьминична"),
    "Козьма": ("Козьмин", "Козьмич", "Козьминична"),
    "Кузьма": ("Кузьмин", "Кузьмич", "Кузьминична"),
    "Лаврентий": ("Лаврентьев", "Лаврентьевич", "Лаврентьевна"),
    "Леонтий": ("Леонтьев", "Леонтьевич", "Леонтьевна"),
    "Лев": ("Львов", "Львович", "Львовна"),
    "Матфей": ("Матфеев", "Матфеевич", "Матфеевна"),
    "Матвей": ("Матвеев", "Матвеевич", "Матвеевна"),
    "Михаил": ("Михайлов", "Михайлович", "Михайловна"),
    "Никита": ("Никитин", "Никитич", "Никитична"),
    "Николай": ("Николаев", "Николаевич", "Николаевна"),
    "Павел": ("Павлов", "Павлович", "Павловна"),
    "Пётр": ("Петров", "Петрович", "Петровна"),
    "Петр": ("Петров", "Петрович", "Петровна"),
    "Савва": ("Саввин", "Саввич", "Саввична"),
    "Семён": ("Семёнов", "Семёнович", "Семёновна"),
    "Семен": ("Семенов", "Семенович", "Семеновна"),
    "Симеон": ("Симеонов", "Симеонович", "Симеоновна"),
    "Сергей": ("Сергеев", "Сергеевич", "Сергеевна"),
    "Сергий": ("Сергиев", "Сергиевич", "Сергиевна"),
    "Терентий": ("Терентьев", "Терентьевич", "Терентьевна"),
    "Тимофей": ("Тимофеев", "Тимофеевич", "Тимофеевна"),
    "Федор": ("Федоров", "Федорович", "Федоровна"),
    "Феодор": ("Феодоров", "Феодорович", "Феодоровна"),
    "Фёдор": ("Фёдоров", "Фёдорович", "Фёдоровна"),
    "Фома": ("Фомин", "Фомич", "Фоминична"),
    "Яков": ("Яковлев", "Яковлевич", "Яковлевна"),
})

MODERN_FOR_POSSESSIVE = {}
for historical, masculine, feminine in PATRONYMICS.values():
    for old, modern in ((historical, masculine), (historical + "а", feminine)):
        MODERN_FOR_POSSESSIVE.setdefault(old, set()).add(modern)

FEMALE_ENDINGS = (("ский", "ская"), ("цкий", "цкая"))
SURNAME_ENDINGS = ("ов", "ев", "ёв", "ин", "ын")
INVARIANT_ENDINGS = ("ых", "их", "ко", "ук", "юк")
WITNESS_START = re.compile(r"(?:^|[.!?] )((?:Поручители|По жениху)\b[^.!]+)", re.IGNORECASE)
PARTICIPANTS_SEPARATOR = re.compile(r",\s*|;\s*|\s+и\s+")
PARTICIPANT_PREFIX = re.compile(r"^(?:(?:поручители|по жениху|по невесте)\s*[:—-]?\s*)+", re.IGNORECASE)
RELATIVE = re.compile(r"^(сын|дочь) (.+)$", re.IGNORECASE)
INDEX_FIELDS = (
    "record_id", "year", "series", "date_as_written", "role", "as_written",
    "search_name", "modern_search_name", "patronymic_for_search", "surname_for_search",
    "patronymic_basis", "surname_basis", "locality_as_written", "source_file",
    "source_line", "archive_reference",
)


def first(row, *fields):
    return next((row[field] for field in fields if row.get(field)), "")


def genitive(name):
    if name in {"Пётр", "Петр", "Павел", "Лев", "Илья", "Илия"}:
        return {"Пётр": "Петра", "Петр": "Петра", "Павел": "Павла", "Лев": "Льва",
                "Илья": "Ильи", "Илия": "Илии"}[name]
    if name.endswith(("й", "ь")):
        return name[:-1] + "я"
    if name.endswith("а"):
        return name[:-1] + ("и" if name[-2] in "гкхжчшщ" else "ы")
    if name.endswith("я"):
        return name[:-1] + "и"
    return name + "а"


def variants_from_father(given, sex, *, oblique=False):
    if oblique:
        forms = {values for name, values in PATRONYMICS.items() if genitive(name) == given}
        # Пётр and Петр lead to the same spelling. A genuine collision stays open.
        if len(forms) != 1:
            return "", ""
        values, = forms
    else:
        values = PATRONYMICS.get(given)
    if not values:
        return "", ""
    historical, masculine, feminine = values
    return (historical, masculine) if sex == "M" else (historical + "а", feminine)


def surname_for_child(written, sex, *, oblique=False):
    if oblique:
        if written.endswith(("ского", "цкого")):
            written = written[:-3] + "ий"
        elif written.endswith(tuple(ending + "а" for ending in SURNAME_ENDINGS)):
            written = written[:-1]
        elif not written.endswith(INVARIANT_ENDINGS):
            return ""
    if sex == "M" or written.endswith(INVARIANT_ENDINGS):
        return written
    for male, female in FEMALE_ENDINGS:
        if written.endswith(male):
            return written[:-len(male)] + female
    return written + "а" if written.endswith(SURNAME_ENDINGS) else ""


def looks_like_patronymic(word):
    return bool(MODERN_PATRONYMIC.fullmatch(word) or word.endswith(POSSESSIVE_ENDINGS))


@dataclass(frozen=True)
class SearchName:
    as_written: str
    search_name: str = ""
    modern_search_name: str = ""
    patronymic: str = ""
    surname: str = ""
    patronymic_basis: str = ""
    surname_basis: str = ""

    def search_forms(self):
        forms = dict.fromkeys(form for form in (self.search_name, self.modern_search_name)
                              if form and form != self.as_written)
        return " / ".join(forms)


def written_name(written, *, child_in_civil_birth=False):
    if not PLAIN_NAME.fullmatch(written):
        return SearchName(written)
    parts = written.split()
    patronymic = surname = modern_name = ""
    if len(parts) == 3 and looks_like_patronymic(parts[1]):
        patronymic, surname = parts[1:]
        modern = MODERN_FOR_POSSESSIVE.get(patronymic, set())
        if len(modern) == 1:
            form, = modern
            modern_name = f"{parts[0]} {form} {surname}"
    elif len(parts) == 2:
        if MODERN_PATRONYMIC.fullmatch(parts[1]):
            patronymic = parts[1]
        elif child_in_civil_birth:
            surname = parts[1]
    return SearchName(written, modern_search_name=modern_name, patronymic=patronymic, surname=surname,
                      patronymic_basis="recorded" if patronymic else "",
                      surname_basis="recorded" if surname else "")


def child_name(written, father, sex, notes="", *, oblique=False, civil=False):
    recorded = written_name(written, child_in_civil_birth=civil)
    parts = written.split()
    if (sex not in {"M", "F"} or not PLAIN_NAME.fullmatch(written)
            or len(parts) > 2 or OTHER_PARENTAGE.search(notes)):
        return recorded

    # A clear given name in the father's field is enough for the patronymic.
    # An uncertain surname does not invalidate a separately legible given name.
    given, _, rest = father.partition(" ")
    if not re.fullmatch(WORD, given) or (rest and OTHER_PARENTAGE.search(rest)):
        return recorded
    patronymic, modern = variants_from_father(given, sex, oblique=oblique)
    father_parts = father.split() if PLAIN_NAME.fullmatch(father) else []
    surname = recorded.surname
    if not surname and (patronymic or not oblique) and len(father_parts) == 3 and looks_like_patronymic(father_parts[1]):
        surname = surname_for_child(father_parts[2], sex, oblique=oblique)

    # A second token can be the surname or the old possessive patronymic.
    # Preserve it in the lookup and require compatible evidence from the same act.
    if len(parts) == 2 and parts[1] not in {recorded.surname, patronymic, modern, surname}:
        return recorded
    if not (patronymic or surname != recorded.surname):
        return recorded

    child_given = parts[0]
    return SearchName(
        written,
        " ".join(filter(None, (child_given, patronymic, surname))),
        " ".join(filter(None, (child_given, modern, surname))) if modern else "",
        patronymic, surname, "from_named_father" if patronymic else "",
        recorded.surname_basis or ("father_surname_search_hypothesis" if surname else ""),
    )


def deceased_name(row):
    name = first(row, "deceased_as_written", "deceased")
    relative = RELATIVE.fullmatch(row.get("relative_as_written", ""))
    expected_sex = {"сын": "M", "дочь": "F"}
    if relative and expected_sex[relative[1].casefold()] == row.get("sex"):
        return child_name(name, relative[2], row["sex"], row.get("notes", ""), oblique=True)
    return written_name(name)


def list_names(written):
    if not written:
        return
    if PLAIN_NAME.fullmatch(written):
        yield written_name(written)
        return
    yield SearchName(written)
    for fragment in PARTICIPANTS_SEPARATOR.split(written):
        name = PARTICIPANT_PREFIX.sub("", fragment).split(" из ", 1)[0].strip()
        if name != written and PLAIN_NAME.fullmatch(name):
            yield written_name(name)


# Cross-references to other registers are tied to one participant and transcription.
# See ../lukyanovo-foundling-home.ru.md, ЦГА Москвы 108/3/1675, № 15904.
# ЦГА Москвы, 108/3/1727 № 6665 and 108/3/1736 № 6967. Neither father is named.
CHILD_PATRONYMICS = {
    ("church-1901-births-F18", "Васса", "Александра Иванова Владимирова"): ("Иванова", "Ивановна"),
    ("church-1904-births-F18", "Васса", "Анна Филиппова Верина?"): ("Сергеева", "Сергеевна"),
}

MARRIAGE_ALIASES = {
    ("church-1906-marriages-1", "bride", "Татиана Петрова Чогунова?"): "Татьяна Петрова Голубева",
}


def record_names(section, row):
    locality = first(row, "locality_as_written", "birth_place", "death_place", "residence")
    if section == "births":
        father = first(row, "father_as_written", "father")
        child = child_name(first(row, "child_as_written", "child"), father, row["sex"], row.get("notes", ""),
                           civil=row["series"] == "civil")
        key = (row.get("record_id"), child.as_written, first(row, "mother_as_written", "mother"))
        if father in ("", "[отец не указан]") and key in CHILD_PATRONYMICS:
            old, modern = CHILD_PATRONYMICS[key]
            child = SearchName(child.as_written, f"{child.as_written} {old}", f"{child.as_written} {modern}",
                               patronymic=old, patronymic_basis="other_record")
        yield "child", child, locality
        yield "father", written_name(father), locality
        yield "mother", written_name(first(row, "mother_as_written", "mother")), locality
        yield from (("godparents", name, locality) for name in list_names(row.get("godparents_as_written", "")))
    elif section == "deaths":
        yield "deceased", deceased_name(row), locality
        yield "relative", SearchName(row.get("relative_as_written", "")), locality
    else:
        for role in ("groom", "bride"):
            written = row[f"{role}_as_written"]
            alias = MARRIAGE_ALIASES.get((row.get("record_id"), role, written))
            name = written_name(written)
            if alias:
                other = written_name(alias)
                name = SearchName(written, alias, other.modern_search_name, other.patronymic,
                                  other.surname, "other_record", "other_record")
            yield role, name, first(row, f"{role}_locality", f"{role}_residence")
        excerpt = row.get("witnesses_as_written", "")
        if not excerpt and (match := WITNESS_START.search(row.get("notes", ""))):
            excerpt = match[1]
        yield from (("witnesses", name, "") for name in list_names(excerpt))


def write_index(path, records):
    aliases = {}
    seen = set()
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=INDEX_FIELDS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        for section, row in records:
            if row["record_id"] in seen:
                raise ValueError(f"Повтор номера записи в сводных таблицах: {row['record_id']}")
            seen.add(row["record_id"])
            for role, name, locality in record_names(section, row):
                if not name.as_written:
                    continue
                writer.writerow({
                    **{field: row[field] for field in (
                        "record_id", "year", "series", "date_as_written", "source_file", "source_line", "archive_reference"
                    )},
                    "role": role, "as_written": name.as_written,
                    "search_name": name.search_name,
                    "modern_search_name": name.modern_search_name, "patronymic_for_search": name.patronymic,
                    "surname_for_search": name.surname, "patronymic_basis": name.patronymic_basis,
                    "surname_basis": name.surname_basis, "locality_as_written": locality,
                })
                if ((name.search_name or name.modern_search_name) and row["series"] == "church"
                        and role in {"child", "father", "mother", "deceased", "groom", "bride"}):
                    key = (row["source_file"], row["source_line"], role)
                    aliases[key] = name
    return aliases
