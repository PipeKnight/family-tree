"""Generate the plain-text public name index from GEDCOM 5.5.1."""
from pathlib import Path
import sys

from render import build_data, parse


def names_index(path):
    records = parse(Path(path).read_text(encoding="utf-8-sig"))
    build_data(records, public=True)
    names = set()
    for person in records:
        if person.tag != "INDI" or person.get("_PUBLIC_MODE") == "MASKED":
            continue
        for name in person.all("NAME"):
            given, sep, rest = name.value.partition("/")
            surname = rest.partition("/")[0].strip() if sep else ""
            cyrillic = " ".join(name.value.replace("/", " ").split())
            latin = " ".join(name.first("ROMN").value.replace("/", " ").split())
            reverse = f"{surname} {given.strip()}" if surname and len(given.split()) > 1 else ""
            if cyrillic:
                names.add((cyrillic, latin, reverse))
    lines = [
        "# Public name index / Именной указатель",
        "",
        "[Interactive tree / Древо](https://pipeknight.github.io/family-tree/)",
        "",
        "Names are shown as recorded. Appearance here does not establish a relationship.",
        "",
        "Имена приведены по источникам. Наличие имени в списке не подтверждает родство.",
        "",
        "| Русское имя | Latin transliteration | Фамилия, имя, отчество |",
        "| --- | --- | --- |",
    ]
    for row in sorted(names, key=lambda row: (tuple(cell.casefold() for cell in row), row)):
        lines.append("| " + " | ".join(x.replace("|", r"\|") for x in row) + " |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python3 scripts/name_index.py path/to/public.ged")
    print(names_index(sys.argv[1]), end="")
