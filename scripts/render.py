#!/usr/bin/env python3
"""Render a UTF-8 GEDCOM 5.5.1/7 subset to a standalone HTML file."""
import argparse
from html import escape
from dataclasses import dataclass, field
from datetime import date
import json
from pathlib import Path
import re
import sys

if __package__:
    from .recent_people import first_public_appearances, recently_added
else:
    from recent_people import first_public_appearances, recently_added

LINE = re.compile(r"(\d+) (?:(@[^@\s]+@) )?([A-Za-z0-9_]+)(?: (.*))?")
TEMPLATE = Path(__file__).with_name("tree.html")
HISTORICAL_BIRTH = 1921
HISTORICAL_ESTIMATED_BIRTH = 1918
# Intentionally conservative: a recent death, even when genuine, is not
# needed for this historical-only public prototype.
HISTORICAL_DEATH = 1975
# Reviewed dates transcribed from headstones and regional memorial records for named historical profiles.
# Match both dates for these exact IDs; this does not relax the general cutoff.
VETTED_HISTORICAL_DATES = {
    # Novouralsk Book of Remembrance, 2nd edition, 2025, pp. 122–123, 195, 275, 325
    "@I7822@": ("25 JUN 1924", "2002"),
    "@I7823@": ("19 JAN 1921", "23 JUL 1996"),
    "@I7824@": ("14 JUL 1923", "18 JAN 1994"),
    "@I7825@": ("14 JAN 1921", "25 JUN 2007"),
    "@I7826@": ("31 JAN 1919", "27 MAR 1999"),
    "@I7827@": ("29 SEP 1926", "3 APR 1986"),
    "@I7705@": ("3 NOV 1924", "17 DEC 1998"),  # GASO R-2921/1/1400, fol. 271 and Novouralsk, p. 123
    "@I8201@": ("7 OCT 1918", "30 MAY 2004"),  # Suzun Memorial, record 6766
    "@I7082@": ("3 DEC 1924", "18 OCT 2004"),  # Suzun Memorial 4388 corrects the wartime report
    # Sharchino school notice (1996) and family account (2008). Ivan’s birth year differs by source.
    "@I7128@": ("BET 1921 AND 1922", "24 JAN 1996"),
    "@I7129@": ("", "24 JAN 1996"),
    "@I7295@": ("1926", "1980"),  # Suzun veterans burial list, 26 Nov 2014, p. 17
    "@I6916@": ("1923", "19 SEP 1979"),  # Suzun Memorial 7250, birth variants in GEDCOM
    "@I8628@": ("1927", "21 NOV 2014"),  # Iskitim Book of Memory, record 659
    "@I8535@": ("1927", "BET 1944 AND 1945"),  # Suzun Memorial, record 4734
    "@I8518@": ("4 JAN 1923", "19 JUN 2011"),  # Suzun Memorial, record 2632
    "@I7954@": ("26 AUG 1920", "22 APR 2005"),
    "@I7966@": ("1921", "30 OCT 1995"),
    "@I7927@": ("1 FEB 1925", "25 AUG 2012"),
    "@I7937@": ("14 DEC 1922", "26 JAN 1995"),
    "@I29@": ("20 JUL 1915", "27 NOV 1987"),
    "@I30@": ("6 JUL 1913", "4 MAY 1982"),
    "@I31@": ("17 NOV 1898", "11 AUG 1980"),
    "@I32@": ("31 MAR 1908", "16 MAY 1987"),
}


@dataclass
class Node:
    tag: str
    value: str = ""
    xref: str | None = None
    children: list = field(default_factory=list)

    def all(self, tag):
        return [child for child in self.children if child.tag == tag]

    def first(self, tag):
        return next(iter(self.all(tag)), Node(tag))

    def get(self, tag):
        return self.first(tag).value


def parse(text):
    roots = []
    stack = []
    ids = set()
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        match = LINE.fullmatch(line)
        if not match:
            raise ValueError(f"line {number}: invalid GEDCOM line")
        level, xref, tag, value = match.groups()
        level = int(level)
        if level > len(stack):
            raise ValueError(f"line {number}: skipped GEDCOM nesting level")
        stack = stack[:level]
        if xref:
            if xref in ids:
                raise ValueError(f"line {number}: duplicate record identifier")
            ids.add(xref)
        node = Node(tag.upper(), (value or "").replace("@@", "@"), xref)
        (stack[-1].children if stack else roots).append(node)
        stack.append(node)
    if len(roots) < 3 or roots[0].tag != "HEAD" or roots[-1].tag != "TRLR":
        raise ValueError("expected HEAD and TRLR records")
    if any(n.tag in {"HEAD", "TRLR"} for n in roots[1:-1]):
        raise ValueError("unexpected HEAD or TRLR record")
    return roots


def field_status(node):
    status = node.get("_STATUS").strip().upper()
    if "?" in node.get("NAME") or status in {"HYPOTHESIS", "UNCERTAIN", "DISPUTED"}:
        return "hypothesis"
    return "confirmed" if status == "CONFIRMED" else "unverified"


def event_data(node):
    return {"date": node.get("DATE"), "place": node.get("PLAC")}


def historical_date(value, cutoff):
    # No upper bound can be derived from an AFT date or ambiguous range.
    # A fully specified single year, month-year or day-month-year is enough;
    # reject uncertain and unsupported date forms in public mode.
    match = re.fullmatch(r"(?:(?:[0-9]{1,2} )?(?:JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC) )?([0-9]{4})", value.strip())
    return bool(match and 1 <= int(match.group(1)) <= cutoff)


NAME_PART = r"[^\W\d_]+(?:[ '’\-][^\W\d_]+)*"
PLAIN_NAME = re.compile(rf"(?P<given>{NAME_PART})(?: /(?P<surname>{NAME_PART})/)?")
SURNAME_ONLY = re.compile(rf"/(?P<surname>{NAME_PART})/")
LETTER = r"[^\W\d_]"
MASK_PART = rf"{LETTER}\*\*\*{LETTER}"
MASKED_NAME = re.compile(rf"(?:Имя неизвестно|{MASK_PART}(?: {MASK_PART})?(?: /{MASK_PART}/)?)")
XREF = re.compile(r"@[^@\s]+@")
GRANDPARENT_XREFS = {"@I44@", "@I45@", "@I46@", "@I47@"}
# Individually reviewed historical or deceased relatives in collateral branches.
REVIEWED_OLDER_XREFS = {"@I40@", "@I41@", "@I26@", "@I95@", "@I97@", "@I98@", "@H11@", "@I105@", "@I106@", "@I108@", "@I166@"}
# Reviewed by graph generation, using the existing grandparent-generation anchor.
VLADIMIR_OLDER_XREFS = {
    "@I38@", "@I39@", "@I5704@", "@I5705@", "@I5708@", "@I5710@",
    "@I5711@", "@I5712@", "@I5714@", "@I5715@", "@I5716@", "@I5717@",
    "@I5718@", "@I5719@", "@I5721@", "@I5723@", "@I5724@", "@I5725@",
    "@I5726@", "@I5727@", "@I5728@", "@I5729@", "@I5730@", "@I5731@",
    "@I5732@", "@I5733@", "@I5734@", "@I5735@", "@I5736@", "@I5737@",
    "@I5738@", "@I5739@", "@I5740@", "@I5741@", "@I5742@", "@I5743@",
    "@I5745@", "@I5746@",
}
VLADIMIR_MASKED_XREFS = {"@I5701@", "@I5702@", "@I5703@", "@I5706@", "@I5707@", "@I5709@", "@I5713@", "@I5720@", "@I5722@", "@I5744@"}
# Only these interpretation phrases are individually approved for publication.
# Keep general date, address and free-text restrictions in force.
APPROVED_HEADSTONE_READINGS = {
    ("@I105@", "BIRT"): "INT 1929 (возможно 1923)",
    ("@I105@", "DEAT"): "INT 1991 (чтение надгробия)",
    ("@I108@", "BIRT"): "INT 1939 (чтение надгробия)",
    ("@I108@", "DEAT"): "INT 1981 (чтение надгробия)",
}
APPROVED_DATE_DETAILS = {("@H11@", "DEAT"): "2-е число; месяц не читается"}
# Reviewed public historical summaries. Do not export arbitrary GEDCOM notes.
# See GAKO F-33/6 cases 1358, 1360 and 1361, with the folios in the linked extracts.
LUKYANOVO_UNIONS_SOURCE = (
    "https://github.com/PipeKnight/family-tree/blob/main/"
    "research/lukyanovo-metrical-records.ru.md#горшковы-и-барышниковы"
)
LUKYANOVO_DAUGHTER_HISTORY = (
    "Родной отец — Григорий Горшков. Степан Барышников стал отчимом после того, "
    "как 25 апреля 1917 года обвенчался с её матерью Натальей Евдокимовной.",
)
REFT_PHOTO_SOURCE = "https://sukharev-y.ru/wp-content/uploads/2014/09/53-82.pdf#page=2"
REVIEWED_FAMILY_HISTORIES = {
    "@H11@": ("Мария Григорьевна Ломанова", LUKYANOVO_DAUGHTER_HISTORY),
    "@I167@": ("Елизавета Григорьевна Горшкова", LUKYANOVO_DAUGHTER_HISTORY),
    "@I166@": ("Наталья Евдокимовна Барышникова", (
        "Наталья обвенчалась с Григорием Горшковым 22 января 1897 года. "
        "В метриках у них названы шесть дочерей и два сына. Григорий умер 12 ноября 1913 года.",
        "25 апреля 1917 года Наталья обвенчалась со Степаном Барышниковым. Для обоих это был второй брак. "
        "Отсюда фамилия Барышникова на её надгробии; Степан был отчимом её дочерей, а не их отцом.",
    )),
    "@I411@": ("Григорий Степанов Горшков", (
        "Григорий и Наталья Евдокимовна обвенчались 22 января 1897 года. "
        "В метриках они записаны родителями шести дочерей и двух сыновей.",
        "Григорий умер 12 ноября 1913 года. Только после его смерти, 25 апреля 1917 года, "
        "Наталья вышла замуж за Степана Барышникова.",
    )),
    "@I419@": ("Степан Феодоров Барышников", (
        "Первый брак: 24 января 1887 года Степан обвенчался с Евдокией Тимофеевой. "
        "Она умерла 22 февраля 1917 года. Дети Степана на этой карточке записаны от Евдокии.",
        "Второй брак: 25 апреля 1917 года Степан обвенчался с Натальей Евдокимовной, вдовой Григория Горшкова. "
        "Её дочери от Григория были его падчерицами.",
    )),
    "@I423@": ("Евдокия Тимофеева", (
        "Евдокия обвенчалась со Степаном Барышниковым 24 января 1887 года. "
        "В метриках они записаны родителями детей, показанных на её карточке.",
        "Евдокия умерла 22 февраля 1917 года. Степан женился на Наталье Евдокимовне "
        "25 апреля того же года, уже после смерти Евдокии.",
    )),
}
GRANDPARENT_BIRTH_CUTOFF = 1950
APPROVED_ADDITIONAL_BIRTHS = {
    # S9000, family list in the Novosibirsk memory book, birth year only.
    "@I8853@": {"DATE": "1929"},
    # Prokhorovka enlistment office, 1947. S8958–8959 and officer list S8974, years only.
    "@I8768@": {"DATE": "1924"},
    "@I8770@": {"DATE": "1922"},
    "@I8776@": {"DATE": "1922"},
    "@I8790@": {"DATE": "1922"},
    # Sergey in the Transcaucasian transit register (S8947), separate from I8481.
    "@I8751@": {"DATE": "1924"},
    # Molotov transit record and Lysva draft index (S8944–S8945). Year only.
    "@I8731@": {"DATE": "1923"},
    # Zorino, household 470 and the separate military record (S8937–S8940). Years only.
    "@I8727@": {"DATE": "1924"},
    "@I8728@": {"DATE": "1929"},
    "@I8729@": {"DATE": "1935"},
    "@I8730@": {"DATE": "1925"},
    # Upper Tagil, S7634–S7638. Keep the two Polyakov records separate.
    "@I7828@": {"DATE": "1924"},
    "@I7831@": {"DATE": "1924"},
    "@I7834@": {"DATE": "1924"},
    "@I7838@": {"DATE": "1924"},
    "@I7842@": {"DATE": "1924"},
    # Upper Tagil register, S7582–S7587, S7590–S7592 and S7599–S7620. Year only.
    "@I7755@": {"DATE": "1924"},
    "@I7758@": {"DATE": "1924"},
    "@I7761@": {"DATE": "1924"},
    "@I7764@": {"DATE": "1924"},
    "@I7767@": {"DATE": "1924"},
    "@I7770@": {"DATE": "1924"},
    "@I7773@": {"DATE": "1924"},
    "@I7776@": {"DATE": "1924"},
    "@I7779@": {"DATE": "1924"},
    "@I7782@": {"DATE": "1924"},
    "@I7785@": {"DATE": "1924"},
    "@I7788@": {"DATE": "1924"},
    "@I7791@": {"DATE": "1924"},
    "@I7794@": {"DATE": "1924"},
    "@I7797@": {"DATE": "1924"},
    "@I7800@": {"DATE": "1924"},
    "@I7803@": {"DATE": "1924"},
    "@I7806@": {"DATE": "1924"},
    "@I7809@": {"DATE": "1924"},
    "@I7812@": {"DATE": "1924"},
    "@I7815@": {"DATE": "1924"},
    "@I7818@": {"DATE": "1924"},
    "@I7729@": {"DATE": "1924"},
    "@I7732@": {"DATE": "1924"},
    "@I7735@": {"DATE": "1924"},
    "@I7708@": {"DATE": "1924"},
    "@I7711@": {"DATE": "1924"},
    "@I7714@": {"DATE": "1924"},
    "@I7717@": {"DATE": "1924"},
    "@I7720@": {"DATE": "1924"},
    "@I7723@": {"DATE": "1924"},
    # Bitki household register, folio 202, row 10 (S7418). Year only.
    "@I7612@": {"DATE": "1945"},
    # Tomsk archive, R-309/3/82, household ch34 (S7398). Year only.
    "@I7587@": {"DATE": "1928"},
    # Suzun household registers and biography (S7385–S7391), years only.
    "@I7561@": {"DATE": "1929"},
    "@I7564@": {"DATE": "1932"},
    "@I7565@": {"DATE": "1935"},
    "@I7575@": {"DATE": "1929"},
    "@I7576@": {"DATE": "1929"},
    "@I7577@": {"DATE": "1936"},
    "@I7579@": {"DATE": "1928"},
    "@I7580@": {"DATE": "1948"},
    "@I7583@": {"DATE": "1937"},
    # Mayurovo veteran, Novaya Zhizn, 19 February 2000 (S7019).
    "@I7154@": {"DATE": "1924", "PLAC": "Маюрово"},
    # Novosibirsk election commission, district 171, 1963 (S7016). Year only.
    "@I7152@": {"DATE": "1928"},
    # Bezsonov family, Novosibirsk Book of Memory, vol. 3, entry 1875224. Years only.
    "@I6719@": {"DATE": "1940"},
    "@I6720@": {"DATE": "1941"},
    "@I6721@": {"DATE": "1940"},
    # Bulyshkin family, Novosibirsk Book of Memory, vol. 3, entry 1597269. Years only.
    "@I6700@": {"DATE": "1938"},
    "@I6701@": {"DATE": "1940"},
    "@I6702@": {"DATE": "1941"},
    "@I6704@": {"DATE": "1923"},
    "@I6705@": {"DATE": "1926"},
    "@I6706@": {"DATE": "1929"},
    # Book of Memory, Novosibirsk, vol. 3, entries 1600273–1600275. Year only.
    "@I6661@": {"DATE": "1929"},
    "@I6665@": {"DATE": "1926"},
    "@I6666@": {"DATE": "1932"},
    "@I6667@": {"DATE": "1935"},
    "@I6668@": {"DATE": "1937"},
    "@I6673@": {"DATE": "1925"},
    "@I6674@": {"DATE": "1927"},
    "@I6675@": {"DATE": "1929"},
    "@I6676@": {"DATE": "1941"},
    # Artamonovo and Bitki, Levin and Vryasov households. Year only.
    "@I8604@": {"DATE": "1929"},
    "@I8605@": {"DATE": "1937"},
    "@I8608@": {"DATE": "1928"},
    "@I8609@": {"DATE": "1930"},
    "@I8619@": {"DATE": "1927"},
    "@I8620@": {"DATE": "1931"},
    # Malyshevo registers, spreads ending at leaves 179 and 109. Year only.
    "@I8589@": {"DATE": "1930"},
    "@I8594@": {"DATE": "1925"},
    "@I8595@": {"DATE": "1939"},
    "@I8596@": {"DATE": "1942"},
    # Bitki rural council registers: year only, individually reviewed.
    "@I7928@": {"DATE": "1927"},
    "@I7929@": {"DATE": "1929"},
    "@I7930@": {"DATE": "1938"},
    "@I7931@": {"DATE": "1941"},
    "@I7939@": {"DATE": "1925"},
    "@I7940@": {"DATE": "1928"},
    "@I7943@": {"DATE": "1936"},
    "@I7946@": {"DATE": "1932"},
    "@I7947@": {"DATE": "1935"},
    "@I7948@": {"DATE": "1941"},
    # Shigaevo, household 49, row 4. Only the recorded year is approved.
    "@I7967@": {"DATE": "1927"},
    # Pervomaisky, register rows 4–8. Approval covers years only.
    "@I7971@": {"DATE": "1923"},
    "@I7972@": {"DATE": "1925"},
    "@I7973@": {"DATE": "1928"},
    "@I7974@": {"DATE": "1930"},
    "@I7975@": {"DATE": "1934"},
    # Novosibirsk Book of Memory, vol. 3. Publish only the listed birth year.
    "@I8028@": {"DATE": "1924"},
    "@I8031@": {"DATE": "1922"},
    "@I8032@": {"DATE": "1923"},
    "@I8033@": {"DATE": "1927"},
    "@I8036@": {"DATE": "1925"},
    "@I8037@": {"DATE": "1929"},
    "@I8039@": {"DATE": "1933"},
    # Ploskoe and Sharchino household registers, six children. Years only.
    "@I8062@": {"DATE": "1930"},
    "@I8063@": {"DATE": "1935"},
    "@I8065@": {"DATE": "1922"},
    "@I8066@": {"DATE": "1931"},
    "@I8069@": {"DATE": "1930"},
    "@I8070@": {"DATE": "1935"},
    # Sharchino, 5th section, household 96, rows 6 and 7.
    "@I8078@": {"DATE": "1937"},
    "@I8079@": {"DATE": "1940"},
    "@H09@": {"DATE": "19 APR 1939", "PLAC": "город Ленинград республиканского подчинения, РСФСР, СССР"},
    "@I93@": {"DATE": "23 SEP 1953", "PLAC": "рабочий посёлок Никольская Пестравка, Николо-Пестравский район, Пензенская область, РСФСР, СССР"},
}
IDENTITY_HINTS = {
    "BITKI_LYUDMILA": "Мать — Евдокия Минеевна Неустроева, по свидетельству семьи. В газетах, возможно, упомянута как Люда.",
    "SHABALIN_1933": "Брат Таисьи · 1933",
    "SHABALIN_1934": "Муж Марии · 1934",
    "WWI_LOSS_INDEX": "Картотека Первой мировой войны",
    "REPORT_362_DIVISION": "Донесение 362-й стрелковой дивизии",
    "RECORD_1791": "Исповедная ведомость · 1791",
    "RECORD_1827": "Исповедная ведомость · 1827",
    "WIFE_EGOR_1902": "Жена Егора Осиповича",
    "WIFE_IVAN_1900": "Жена Ивана Сафроновича",
    "FAMILY_CANDIDATE": "Семейное древо · возможный дубль",
    "ARCHIVE_CANDIDATE": "Архивная запись · возможный дубль",
    "EARLIER_SAME_NAME": "Старшее поколение · рабочая схема",
    "LATER_SAME_NAME": "Младшее поколение · рабочая схема",
    "RECORD_1736": "Другая запись · 1736",
    "RECORD_1841": "Другая запись · 1841",
}

# This is individual consent, not a way to make other living records public.
OWNER_XREF = "@I52@"
OWNER_BIRTH = {"DATE": "7 JUL 1999", "PLAC": "Москва"}
# Explicit family testimony authorizes only this burial locality, not dates or other events.
APPROVED_BURIAL_PLACES = dict.fromkeys(("@I44@", "@I105@", "@I106@", "@I107@", "@I108@", "@H11@", "@I166@"), "деревня Лукьяново, Малоярославецкий район, Калужская область, Россия")
PRIVATE_FAMILY_XREFS = {"@I49@", "@I50@", "@I51@", "@I53@", "@I54@", "@I57@", "@I94@", "@I433@"}
REQUIRED_MASKED_XREFS = PRIVATE_FAMILY_XREFS | {
    "@I01@", "@I02@", "@I04@", "@I05@", "@I08@", "@I12@",
    "@I48@", "@I92@",
    "@I96@", "@I101@",
    "@I102@", "@I165@",
}
MONTHS = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")
VETTED_DATE = re.compile(r"(?:(?:([0-9]{1,2}) )?(" + "|".join(MONTHS) + r") )?([0-9]{4})")
LOCALITY = re.compile(rf"{LETTER}(?:{LETTER}|[ .,'’()\-–]){{0,127}}")
ADDRESS_WORD = re.compile(
    r"(?<!\w)(?:улица|ул|литер|корп|корпус|квартира|кварт|кв|подъезд|этаж|"
    r"street|str|avenue|ave|apt|suite|apartment|floor|postcode|zipcode)(?!\w)", re.IGNORECASE
)


def vetted_grandparent_event(event, key, *, reading=None, detail=None):
    """Allow only fixed dates and locality-level places, with no free text."""
    if event.tag == "DEAT" and event.value == "Y" and not event.children:
        return None  # Death is recorded, but no date or place was supplied.
    if event.value not in {"", "Y"} or not event.children or len(event.children) > 2 + bool(detail):
        raise ValueError(f"{key}: invalid GRANDPARENT event")
    seen = set()
    event_date = None
    for part in event.children:
        if part.tag not in {"DATE", "PLAC", "_DATE_DETAIL"} or part.tag in seen or part.children:
            raise ValueError(f"{key}: extra or nested GRANDPARENT event fields")
        seen.add(part.tag)
        if part.tag == "_DATE_DETAIL":
            if detail is None or part.value != detail:
                raise ValueError(f"{key}: date detail outside the individually approved facts")
            continue
        if part.tag == "PLAC":
            if not LOCALITY.fullmatch(part.value) or ADDRESS_WORD.search(part.value):
                raise ValueError(f"{key}: GRANDPARENT event place must be an approved locality")
            continue
        value = part.value
        if reading is not None and value == reading:
            value = reading[4:].split(" (", 1)[0]
        match = VETTED_DATE.fullmatch(value)
        if not match:
            raise ValueError(f"{key}: invalid GRANDPARENT event date")
        day, month, year = match.groups()
        today = date.today()
        try:
            event_date = date(int(year), MONTHS.index(month) + 1 if month else 1, int(day or 1))
        except ValueError:
            raise ValueError(f"{key}: invalid GRANDPARENT calendar date") from None
        if (event.tag == "BIRT" and event_date.year > GRANDPARENT_BIRTH_CUTOFF) or event_date > today:
            raise ValueError(f"{key}: GRANDPARENT event date is out of range")
    return event_date



# Bind each documented name variant to its historical record and source.
REVIEWED_ALIASES = {
    # TsGA Moscow 203/782/279, birth 830, same event as 2123/2/9.
    "@I9007@": ("Савелий Ларионов /Гордеев/", "@S19006@"),
    "@I9008@": ("Анастасия Феодосиева /Гардеева/", "@S19006@"),
    "@I40@": ("Люда", "@S5470@"),
    "@I8753@": ("Просковья Федоровна /Немыкина/", "@S8958@"),
    "@I8196@": ("Наташа /Неустроева/", "@S5694@"),
    "@I7171@": ("Александра Павловна /Шатоба/", "@S7040@"),
    "@I7178@": ("Клавдия Яковлевна /Лыкова/", "@S7041@"),
    "@I7181@": ("Александра Яковлевна /Зеляева/", "@S7041@"),
    "@I8563@": ("Т /Неустроева/", "@S6995@"),
    "@I8112@": ("Валентина Фисовна /Немыкина/", "@S6987@"),
    "@I8361@": ("Августа Дмитриевна /Палецкая/", "@S6964@"),
    "@I6686@": ("Елена Владимировна /Неустроева/", "@S6920@"),
    "@I6924@": ("Таисия Никитична /Малькова/", "@S6762@"),
    # Second settlement list, 1890, GAAK 3/1/825, fol. 182, entry 28.
    "@I8476@": ("Никита Филлипов /Немыкин/", "@S6217@"),
    "@I8482@": ("Анфея Ефимовна /Мингалева/", "@S6474@"),
    "@I8600@": ("Анисия Михайловна /Левина/", "@S6434@"),
    "@I8352@": ("Ольга Александровна /Утешева/", "@S6329@"),
}
REVIEWED_DEATH_NOTICES = {
    "@I7640@": "@S7467@",  # Chingizskoye, 1815. The bride’s father had already died.
    "@I8490@": "@S7176@",  # Bitki school notice for the Litavrina and Neustroeva sisters, 2018
    "@I8432@": "@S7027@",  # Novaya Zhizn, 6 November 2009, p. 11
    "@I7955@": "@S6995@",  # Daughter’s letter, 12 June 1999
    "@I7120@": "@S6959@",  # Family notice, 8 April 1995
    "@I8359@": "@S6932@",  # Director of Raitop, 1991
    "@I8202@": "@S6940@",  # Bitki, 1992
    "@I6922@": "@S6761@",  # Sharchino household extract, death noted without date
    # Fathers explicitly deceased by the wedding. No date of death given.
    "@I7884@": "@S7658@",
    "@I6869@": "@S6701@",
    "@I6862@": "@S6698@",
    "@I6865@": "@S6699@",
    "@I6815@": "@S6684@",
    "@I6821@": "@S6685@",
    "@I6823@": "@S6686@",
    # Sikov names both fallen soldiers, but dates only the presentation.
    "@I6803@": "@S6680@",
    "@I6805@": "@S6680@",
    "@I8600@": "@S6431@",
    "@I8112@": "@S6329@",
    "@I8488@": "@S6352@",
    "@I8562@": "@S6406@",
}


def public_name_parts(name, key, *, romanized=False, surname_only=False, name_type='', surname_evidence=False, source_refs=()):
    """Check that optional components do not carry extra identifying data."""
    match = (SURNAME_ONLY if surname_only else PLAIN_NAME).fullmatch(name.value)
    if not match:
        raise ValueError(f"{key}: invalid NAMEONLY name")
    expected = {} if surname_only else {"GIVN": match["given"]}
    if match["surname"]:
        expected["SURN"] = match["surname"]
    if romanized:
        expected["TYPE"] = "Cyrillic transliteration"
    if name_type:
        if not match["surname"] and name_type != "aka":
            raise ValueError(f"{key}: a typed name must specify a surname")
        expected["TYPE"] = name_type
    if match["surname"] and not romanized and surname_evidence and not surname_only:
        expected["_NAME_EVIDENCE"] = "HYPOTHESIS"
    seen = set()
    for part in name.children:
        if part.tag == "ROMN" and not romanized and part.tag not in seen:
            public_name_parts(part, key, romanized=True, surname_only=surname_only)
        elif (name_type in {"married", "aka"} and part.tag == "SOUR" and part.tag not in seen
              and not part.children and part.value in source_refs and XREF.fullmatch(part.value)):
            pass
        elif part.tag not in expected or part.tag in seen or part.children or part.value != expected[part.tag]:
            raise ValueError(f"{key}: invalid or unsupported NAMEONLY name component")
        seen.add(part.tag)
    if surname_only and "SURN" not in seen:
        raise ValueError(f"{key}: surname-only name requires a matching SURN")
    if romanized and seen != expected.keys():
        raise ValueError(f"{key}: ROMN requires a TYPE and mirrored name components")
    if name_type and "TYPE" not in seen:
        raise ValueError(f"{key}: additional name must be explicitly typed")
    if name_type in {"married", "aka"} and "SOUR" not in seen:
        raise ValueError(f"{key}: a documented alternate surname requires a source")


ASSOCIATION_KINDS = {"IDENTITY": "Possible identity match", "KINSHIP": "Possible kinship"}

# Only this reviewed historical hypothesis may show an explanation. Never
# export arbitrary ASSO notes (including notes from the encrypted tree).
REVIEWED_RESEARCH_LINKS = {
    frozenset({"@I24@", "@I135@"}): {
        "summary": 'Рабочая гипотеза: отцы Антона и Сафрона могли быть братьями. В таком случае Антон и Сафрон были бы двоюродными братьями.',
        "source": (
            "https://github.com/PipeKnight/family-tree/blob/main/"
            "research/penza-two-villages-1917.ru.md#связь-между-дворами-антона-и-сафрона"
        ),
    },
}


def association_kind(node, *, minimized=False):
    """Validate opt-in cross-references; never project free-text/sources."""
    kinds, roles = node.all("_HYPOTHESIS"), node.all("RELA")
    if len(kinds) != 1 or len(roles) != 1 or not XREF.fullmatch(node.value):
        raise ValueError("invalid hypothesis association")
    kind = kinds[0].value
    if kind not in ASSOCIATION_KINDS or roles[0].value != ASSOCIATION_KINDS[kind]:
        raise ValueError("unrecognized hypothesis association")
    if kinds[0].children or roles[0].children:
        raise ValueError("nested hypothesis labels are not supported")
    for item in node.children:
        if item.tag in {"_HYPOTHESIS", "RELA"}:
            continue
        if item.tag == "SOUR" and XREF.fullmatch(item.value) and (not minimized or not item.children):
            continue
        if not minimized and item.tag == "NOTE":
            continue
        raise ValueError("unsupported hypothesis association field")
    return kind


def vetted_burial_event(event, key):
    """Project a single burial locality/date independently from the death."""
    if event.value not in {"", "Y"} or not event.children or len(event.children) > 2:
        raise ValueError(f"{key}: invalid public burial event")
    seen = set()
    for part in event.children:
        if part.tag not in {"PLAC", "DATE"} or part.tag in seen or part.children:
            raise ValueError(f"{key}: unsupported public burial event field")
        seen.add(part.tag)
        if part.tag == "PLAC":
            if not LOCALITY.fullmatch(part.value) or ADDRESS_WORD.search(part.value):
                raise ValueError(f"{key}: public burial place must be a locality")
        else:
            match = VETTED_DATE.fullmatch(part.value)
            if not match:
                raise ValueError(f"{key}: invalid public burial date")
            day, month, year = match.groups()
            try:
                value = date(int(year), MONTHS.index(month) + 1 if month else 1, int(day or 1))
            except ValueError:
                raise ValueError(f"{key}: invalid public burial date") from None
            if value > date.today():
                raise ValueError(f"{key}: public burial date is in the future")


def public_mode(node, key, source_refs=()):
    """Check all person fields for minimized records, not just output fields."""
    approvals = node.all("_PUBLIC")
    if len(approvals) != 1 or approvals[0].value != "Y" or approvals[0].children:
        raise ValueError(f"{key}: public rendering requires exactly one individual _PUBLIC Y marker")
    if node.all("RESN"):
        raise ValueError(f"{key}: restricted individual cannot be rendered publicly")
    modes = node.all("_PUBLIC_MODE")
    if node.xref in REQUIRED_MASKED_XREFS | VLADIMIR_MASKED_XREFS and (len(modes) != 1 or modes[0].value != "MASKED"):
        raise ValueError(f"{key}: this family member must stay masked")
    if not modes:
        return "DATED"
    if len(modes) != 1 or modes[0].children or modes[0].value not in {"MASKED", "NAMEONLY", "GRANDPARENT", "OWNER"}:
        raise ValueError(f"{key}: invalid or ambiguous public record mode")
    mode = modes[0].value
    if mode == "OWNER":
        if node.xref != OWNER_XREF:
            raise ValueError(f"{key}: OWNER mode is not approved for this record")
        # Inspect the complete record so private notes or links cannot be
        # uploaded merely because the viewer wouldn't render them.
        allowed = {"NAME", "SEX", "BIRT", "FAMC", "_PUBLIC", "_PUBLIC_MODE", "_STATUS"}
        required = allowed - {"_STATUS"}
        seen = set()
        for item in node.children:
            if item.tag not in allowed or item.tag in seen:
                raise ValueError(f"{key}: unsupported or duplicate OWNER field")
            seen.add(item.tag)
            if item.tag == "NAME":
                public_name_parts(item, key)
            elif item.tag == "BIRT":
                if (item.value not in {"", "Y"} or len(item.children) != len(OWNER_BIRTH)
                        or any(n.children for n in item.children)
                        or {n.tag: n.value for n in item.children} != OWNER_BIRTH):
                    raise ValueError(f"{key}: OWNER birth fields outside approved scope")
            elif item.children:
                raise ValueError(f"{key}: nested fields are not allowed in OWNER person")
            elif item.tag == "FAMC" and not XREF.fullmatch(item.value):
                raise ValueError(f"{key}: invalid OWNER family pointer")
            elif item.tag == "_STATUS" and item.value != "CONFIRMED":
                raise ValueError(f"{key}: invalid OWNER status")
            elif item.tag == "SEX" and item.value not in {"M", "F", "U", "X"}:
                raise ValueError(f"{key}: invalid OWNER sex")
        if not required <= seen:
            raise ValueError(f"{key}: missing required OWNER field")
        return mode
    allowed = {"NAME", "FAMC", "FAMS", "_PUBLIC", "_PUBLIC_MODE", "_STATUS"}
    if mode == "MASKED":
        allowed.add("SEX")
        if len(node.all("SEX")) > 1:
            raise ValueError(f"{key}: duplicate MASKED sex")
    if mode in {"NAMEONLY", "GRANDPARENT"}:
        allowed |= {"SEX", "SOUR", "_IDENTITY", "_NAME_EVIDENCE"}
    if mode == "NAMEONLY":
        allowed.add("ASSO")
        if node.xref in REVIEWED_DEATH_NOTICES:
            allowed.add("DEAT")
    approved_burial = APPROVED_BURIAL_PLACES.get(node.xref)
    if mode in {"NAMEONLY", "GRANDPARENT"} and approved_burial:
        allowed.add("BURI")
        if len(node.all("BURI")) > 1:
            raise ValueError(f"{key}: duplicate burial event")

    if mode == "GRANDPARENT":
        if node.xref not in GRANDPARENT_XREFS | REVIEWED_OLDER_XREFS | VLADIMIR_OLDER_XREFS and node.xref not in APPROVED_ADDITIONAL_BIRTHS:
            raise ValueError(f"{key}: GRANDPARENT mode is not approved for this record")
        allowed |= {"BIRT", "DEAT"}
        if any(len(node.all(tag)) > 1 for tag in ("BIRT", "DEAT", "SEX", "_STATUS")):
            raise ValueError(f"{key}: duplicate GRANDPARENT field")
    names = node.all("NAME")
    mask_or_name = MASKED_NAME if mode == "MASKED" else PLAIN_NAME
    minimized = mode in {"NAMEONLY", "GRANDPARENT"}
    married_names = [name for name in names if name.get("TYPE") == "married"]
    if minimized and (len(married_names) > 1 or (married_names and node.get("SEX") != "F")):
        raise ValueError(f"{key}: unsupported married name in {mode} person")
    limit = (2 + bool(married_names and married_names[0] is not names[0])) if minimized else 1
    if mode == "GRANDPARENT" and node.xref == "@I40@" and sum(n.get("TYPE") == "aka" for n in names[1:]) == 1:
        limit += 1
    surname_only = mode == "NAMEONLY" and len(names) == 1 and names[0].value.startswith("/")
    if surname_only:
        mask_or_name = SURNAME_ONLY
    if not 1 <= len(names) <= limit or not mask_or_name.fullmatch(names[0].value):
        raise ValueError(f"{key}: invalid {mode} name")
    dates = {}
    for item in node.children:
        if item.tag not in allowed:
            raise ValueError(f"{key}: unsupported field in {mode} person")
        if item.tag == "NAME":
            if mode == "MASKED" and item.children:
                raise ValueError(f"{key}: unsupported name field in MASKED person")
            if mode in {"NAMEONLY", "GRANDPARENT"}:
                if surname_only:
                    public_name_parts(item, key, surname_only=True)
                    continue
                name_type = item.get("TYPE")
                if (mode == "NAMEONLY" or node.xref == "@I40@") and item is not names[0] and name_type == "aka":
                    if (item.value, item.get("SOUR")) != REVIEWED_ALIASES.get(node.xref):
                        raise ValueError(f"{key}: unreviewed alternate name")
                    if node.xref == "@I40@" and item.first("ROMN").value != "Lyuda":
                        raise ValueError(f"{key}: unreviewed alternate spelling")
                    public_name_parts(item, key, name_type="aka", source_refs=source_refs)
                    continue
                if item is not names[0] and name_type not in {"maiden", "married"}:
                    raise ValueError(f"{key}: unsupported alternate name in {mode} person")
                public_name_parts(item, key, name_type=name_type if name_type in {"maiden", "married"} else "",
                                  surname_evidence=name_type != "married", source_refs=source_refs)
        elif item.tag == "ASSO":
            association_kind(item, minimized=True)
        elif item.tag == "BURI":
            if item.value not in {"", "Y"} or len(item.children) != 1 or (
                    (place := item.children[0]).tag != "PLAC" or place.children or place.value != approved_burial):
                raise ValueError(f"{key}: burial fields outside the individually approved locality")
        elif mode == "GRANDPARENT" and item.tag in {"BIRT", "DEAT"}:
            if (approved := APPROVED_ADDITIONAL_BIRTHS.get(node.xref)) is not None:
                if (item.tag != "BIRT" or len(item.children) != len(approved)
                        or any(n.children for n in item.children)
                        or {n.tag: n.value for n in item.children} != approved):
                    raise ValueError(f"{key}: date/place outside the individually approved facts")
            else:
                dates[item.tag] = vetted_grandparent_event(
                    item, key,
                    reading=APPROVED_HEADSTONE_READINGS.get((node.xref, item.tag)),
                    detail=APPROVED_DATE_DETAILS.get((node.xref, item.tag)),
                )
        elif mode == "NAMEONLY" and item.tag == "DEAT":
            citation = item.first("SOUR")
            if (item.value != "Y" or len(node.all("DEAT")) != 1 or len(item.children) != 1
                    or citation.children or citation.value not in source_refs
                    or citation.value != REVIEWED_DEATH_NOTICES.get(node.xref)):
                raise ValueError(f"{key}: invalid death notice")
        elif (item.tag == "FAMC" and item.children and (mode in {"NAMEONLY", "GRANDPARENT"} or
                (mode == "MASKED" and names[0].value == "Имя неизвестно"))):
            # One fixed marker only. No private text or other nested fields.
            pedi = item.children[0]
            if (not XREF.fullmatch(item.value) or len(item.children) != 1 or
                    pedi.tag != "PEDI" or pedi.children or
                    (pedi.value != "other" and not (mode == "NAMEONLY" and pedi.value in {"foster", "adopted"}))):
                raise ValueError(f"{key}: invalid household membership")
        elif item.children:
            raise ValueError(f"{key}: nested fields are not allowed in {mode} person")
        elif item.tag in {"FAMC", "FAMS", "SOUR"} and not XREF.fullmatch(item.value):
            raise ValueError(f"{key}: invalid pointer in {mode} person")
        elif item.tag == "_STATUS" and item.value not in {"CONFIRMED", "UNVERIFIED", "HYPOTHESIS", "UNCERTAIN", "DISPUTED"}:
            raise ValueError(f"{key}: invalid status in {mode} person")
        elif item.tag == "SEX" and item.value not in {"M", "F", "U", "X"}:
            raise ValueError(f"{key}: invalid sex in {mode} person")
    # Compare years only: a standalone year is not a known calendar day.
    birth, death = dates.get("BIRT"), dates.get("DEAT")
    if birth and death and death.year < birth.year:
        raise ValueError(f"{key}: death precedes birth")
    return mode


def display_name(value):
    return " ".join(value.replace("/", " ").split())


def recorded_surname(record):
    parts = record.value.split("/")
    return (record.get("SURN") or (parts[1] if len(parts) >= 3 else "")).strip()


def comparable_surname(surname):
    """Compare already recorded Russian surname forms; do not generate a spouse's name."""
    key = surname.casefold().replace("ё", "е")
    for ending, replacement in (("ова", "ов"), ("ева", "ев"), ("ина", "ин"),
                                ("ская", "ский"), ("цкая", "цкий"), ("ая", "ый"), ("яя", "ий")):
        if key.endswith(ending):
            return key[:-len(ending)] + replacement
    return key


def feminine_married_form(surname):
    """Only inflect common, unambiguous single Cyrillic surname forms."""
    if not re.fullmatch(r"[А-ЯЁ][а-яё]{2,}", surname):
        return ""
    if surname.endswith(("ов", "ев", "ёв", "ин", "ын")):
        return surname + "а"
    if surname.endswith(("ский", "цкий")):
        return surname[:-2] + "ая"
    return ""


def likely_married_surname(key, tree, people_by_id, families_by_id, records, maiden):
    woman = tree["people"][key]
    first = people_by_id[key]
    if (woman["masked"] or first.all("RESN")
            or woman["name"] == "Имя неизвестно"):
        return ""
    # Don't override another surname borne by the woman, even if its role is unclear.
    if any(recorded_surname(name) and recorded_surname(name) not in maiden for name in records):
        return ""
    if len({comparable_surname(value) for value in maiden}) > 1:
        return ""
    marriages = [fid for fid in woman["asParent"] if tree["families"][fid]["marriageRecorded"]]
    if len(marriages) != 1:
        return ""
    fid = marriages[0]
    union = tree["families"][fid]
    if union["status"] != "confirmed":
        return ""
    husband_id = next(partner for partner in union["partners"] if partner != key)
    husband = tree["people"][husband_id]
    second = people_by_id[husband_id]
    if (husband["masked"] or husband["sex"] != "M" or husband["status"] != "confirmed"
            or second.all("RESN")):
        return ""
    events = families_by_id[fid].all("MARR")
    if len(events) != 1 or events[0].get("_STATUS") not in {"", "CONFIRMED"}:
        return ""
    event_date = events[0].get("DATE")
    if event_date:
        if not historical_date(event_date, 1940):
            return ""
    elif not all(historical_date(p["birth"]["date"], HISTORICAL_BIRTH)
                 or historical_date(p["death"]["date"], HISTORICAL_DEATH) for p in (woman, husband)):
        return ""
    names = [(recorded_surname(name), name) for name in second.all("NAME") if recorded_surname(name)]
    if not names or len({value for value, _ in names}) != 1:
        return ""
    if any(name.get("_NAME_EVIDENCE") or name.get("_STATUS") not in {"", "CONFIRMED"}
           for _, name in names):
        return ""
    return feminine_married_form(names[0][0])


def attach_display_names(tree, people, families, aliases):
    people_by_id = {aliases[ref]: node for ref, node in people.items()}
    families_by_id = {aliases[ref]: node for ref, node in families.items()}
    for key, person in tree["people"].items():
        if person["masked"]:
            continue
        records = [name for name in people_by_id[key].all("NAME") if name.value.strip()]
        inferred = {recorded_surname(record) for record in records
                    if record.get("_NAME_EVIDENCE") == "HYPOTHESIS" and recorded_surname(record)}
        if inferred:
            person["surnameEvidence"] = "hypothesis"
        if not records:
            continue
        primary = records[0]
        if primary.get("_NAME_EVIDENCE") == "HYPOTHESIS" and recorded_surname(primary):
            person["displayName"] = person["name"] + " ?"
        if person["sex"] != "F":
            continue

        def marked(values):
            return " / ".join(value + " ?" if value in inferred else value for value in values)

        def forms(types):
            return list(dict.fromkeys(recorded_surname(record) for record in records
                                      if record.get("TYPE").strip().casefold() in types
                                      and recorded_surname(record)))

        maiden = forms({"maiden"})
        married = forms({"married"})
        primary_surname = recorded_surname(primary)
        unions = [tree["families"][fid] for fid in person["asParent"]
                  if tree["families"][fid]["status"] == "confirmed"]
        documented_marriage = any(union["marriageRecorded"] for union in unions)
        partner_names = {comparable_surname(surname) for union in unions for partner in union["partners"]
                         if partner != key and not tree["people"][partner]["masked"]
                         and tree["people"][partner]["sex"] == "M"
                         for surname in tree["people"][partner].get("surnames", [])}
        # Legacy records often put the surname used in a union in the primary
        # NAME. Reuse it only when recorded for this woman and corroborated by
        # a documented marriage or a separately recorded maiden name.
        if (primary_surname and not primary.get("TYPE") and primary_surname not in maiden
                and (documented_marriage or maiden)
                and comparable_surname(primary_surname) in partner_names):
            married = list(dict.fromkeys([primary_surname, *married]))
        elif married and primary_surname and primary_surname not in maiden and not primary.get("TYPE"):
            married = list(dict.fromkeys([primary_surname, *married]))

        given = " ".join(primary.value.split("/", 1)[0].split())
        if not given:
            continue
        probable_married = "" if married else likely_married_surname(
            key, tree, people_by_id, families_by_id, records, maiden)
        if married:
            # The primary recorded surname is first when available. Older
            # married forms remain named aliases for the card and search.
            label = f"{given} {marked(married[:1])} ({marked(maiden) or 'н/д'})"
        elif probable_married:
            person["surnameEvidence"] = "hypothesis"
            label = f"{given} {probable_married} ? ({marked(maiden) or 'н/д'})"
        elif maiden and primary_surname and primary_surname not in maiden and not primary.get("TYPE"):
            # Preserve a separately recorded surname even when its origin is
            # unclear (e.g. a surname used in a will but no marriage found).
            label = f"{given} {marked([primary_surname])} ({marked(maiden)})"
        elif documented_marriage and maiden:
            label = f"{given} н/д ({marked(maiden)})"
        elif maiden and not primary_surname:
            label = f"{given} {marked(maiden)}"
        else:
            continue
        if label != person["name"]:
            person["displayName"] = label


# Only a complete public catalogue or record URL can leave a source record.
# Do not scan narrative notes for links, or copy citation text into the site.
MILITARY_RECORD = re.compile(
    r"https://(?:obd-memorial\.ru/html/info\.htm\?id=[0-9]+"
    r"|pamyat-naroda\.ru/heroes/[a-z_0-9-]+/"
    r"|vov\.mos\.ru/collections/moscow-defense/local-air-defense-soldiers/[а-яё]+(?:-[а-яё]+)*_[0-9a-f]{5}"
    r"|podvignaroda\.ru/\?#id=[0-9]+&tab=navDetailMan(?:Award|Card|Ubil)"
    r"|gwar\.mil\.ru/(?:heroes/[a-z_0-9]+/|cdn/imagesfww/KartotekaPoter/[0-9]+_[A-Z]/[0-9]+\.jpg)"
    r"|archive\.admoblkaluga\.ru/gako/object/[0-9]+"
    r"|ais\.arhivpnz\.ru/Pages/StorageFiles/StorageFilesList\.aspx\?ItemId=[0-9]+&ItemType=5"
    r"|poisk\.re/(?:person/nominal|awards/(?:cards|anniversaries))/[0-9]+"
    r"|elib\.tomsk\.ru/elib/data/[0-9]{4}/[0-9]{4}-[0-9]{4}-web/[0-9]+\.jpg"
    r"|ya\.ru/archive/catalog/f45f9f4d-fc24-4f93-973f-92a651e69355/129"
    r"|yakovlbibl\.ru/vspomnim-vsex-poimenno/"
    r"|suzun-spr\.ru/residents/[A-Za-z_]+-[0-9]+/"
    r"|metriki\.gaso-ural\.ru/show/images/[0-9]+/)"
)


def military_sort_key(event):
    match = VETTED_DATE.search(event["date"])
    if not match:
        return (10000, 0, 0)
    day, month, year = match.groups()
    return (int(year), MONTHS.index(month) + 1 if month else 0, int(day or 0))


def military_events(person, sources):
    """Use explicitly reviewed records only. A missing report is never a death."""
    events = []
    for node in person.children:
        if node.tag not in {"EVEN", "OCCU"} or node.get("_MILITARY") != "Y":
            continue
        if node.all("RESN"):
            continue
        title = node.get("TYPE") if node.tag == "EVEN" else node.value
        citation = node.first("SOUR")
        source = sources.get(citation.value)
        if not title or not source or citation.all("RESN"):
            raise ValueError("military entry needs a title and an unrestricted primary source")
        for tag in ("_MILITARY", "_PUBLIC_DETAIL", "DATE", "PLAC", "TYPE", "_STATUS"):
            if len(node.all(tag)) > 1 or node.first(tag).children:
                raise ValueError(f"ambiguous or nested military field {tag}")
        event = {"title": title, **event_data(node)}
        if node.get("_PUBLIC_DETAIL"):
            event["detail"] = node.get("_PUBLIC_DETAIL")
        if node.get("_STATUS"):
            event["status"] = field_status(node)
        # A citation can select a particular folio in a multi-image source.
        links = citation.all("_PUBLIC_URL") or source.all("NOTE")
        link = next((n.value for n in links if not n.children and MILITARY_RECORD.fullmatch(n.value)), None)
        if link:
            event["source"] = link
        events.append(event)
    return sorted(events, key=military_sort_key)


def build_data(roots, public=False, bookmarks=None, *, include_ancestors=False):
    if bookmarks is not None:
        if not isinstance(bookmarks, dict) or set(bookmarks) != {"people", "redirects"}:
            raise ValueError("invalid public bookmark table")
        stable, redirects = bookmarks["people"], bookmarks["redirects"]
        if not isinstance(stable, dict) or not isinstance(redirects, dict):
            raise ValueError("invalid public bookmark entries")
        expected = {r.xref for r in roots if r.tag == "INDI"}
        if set(stable) != expected:
            raise ValueError("public bookmark table must cover exactly the published individuals")
        ids = list(stable.values()) + list(redirects)
        if any(not isinstance(i, str) or not re.fullmatch(r"p(?:0|[1-9][0-9]*)", i)
               or i == "p54" for i in ids) or len(set(ids)) != len(ids):
            raise ValueError("invalid, reserved, or duplicate public bookmark")
        if any(not isinstance(i, str) or i not in stable.values() or i == "p0"
               for i in redirects.values()):
            raise ValueError("bookmark redirects must point directly to a non-owner card")
    else:
        stable, redirects = {}, {}
    people = {}
    families = {}
    aliases = {}
    for record in roots:
        if record.tag not in {"INDI", "FAM"}:
            continue
        if not record.xref:
            raise ValueError(f"missing identifier on {record.tag} record")
        # No internal database IDs in the generated snapshot.
        key = f"p{len(people) + 1}" if record.tag == "INDI" else f"f{len(families) + 1}"
        if record.tag == "INDI":
            owner = record.xref == OWNER_XREF and record.get("_PUBLIC_MODE") == "OWNER"
            if stable:
                key = stable[record.xref]
                if (key == "p0") != owner:
                    raise ValueError("p0 is reserved for the owner")
            elif owner:
                key = "p0"
        aliases[record.xref] = key
        (people if record.tag == "INDI" else families)[record.xref] = record
    if not people:
        raise ValueError("no individual records found")

    tree = {"people": {}, "families": {}}
    if redirects:
        tree["redirects"] = redirects
    sources = {root.xref: root for root in roots if root.tag == "SOUR" and root.xref and not root.all("RESN")}
    source_refs = sources.keys()
    for ref, node in people.items():
        key = aliases[ref]
        born, died, buried = (event_data(node.first(tag)) for tag in ("BIRT", "DEAT", "BURI"))
        mode = public_mode(node, key, source_refs) if public else node.get("_PUBLIC_MODE") or "DATED"
        death_detail = node.first("DEAT").get("_DATE_DETAIL")
        if death_detail and mode != "MASKED" and (
                not public or death_detail == APPROVED_DATE_DETAILS.get((ref, "DEAT"))):
            died["detail"] = death_detail
        death_recorded = mode != "MASKED" and (
            node.first("DEAT").value.strip().upper() == "Y"
            or bool(died["date"] or died["place"] or buried["date"] or buried["place"])
        )
        if public and mode == "DATED":
            if len(node.all("BURI")) > 1:
                raise ValueError(f"{key}: duplicate burial event")
            for burial in node.all("BURI"):
                vetted_burial_event(burial, key)
            for tag in ("BIRT", "DEAT"):
                if len(node.all(tag)) > 1 or len(node.first(tag).all("DATE")) > 1:
                    raise ValueError(f"{key}: ambiguous public event date")
            # A supplied nonhistorical death date is not waived by an old birth.
            if died["date"]:
                eligible = historical_date(died["date"], HISTORICAL_DEATH) or (
                    VETTED_HISTORICAL_DATES.get(ref) == (born["date"], died["date"])
                )
            else:
                birth_date = born["date"]
                # Conservative, fixed cutoffs for manually reviewed historical records.
                # Approximate four-digit census estimates get a wider margin.
                eligible = historical_date(birth_date, HISTORICAL_BIRTH) or (
                    birth_date.startswith("ABT ")
                    and historical_date(birth_date[4:], HISTORICAL_ESTIMATED_BIRTH)
                )
            if not eligible:
                raise ValueError(f"{key}: public rendering requires a historical birth/death date")
        names = [display_name(n.value) for n in node.all("NAME") if n.value.strip()]
        romanized = list(dict.fromkeys(
            display_name(variant.value)
            for record in node.all("NAME") for variant in record.all("ROMN")
            if variant.value.strip()
        ))
        tree["people"][key] = {
            "name": names[0] if names else "Имя неизвестно",
            "aliases": [name for name in dict.fromkeys(names[1:]) if name != names[0]],
            "maidenNames": [display_name(n.value) for n in node.all("NAME")
                            if n.value and n.get("TYPE") == "maiden"] if mode != "MASKED" else [],
            "romanized": romanized,
            "masked": mode == "MASKED",
            "identityHint": IDENTITY_HINTS.get(node.get("_IDENTITY"), "") if mode != "MASKED" else "",
            "nameEvidence": "hypothesis" if mode != "MASKED" and node.get("_NAME_EVIDENCE") == "HYPOTHESIS" else "",
            # Never infer sex from a name, patronymic or family role.
            "sex": node.get("SEX") if node.get("SEX") in {"F", "M"} else "",
            "birth": born,
            "death": died,
            "burial": buried if mode != "MASKED" else {"date": "", "place": ""},
            "status": field_status(node),
            "asChild": [],
            "asParent": [],
        }
        if mode != "MASKED":
            # Use explicit native GEDCOM surnames (including recorded aliases);
            # never guess a surname from the last word of a display label.
            surnames = []
            for record in node.all("NAME"):
                surname = recorded_surname(record)
                if surname and surname not in surnames:
                    surnames.append(surname)
            if surnames:
                tree["people"][key]["surnames"] = surnames
        if mode == "DATED" and not node.all("RESN"):
            events = military_events(node, sources)
            if events:
                tree["people"][key]["militaryEvents"] = events
        history = REVIEWED_FAMILY_HISTORIES.get(ref)
        if history and mode != "MASKED" and not node.all("RESN") and names and names[0] == history[0]:
            tree["people"][key]["familyHistory"] = {
                "paragraphs": list(history[1]),
                "source": LUKYANOVO_UNIONS_SOURCE,
            }
        # These two mentions are tentative even though maternity is established.
        if (ref == "@I28@" and mode == "NAMEONLY" and not node.all("RESN")
                and names[:1] == ["Евдокия Минеевна Неустроева"]
                and {"@S5531@", "@S5526@", "@S7130@", "@S5470@", "@S5954@"} <= {
                    c.value for c in node.all("SOUR") if c.value in sources and not c.all("RESN")
                }):
            tree["people"][key]["familyHistory"] = {
                "paragraphs": [
                    "Гипотеза. В 1957 году Евдокию Минеевну Неустроеву из Сузунского района "
                    "наградили медалью материнства II степени за пятерых детей. В 1959 году у Евдокии "
                    "из Артамонова было уже шестеро детей. В первом указе село не названо.",
                    "Гипотеза. Под № 314 в списке «Агрофирмы Битки» указана Евдокия Минеевна Неустроева. "
                    "Возраст и родственники не приведены. Дата публикации не доказывает, что Евдокия "
                    "была жива в 2012 году.",
                ],
                "source": "https://archportal.nso.ru/dokumenty-i-fayly/r-1020-op-1-d-852-l-219ob/?tbd=437629",
                "sourceLabel": "ГАНО, Р-1020, оп. 1, д. 852, л. 219 об., п. 91, 26.12.1957",
                "additionalSources": [
                    {"source": "https://archportal.nso.ru/dokumenty-i-fayly/r-1020-op-1-d-1086a-l-32ob/?tbd=400151",
                     "sourceLabel": "ГАНО, Р-1020, оп. 1, д. 1086а, л. 32 об., 14.08.1959"},
                    {"source": "https://poisk.ngonb.ru/flip/nso/suzun/novaya_zhizn/2012/051/17/",
                     "sourceLabel": "«Новая жизнь», 20.12.2012, № 51, с. 17"},
                ],
            }
        # Neither the commission nor the shop reports give a family identifier.
        if (ref == "@I40@" and mode == "GRANDPARENT" and not node.all("RESN")
                and names[:1] == ["Людмила Фёдоровна Масленникова"]
                and {"@S8918@", "@S8919@", "@S8920@", "@S8921@", "@S8928@", "@S8929@",
                     "@S8930@", "@S8931@"} <= {
                    c.value for c in node.all("SOUR") if c.value in sources and not c.all("RESN")
                }):
            tree["people"][key]["familyHistory"] = {
                "paragraphs": [
                    "В 1970 году Людмила Фёдоровна начала работать на Рефтинской ГРЭС. "
                    "Сначала она была электромонтёром СДТУ электроцеха, затем стала инженером. "
                    "Она помогала внедрять на станции микропроцессорную технику связи.",
                    "27 марта 1996 года Людмиле Фёдоровне присвоили почётное звание "
                    "«Заслуженный энергетик Российской Федерации». В указе она названа инженером Рефтинской ГРЭС.",
                    "26 января 1989 года её утвердили в составе избирательной комиссии участка № 125/293. "
                    "В решении Асбестовского горисполкома совпадают полное имя, должность и станция.",
                    "Гипотеза. В июне и сентябре 1989 года газета назвала Л. Ф. Масленникову председателем "
                    "цехкома электроцеха. Совпадают инициалы и цех, но полного имени в этих заметках нет. "
                    "Полное имя стоит проверить в протоколе выборов, намеченных на сентябрь–октябрь 1989 года. "
                    "В ноябре газета уже называет председателем профкома электроцеха Ю. Сухарева.",
                ],
                "source": "https://sukharev-y.ru/?p=22244",
                "sourceLabel": "Юрий Сухарев о Людмиле Фёдоровне, 24 декабря 2025 года",
                "additionalSources": [
                    {"source": "https://yeltsin.ru/uploads/upload/2015/06/12/up-1996_0428.pdf#page=21",
                     "sourceLabel": "Указ № 428, с. 11, л. 148"},
                    {"source": "https://sukharev-y.ru/wp-content/uploads/2014/10/6-89.pdf#page=2",
                     "sourceLabel": "«Огни Рефта», 10 февраля 1989 года, с. 2"},
                    {"source": "https://sukharev-y.ru/wp-content/uploads/2014/10/51-88.pdf#page=1",
                     "sourceLabel": "23 декабря 1988 года, с. 1"},
                    {"source": "https://sukharev-y.ru/wp-content/uploads/2014/10/27-89.pdf#page=1",
                     "sourceLabel": "30 июня 1989 года, с. 1"},
                    {"source": "https://sukharev-y.ru/wp-content/uploads/2014/10/40-89.pdf#page=1",
                     "sourceLabel": "29 сентября 1989 года, с. 1"},
                    {"source": "https://sukharev-y.ru/wp-content/uploads/2014/10/31-89.pdf#page=1",
                     "sourceLabel": "Сроки выборов, 28 июля 1989 года, с. 1"},
                    {"source": "https://sukharev-y.ru/wp-content/uploads/2014/10/47-89.pdf#page=2",
                     "sourceLabel": "Состав участников дискуссии, 24 ноября 1989 года, с. 2"},
                ],
            }
        # The newspaper identifies the winner by initials. Family testimony
        # confirms the position and hobby. Require all four unrestricted sources.
        if (ref == "@I41@" and mode != "MASKED" and not node.all("RESN")
                and names[:1] == ["Валерий Валентинович Масленников"]
                and {"@S8911@", "@S8912@", "@S8916@", "@S8917@"} <= {
                    c.value for c in node.all("SOUR") if c.value in sources and not c.all("RESN")
                }):
            tree["people"][key]["familyHistory"] = {
                "paragraphs": [
                    "Валерий работал начальником смены ЦТАИ Рефтинской ГРЭС и увлекался фотографией. "
                    "В январе 1980 года газета сообщила о его первой премии на фотоконкурсе. Среди работ "
                    "Валерия были «Маленький скрипач», «Наташа», «Опасная ситуация» и серия «Школа».",
                    "В 1982 году на конкурсе «Люблю я рефтинскую землю» Валерий разделил первое место "
                    "с Ю. И. Кадниковым. Жюри отметило чёрно-белые снимки Валерия и цветные снимки Кадникова. "
                    "В заметке Е. Шиляевой стоят инициалы В. В. Семья подтвердила и должность Валерия, "
                    "и его увлечение фотографией.",
                    "Вернувшись из командировки, Валерий устроил фотовыставку «Вьетнам сегодня». "
                    "Её около двух месяцев показывали в зимнем саду Дворца культуры Рефтинского, "
                    "затем во Дворце пионеров Асбеста. В феврале 1986 года Валерий рассказал там ребятам, "
                    "как живут их сверстники во Вьетнаме. В рассказе об этой встрече газета называет "
                    "фотографа из ЦТАИ по имени и отчеству — Валерий Валентинович.",
                ],
                "source": "https://sukharev-y.ru/wp-content/uploads/2014/09/№1-80.pdf#page=2",
                "sourceLabel": "«Энергостроитель», 4 января 1980 года, с. 2",
                "additionalSources": [
                    {"source": REFT_PHOTO_SOURCE, "sourceLabel": "30 декабря 1982 года, с. 2"},
                    {"source": "https://sukharev-y.ru/wp-content/uploads/2014/10/10-86.pdf#page=2",
                     "sourceLabel": "7 марта 1986 года, с. 2"},
                ],
            }
        if death_recorded:
            tree["people"][key]["deathRecorded"] = True
        elif mode != "MASKED" and (ref == OWNER_XREF or ref in GRANDPARENT_XREFS):
            # This display default is not evidence that someone is alive.
            tree["people"][key]["omitDeathPlaceholder"] = True
        if mode == "OWNER" and ref == OWNER_XREF:
            tree["home"] = key

    # Associations are card-to-card research leads, not family memberships or
    # paths traversed by the kinship finder. Project only typed, audited labels.
    private_refs = PRIVATE_FAMILY_XREFS | GRANDPARENT_XREFS | set(APPROVED_ADDITIONAL_BIRTHS) | {OWNER_XREF}
    def eligible(ref):
        return (ref in people and ref not in private_refs and not people[ref].all("RESN")
                and people[ref].get("_PUBLIC_MODE") in {"", "NAMEONLY"})

    for ref, node in people.items():
        for link in node.all("ASSO"):
            if not link.all("_HYPOTHESIS"):  # Ordinary GEDCOM association, not opted in.
                continue
            other = link.value
            if ref == other or not eligible(ref) or not eligible(other):
                raise ValueError("research link requires two distinct eligible historical records")
            kind = association_kind(link, minimized=public and node.get("_PUBLIC_MODE") == "NAMEONLY")
            for src, dst in ((ref, other), (other, ref)):
                links = tree["people"][aliases[src]].setdefault("researchLinks", [])
                entry = {"id": aliases[dst], "kind": kind}
                if kind == "KINSHIP" and all(people[x].get("_PUBLIC_MODE") in {"", "DATED"}
                                             for x in (ref, other)):
                    details = REVIEWED_RESEARCH_LINKS.get(frozenset({ref, other}))
                    if details is not None:
                        entry["details"] = details
                if entry not in links:
                    links.append(entry)

    def people_refs(family, tags):
        found = []
        for child in family.children:
            if child.tag in tags:
                if child.value not in people:
                    raise ValueError(f"unresolved {child.tag} individual pointer")
                person_key = aliases[child.value]
                if person_key not in found:
                    found.append(person_key)
        return found

    # GEDCOM can give a person several child-to-family links, e.g. for
    # adoption or foster care. These non-birth links do not count as additional
    # biological parents and must not be coalesced with another family route.
    distinct_memberships = set()
    household_memberships = {}
    for person_ref, person_node in people.items():
        for link in person_node.all("FAMC"):
            kind = link.get("PEDI").strip().upper()
            if kind in {"OTHER", "FOSTER", "ADOPTED"}:
                household_memberships[person_ref, link.value] = kind.lower()
            if link.get("PEDI").strip().upper() in {"ADOPTED", "FOSTER", "SEALING", "OTHER"}:
                distinct_memberships.add((person_ref, link.value))
        for event in person_node.all("ADOP"):
            distinct_memberships.update((person_ref, link.value) for link in event.all("FAMC"))

    ancestor_links = {}
    biological_parents = {}
    possible_biological_parents = {}
    birth_children = {}
    birth_memberships = {}
    unmarked_children_by_pair = {}
    inferred = {}
    # Do not silently drop or mistake an annotation in the wrong place for
    # evidence. An inferred co-parent is a claim about a particular child.
    pending = [(node, ()) for node in roots]
    while pending:
        node, path = pending.pop()
        if node.tag == "_INFERRED_COPARENT" and path != ("FAM", "CHIL"):
            raise ValueError("_INFERRED_COPARENT must be a child of FAM.CHIL")
        pending.extend((item, path + (node.tag,)) for item in node.children)
    for ref, node in families.items():
        key = aliases[ref]
        if public and node.all("RESN"):
            raise ValueError(f"{key}: restricted family cannot be rendered publicly")
        partners = people_refs(node, {"HUSB", "WIFE", "_PARTNER"})
        children = people_refs(node, {"CHIL"})
        if set(partners).intersection(children):
            raise ValueError(f"{key}: self-parent reference")
        tree["families"][key] = {
            "partners": partners,
            "children": children,
            # HUSB and WIFE identify family roles; neither asserts a marriage.
            # Only expose an event flag, never private MARR notes/dates/places.
            "marriageRecorded": len(partners) == 2 and any(
                event.value.strip().upper() == "Y" or
                (not event.value.strip() and (event.get("DATE") or event.get("PLAC")))
                for event in node.all("MARR")
            ),
            "status": field_status(node),
        }
        birth_children[key] = set()
        child_counts = {}
        for member in node.all("CHIL"):
            child_counts[member.value] = child_counts.get(member.value, 0) + 1
        pair = frozenset(partners)
        for member in node.all("CHIL"):
            marked = member.all("_INFERRED_COPARENT")
            child = aliases[member.value]
            distinct = (member.value, ref) in distinct_memberships
            # A newspaper can identify a household without uniquely identifying
            # one of the children. Do not weaken the spouses or the other children.
            if member.all("_STATUS"):
                if ((member.value, ref) not in household_memberships or child_counts[member.value] != 1
                        or len(member.all("_STATUS")) != 1 or member.get("_STATUS") != "HYPOTHESIS"
                        or member.first("_STATUS").children or not member.get("NOTE").strip()
                        or not any(c.value in sources for c in member.all("SOUR"))):
                    raise ValueError(f"{ref}: expected a sourced household membership hypothesis")
                tree["families"][key].setdefault("hypotheticalHouseholdChildren", []).append(child)
            if marked:
                supported = marked[0].value
                if (len(marked) != 1 or child_counts[member.value] != 1 or distinct or len(pair) != 2 or
                        len(node.all("_STATUS")) != 1 or node.get("_STATUS").strip().upper() != "HYPOTHESIS" or
                        aliases.get(supported) not in pair or marked[0].children):
                    raise ValueError(f"{ref}: _INFERRED_COPARENT requires one named candidate in a two-parent "
                                     "biological HYPOTHESIS family and a unique CHIL record")
                if not any(note.value.strip() or any(
                        part.value.strip() for part in note.children if part.tag in {"CONC", "CONT"})
                        for note in member.all("NOTE")):
                    raise ValueError(f"{ref}: _INFERRED_COPARENT requires a nonempty CHIL.NOTE with the basis")
                if not any(source.value.strip() for source in member.all("SOUR")):
                    raise ValueError(f"{ref}: _INFERRED_COPARENT requires a nonempty CHIL.SOUR citation")
                inferred[(key, child)] = aliases[supported]
            if distinct:
                tree["families"][key]["distinctParentage"] = True
                # Keep these links on the board, outside paths of biological descent.
                kind = household_memberships.get((member.value, ref))
                if kind:
                    family = tree["families"][key]
                    family.setdefault("householdChildren", []).append(child)
                    if kind != "other":
                        family.setdefault("householdRoles", {})[child] = kind
            else:
                if include_ancestors:
                    for part in node.children:
                        role = {"HUSB": -1, "WIFE": 1, "_PARTNER": 0}.get(part.tag)
                        if role is not None:
                            ancestor_links.setdefault(child, []).append({
                                "id": aliases[part.value],
                                "role": role,
                                "status": tree["families"][key]["status"],
                            })
                parent_map = (biological_parents if tree["families"][key]["status"] == "confirmed"
                              else possible_biological_parents)
                parent_map.setdefault(child, set()).update(partners)
                birth_children[key].add(child)
                birth_memberships.setdefault(child, {}).setdefault(key, []).append(member)
                if not marked and len(pair) == 2:
                    unmarked_children_by_pair.setdefault(pair, set()).add(child)
        scopes = node.all("_OTHER_PARENT")
        if scopes:
            scope = scopes[0].value.strip().upper()
            if (len(scopes) != 1 or len(partners) != 1 or not birth_children[key]
                    or scope not in {"UNKNOWN", "DISTINCT_UNION"}):
                raise ValueError(f"{ref}: _OTHER_PARENT must be UNKNOWN or DISTINCT_UNION on a one-parent family")
            tree["families"][key]["otherParentScope"] = scope
        for person in partners:
            tree["people"][person]["asParent"].append(key)
        for person in children:
            tree["people"][person]["asChild"].append(key)

    # Respect person-side links too; conflicting or orphaned links fail closed.
    for ref, node in people.items():
        key = aliases[ref]
        for tag, kind in (("FAMC", "asChild"), ("FAMS", "asParent")):
            for child in node.all(tag):
                if child.value not in families or aliases[child.value] not in tree["people"][key][kind]:
                    raise ValueError(f"{key}: inconsistent {tag} family pointer")
    for person, parents in biological_parents.items():
        if len(parents) > 2:
            raise ValueError(f"{person}: more than two confirmed biological parents")
        alternatives = possible_biological_parents.get(person, set()) - parents
        if len(parents) == 2 and alternatives:
            raise ValueError(f"{person}: another possible biological parent alongside two confirmed parents; "
                             "record the alternative as a research link or qualify the parentage")
        if len(parents) == 1 and len(alternatives) > 1:
            raise ValueError(f"{person}: more than one candidate for the missing biological parent alongside "
                             "a confirmed parent; record competing candidates as research links")

    def claim_sources(members):
        # Competing hypotheses need attributable citations, not a copied
        # family-level note or the same citation repeated on every child.
        return {(" ".join(s.value.split()), " ".join(s.get("PAGE").split()))
                for member in members for s in member.all("SOUR") if s.value.strip()}

    for (fid, child), candidate in inferred.items():
        family = tree["families"][fid]
        pair = frozenset(family["partners"])
        if not (unmarked_children_by_pair.get(pair, set()) - {child}):
            raise ValueError(f"{fid}: inferred co-parent needs another independently recorded biological child "
                             "of the exact pair, without an inference marker")
        confirmed = biological_parents.get(child, set())
        anchor, = pair - {candidate}
        if confirmed and confirmed != {anchor}:
            raise ValueError(f"{fid}: inferred co-parent conflicts with confirmed biological parentage")
        citations = claim_sources(birth_memberships[child][fid])
        for other, members in birth_memberships[child].items():
            if other == fid:
                continue
            alternate = tree["families"][other]
            parents = set(alternate["partners"])
            if parents == pair:
                raise ValueError(f"{fid}: inferred co-parent repeats the same parent pair for this child")
            if not (parents - pair):
                continue
            alternate_sources = claim_sources(members)
            if (confirmed or alternate["status"] != "hypothesis" or
                    not alternate_sources or citations & alternate_sources):
                raise ValueError(f"{fid}: competing inferred co-parents require distinct CHIL.SOUR citations "
                                 "on hypothetical claims and no confirmed biological parent")
    # A solo birth-parent assertion must preserve what its source did not
    # establish. A documented pair does not make all other children theirs.
    paired_parents = {p for fid, f in tree["families"].items() if len(f["partners"]) == 2
                      and birth_children[fid] for p in f["partners"]}
    for ref in families:
        fid = aliases[ref]
        family = tree["families"][fid]
        if len(family["partners"]) != 1 or not birth_children[fid]:
            continue
        parent, = family["partners"]
        for child in birth_children[fid]:
            duplicates = [other for other in tree["people"][child]["asChild"]
                          if other != fid and child in birth_children[other]
                          and parent in tree["families"][other]["partners"]]
            # Retain a confirmed solo parent when an explicitly marked
            # hypothesis supplies the missing co-parent. This exception is
            # directional: a same-confidence duplicate still fails.
            if any(not (family["status"] == "confirmed" and family.get("otherParentScope") == "UNKNOWN"
                        and inferred.get((other, child)) not in {None, parent}) for other in duplicates):
                raise ValueError(f"{ref}: redundant one-parent link for child {child}; "
                                 "keep the parent once and preserve both sources")
        if parent in paired_parents and "otherParentScope" not in family:
            raise ValueError(f"{ref}: one-parent family beside a named coparent pair; "
                             "set _OTHER_PARENT UNKNOWN or DISTINCT_UNION on evidence")
    if public and (owner := tree.get("home")):
        person = tree["people"][owner]
        if person["asParent"] or len(person["asChild"]) != 1:
            raise ValueError(f"{owner}: unexpected public OWNER family link")
        if any(not tree["people"][parent]["masked"]
               for parent in tree["families"][person["asChild"][0]]["partners"]):
            raise ValueError(f"{owner}: public OWNER parents must stay masked")
    attach_display_names(tree, people, families, aliases)
    if include_ancestors:
        tree["ancestorLinks"] = ancestor_links
    return tree


def index_name(value):
    """Names remain searchable without inline uncertainty punctuation."""
    label = " ".join(value.replace("?", "").split())
    return label.replace("( ", "(").replace(" )", ")")


def directory_entry(key, person, *, include_hint=True):
    names = escape(index_name(person.get("displayName", person["name"])), quote=True)
    variants = " · ".join(filter(None, map(index_name, person["romanized"])))
    if variants:
        names += f' <span class="muted" lang="en">({escape(variants, quote=True)})</span>'
    if include_hint and person["identityHint"]:
        hint = escape(person["identityHint"], quote=True)
        names += f' <span class="identity-hint muted">({hint})</span>'
    return f'<li><a href="#{key}">{names}</a></li>'


def render_page(tree, output_path, page, recent=()):
    # JSON goes in a non-executable script block. Escape raw-text terminators,
    # including a literal closing script tag, before embedding it.
    payload = {**tree, "page": page}
    if page not in {"ancestors", "standalone"}:
        payload.pop("ancestorLinks", None)
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).translate(
        str.maketrans({"<": "\\u003c", ">": "\\u003e", "&": "\\u0026", "\u2028": "\\u2028", "\u2029": "\\u2029"})
    )
    template = TEMPLATE.read_text(encoding="utf-8")
    placeholders = ("__GEDCOM_DATA__", "__PUBLIC_NAME_INDEX__", "__ROBOTS__",
                    "__RELATIONSHIP_JS__", "__RELATIONSHIP_CSS__", "__KENSHA_ARTICLE_HREF__",
                    "__ANCESTORS_JS__", "__ANCESTORS_CSS__")
    if any(template.count(placeholder) != 1 for placeholder in placeholders):
        raise ValueError("invalid template placeholder")
    index = ""
    if tree["mode"] == "public" and page != "ancestors":
        items = []
        for key, person in sorted(tree["people"].items(), key=lambda item: item[1]["name"].casefold()):
            if person["masked"]:
                continue
            items.append(directory_entry(key, person))
        if items:
            index = '<nav class="directory" id="name-index" aria-label="Именной указатель"><h2>Именной указатель / Name index</h2><ul>' + "".join(items) + "</ul></nav>"
        if recent:
            latest = "".join(directory_entry(key, tree["people"][key], include_hint=False) for key in recent)
            index = ('<nav class="directory" id="recently-added" aria-label="Недавно добавлены">'
                     '<h2>Недавно добавлены / Recently added</h2><ul>' + latest + '</ul></nav>' + index)
    # Replace placeholders in one pass so values supplied by the GEDCOM
    # cannot themselves be interpreted as template markers.
    article_href = {
        "standalone": "https://pipeknight.github.io/family-tree/kensha/",
        "landing": "kensha/",
    }.get(page, "../kensha/")
    values = dict(zip(placeholders, (encoded, index, "index,follow" if index else "noindex,nofollow",
                                     TEMPLATE.with_name("relationship.js").read_text(encoding="utf-8"),
                                     TEMPLATE.with_name("relationship.css").read_text(encoding="utf-8"),
                                     article_href,
                                     TEMPLATE.with_name("ancestors.js").read_text(encoding="utf-8"),
                                     TEMPLATE.with_name("ancestors.css").read_text(encoding="utf-8"))))
    rendered = re.sub("|".join(map(re.escape, placeholders)), lambda match: values[match[0]], template)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(rendered, encoding="utf-8")


def render(input_path, output_path, public=False, demo=False, site=False):
    bookmark_path = input_path.with_name(f"{input_path.stem}-ids.json")
    bookmarks = json.loads(bookmark_path.read_text(encoding="utf-8")) if public and bookmark_path.is_file() else None
    tree = build_data(parse(input_path.read_text(encoding="utf-8-sig")), public=public,
                      bookmarks=bookmarks, include_ancestors=True)
    tree["mode"] = "demo" if demo else "public" if public else "local"
    recent = []
    if tree["mode"] == "public" and bookmarks:
        recent = recently_added(tree, first_public_appearances(input_path.resolve(), bookmarks["people"]))
    if site:
        if output_path.name != "index.html":
            raise ValueError("--site requires an index.html output")
        for path, page in ((output_path, "landing"), (output_path.parent / "tree/index.html", "tree"),
                           (output_path.parent / "list/index.html", "list"),
                           (output_path.parent / "ancestors/index.html", "ancestors"),
                           (output_path.parent / "relationship/index.html", "relationship")):
            if path.resolve() == input_path.resolve():
                raise ValueError("input and output must be different files")
            render_page(tree, path, page, recent)
    else:
        render_page(tree, output_path, "standalone", recent)
    return len(tree["people"]), len(tree["families"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--public", action="store_true", help="enforce historical, manually approved individuals")
    parser.add_argument("--demo", action="store_true", help="label the synthetic demonstration; also applies public checks")
    parser.add_argument("--site", action="store_true", help="also create tree, list and relationship routes")
    args = parser.parse_args()
    if args.input.resolve() == args.output.resolve():
        parser.error("input and output must be different files")
    try:
        people, families = render(args.input, args.output, public=args.public or args.demo, demo=args.demo, site=args.site)
    except (OSError, ValueError) as error:
        print(f"Render failed: {error}", file=sys.stderr)
        return 1
    print(f"Rendered {people} individuals and {families} family records.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
