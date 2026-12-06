#!/usr/bin/env python3
"""Audit missing patronymics where a named biological father is confirmed.

    python3 scripts/check_patronymics.py --public data/public.ged
    python3 scripts/check_patronymics.py --json /local/full.ged
    python3 scripts/check_patronymics.py --strict --public data/public.ged

Counts only by default; --public lists stable card URLs after public rendering
checks. Reports advisory gaps, not naming errors. Never constructs a name or
changes the GEDCOM. People without recorded given names are counted separately.
Exit 2 on invalid input; --strict exits 1 on missing patronymics for people
with recorded given names.
"""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import sys

import render
from check_parent_ages import NONBIRTH_ROLES, PARENT_TAGS, roles


TREE_URL = "https://pipeknight.github.io/family-tree/tree/#"
MASKED_COMPONENT = re.compile(render.MASK_PART)
# Recognize existing Russian forms; do not generate or verify a spelling.
# Possessive forms such as Фёдоров or Савина occur in the originals.
PATRONYMIC = re.compile(
    r"[а-яё][а-яё-]*(?:ич|овна|евна|ёвна|ична|инична|ов|ев|ёв|ин|ын|ова|ева|ёва|ина|ына)",
    re.IGNORECASE,
)
NON_CYRILLIC_PATRONYMIC_MARKERS = {"оглы", "кызы", "улы", "уулу", "кызы́"}
UNKNOWN = {"", "?", "-", "—", "неизвестно", "имя неизвестно", "unknown", "н/д", "n/a", "не указано"}
KINSHIP_COUNTS = ("recorded", "masked", "missing", "unnamed_person", "ambiguous_father",
                   "unnamed_father", "unconfirmed_father")


def given_parts(record):
    for name in record.all("NAME"):
        # GEDCOM puts the surname between slashes. It is not a patronymic,
        # even if masked or if its ending looks like a possessive patronymic.
        raw = name.value.split("/", 1)[0].strip()
        structured = name.get("GIVN").strip()
        for value in dict.fromkeys((raw, structured)):
            if value.casefold() not in UNKNOWN:
                yield value.split()


def patronymic_state(record):
    masked = False
    for parts in given_parts(record):
        remainder = [part.strip("?.,()") for part in parts[1:]]
        if any(PATRONYMIC.fullmatch(part) for part in remainder):
            return "recorded"
        if any(part.casefold() in NON_CYRILLIC_PATRONYMIC_MARKERS for part in remainder[1:]):
            return "recorded"
        masked |= any(MASKED_COMPONENT.fullmatch(part) for part in remainder)
    return "masked" if masked else "missing"


def nonbiological_membership(node):
    pedigrees = {tag.value.strip().upper() for tag in node.all("PEDI") if tag.value.strip()}
    return bool(pedigrees - {"BIRTH"} or roles(node) & NONBIRTH_ROLES)


def father_role(link, parent):
    sex = parent.get("SEX").strip().upper()
    if link.tag == "HUSB":
        return "conflicting" if sex == "F" else "father"
    if link.tag == "WIFE":
        return "conflicting" if sex == "M" else "other"
    return {"M": "father", "F": "other"}.get(sex, "unknown")


def confirmed_parent_roles(roots, people):
    nonbirth = set()
    for ref, person in people.items():
        nonbirth.update((ref, link.value) for link in person.all("FAMC") if nonbiological_membership(link))
        for adoption in person.all("ADOP"):
            nonbirth.update((ref, link.value) for link in adoption.all("FAMC"))

    biological = defaultdict(lambda: defaultdict(set))
    for family in (node for node in roots if node.tag == "FAM"):
        if not family.xref:
            raise ValueError("unidentified family")
        partners = [node for node in family.children if node.tag in PARENT_TAGS]
        children = family.all("CHIL")
        if any(link.value not in people for link in (*partners, *children)):
            raise ValueError("unresolved family member")
        if render.field_status(family) != "confirmed" or nonbiological_membership(family):
            continue
        for child in children:
            if ((child.value, family.xref) in nonbirth or nonbiological_membership(child)
                    or (child.get("_STATUS").strip() and render.field_status(child) != "confirmed")):
                continue
            inferred = {marker.value for marker in child.all("_INFERRED_COPARENT")}
            for link in partners:
                if link.value == child.value:
                    raise ValueError("self-parent reference")
                if (link.value in inferred or nonbiological_membership(link)
                        or (link.get("_STATUS").strip() and render.field_status(link) != "confirmed")):
                    continue
                biological[child.value][link.value].add(father_role(link, people[link.value]))
    return biological


def audit(roots, bookmarks=None):
    if bookmarks is not None:
        render.build_data(roots, public=True, bookmarks=bookmarks)
    people = {record.xref: record for record in roots if record.tag == "INDI"}
    if not people or None in people:
        raise ValueError("invalid people")
    parent_roles = confirmed_parent_roles(roots, people)
    report = dict.fromkeys(KINSHIP_COUNTS, 0)
    missing = []
    for child, person in people.items():
        candidates = set()
        conflict = False
        for parent, status in parent_roles[child].items():
            if "father" in status:
                candidates.add(parent)
            if "conflicting" in status or {"father", "other"} <= status:
                conflict = True
        if conflict or len(candidates) > 1:
            report["ambiguous_father"] += 1
        elif not candidates:
            report["unconfirmed_father"] += 1
        else:
            father, = candidates
            if not any(given_parts(people[father])):
                report["unnamed_father"] += 1
                continue
            # Public redaction can intentionally omit the entire patronymic.
            # Audit its actual presence only on the unredacted input.
            state = ("masked" if bookmarks is not None and person.get("_PUBLIC_MODE") == "MASKED"
                     else patronymic_state(person))
            if state == "missing" and not any(given_parts(person)):
                report["unnamed_person"] += 1
                continue
            report[state] += 1
            if state == "missing":
                missing.append((child, father))
    if bookmarks is not None:
        stable = bookmarks["people"]
        # These are already public tree links, not internal identifiers.
        report["findings"] = [
            {"person": TREE_URL + stable[child], "confirmed_father": TREE_URL + stable[father]}
            for child, father in sorted(missing)
        ]
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("gedcom", type=Path)
    parser.add_argument("--public", action="store_true", help="include link-only findings from a validated public tree")
    parser.add_argument("--json", action="store_true", help="write JSON instead of text")
    parser.add_argument("--strict", action="store_true", help="return 1 if any gaps are found")
    args = parser.parse_args(argv)
    try:
        roots = render.parse(args.gedcom.read_text(encoding="utf-8-sig"))
        bookmarks = None
        if args.public:
            path = args.gedcom.with_name(args.gedcom.stem + "-ids.json")
            bookmarks = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(bookmarks, dict):
                raise ValueError("invalid bookmarks")
        report = audit(roots, bookmarks)
    except (OSError, ValueError, KeyError, TypeError):
        print("Patronymic audit could not read or validate the input.", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report))
    else:
        print("Patronymics, where a named biological father is confirmed: " +
              ", ".join(f"{key}={report[key]}" for key in ("recorded", "masked", "missing")))
        print("Other people: " + ", ".join(f"{key}={report[key]}" for key in
                                        ("unnamed_person", "ambiguous_father", "unnamed_father", "unconfirmed_father")))
        for finding in report.get("findings", []):
            print(f"Review patronymic: {finding['person']} (confirmed father: {finding['confirmed_father']})")
    return int(args.strict and report["missing"] > 0)


if __name__ == "__main__":
    sys.exit(main())
