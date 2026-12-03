#!/usr/bin/env python3
"""Render a UTF-8 GEDCOM 5.5.1/7 subset to a standalone HTML file."""
import argparse
from dataclasses import dataclass, field
import json
from pathlib import Path
import re
import sys

LINE = re.compile(r"(\d+) (?:(@[^@\s]+@) )?([A-Za-z0-9_]+)(?: (.*))?")
TEMPLATE = Path(__file__).with_name("tree.html")
HISTORICAL_BIRTH = 1921
HISTORICAL_ESTIMATED_BIRTH = 1918
# Intentionally conservative: a recent death, even when genuine, is not
# needed for this historical-only public prototype.
HISTORICAL_DEATH = 1975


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


def build_data(roots, public=False):
    people = {}
    families = {}
    aliases = {}
    for record in roots:
        if record.tag not in {"INDI", "FAM"}:
            continue
        if not record.xref:
            raise ValueError(f"missing identifier on {record.tag} record")
        # No internal database IDs in the generated snapshot.
        aliases[record.xref] = (
            f"p{len(people) + 1}" if record.tag == "INDI" else f"f{len(families) + 1}"
        )
        (people if record.tag == "INDI" else families)[record.xref] = record
    if not people:
        raise ValueError("no individual records found")

    tree = {"people": {}, "families": {}}
    for ref, node in people.items():
        key = aliases[ref]
        born, died = (event_data(node.first(tag)) for tag in ("BIRT", "DEAT"))
        if public:
            approvals = node.all("_PUBLIC")
            if len(approvals) != 1 or approvals[0].value != "Y":
                raise ValueError(f"{key}: public rendering requires exactly one individual _PUBLIC Y marker")
            if node.all("RESN"):
                raise ValueError(f"{key}: restricted individual cannot be rendered publicly")
            for tag in ("BIRT", "DEAT"):
                if len(node.all(tag)) > 1 or len(node.first(tag).all("DATE")) > 1:
                    raise ValueError(f"{key}: ambiguous public event date")
            # A supplied nonhistorical death date is not waived by an old birth.
            if died["date"]:
                eligible = historical_date(died["date"], HISTORICAL_DEATH)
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
        names = [" ".join(n.value.replace("/", " ").split()) for n in node.all("NAME") if n.value.strip()]
        tree["people"][key] = {
            "name": names[0] if names else "Имя неизвестно",
            "aliases": names[1:],
            "birth": born,
            "death": died,
            "status": field_status(node),
            "asChild": [],
            "asParent": [],
        }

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
            "status": field_status(node),
        }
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
    return tree


def render(input_path, output_path, public=False, demo=False):
    tree = build_data(parse(input_path.read_text(encoding="utf-8-sig")), public=public)
    tree["mode"] = "demo" if demo else "public" if public else "local"
    # JSON goes in a non-executable script block. Escape raw-text terminators,
    # including a literal closing script tag, before embedding it.
    encoded = json.dumps(tree, ensure_ascii=False, separators=(",", ":")).translate(
        str.maketrans({"<": "\\u003c", ">": "\\u003e", "&": "\\u0026", "\u2028": "\\u2028", "\u2029": "\\u2029"})
    )
    template = TEMPLATE.read_text(encoding="utf-8")
    if template.count("__GEDCOM_DATA__") != 1:
        raise ValueError("invalid template placeholder")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(template.replace("__GEDCOM_DATA__", encoded), encoding="utf-8")
    return len(tree["people"]), len(tree["families"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--public", action="store_true", help="enforce historical, manually approved individuals")
    parser.add_argument("--demo", action="store_true", help="label the synthetic demonstration; also applies public checks")
    args = parser.parse_args()
    if args.input.resolve() == args.output.resolve():
        parser.error("input and output must be different files")
    try:
        people, families = render(args.input, args.output, public=args.public or args.demo, demo=args.demo)
    except (OSError, ValueError) as error:
        print(f"Render failed: {error}", file=sys.stderr)
        return 1
    print(f"Rendered {people} individuals and {families} family records.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
