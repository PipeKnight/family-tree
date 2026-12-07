#!/usr/bin/env python3
"""Propose missing birth surnames; dry run by default, never overwrite input."""
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
import json
from pathlib import Path
import re

import render
from check_patronymics import confirmed_parent_roles, nonbiological_membership

SURNAME = re.compile(r"[А-ЯЁа-яё]+(?:-[А-ЯЁа-яё]+)*")
NAME = re.compile(r"([^/?*]+?)(?: /([^/?*]*)/)?")
BIRTH = {"birth", "maiden", "nee", "née"}
UNKNOWN = {"неизвестно", "имя неизвестно", "н д", "unknown", "нет данных", "-"}
# Reviewed only for this documented paternal group; not a global alias map.
# GASO, f. 6, op. 1, d. 68, fol. 557, entry 56; see docs/surname-backfill.ru.md.
REVIEWED_PATERNAL_SPELLINGS = {"@I129@": frozenset({"маслеников", "масленников"})}


@dataclass(frozen=True)
class Edit:
    surname: str
    kind: str
    separate: bool


def key(value):
    return value.casefold().replace("ё", "е")


def equivalent_spelling(first, second, reviewed):
    a, b = key(first), key(second)
    return a == b or (a in reviewed and b in reviewed)


def gendered(name, sex):
    result = []
    for part in name.split("-"):
        if len(part) >= 4 and key(part).endswith(("ых", "их", "ко", "ук", "юк")):
            result.append(part)
        elif sex == "F" and re.search(r"(?:ов|ев|ёв|ин|ын)$", part, re.I):
            result.append(part + "а")
        elif sex == "M" and re.search(r"(?:ова|ева|ёва|ина|ына)$", part, re.I):
            result.append(part[:-1])
        elif sex == "F" and re.search(r"[сц]кий$", part, re.I):
            result.append(part[:-2] + "ая")
        elif sex == "M" and re.search(r"[сц]кая$", part, re.I):
            result.append(part[:-2] + "ий")
        else:
            return None
    return "-".join(result)


def name_parts(name):
    match = NAME.fullmatch(name.value.strip())
    if not match:
        return None
    given, surname = (part or "" for part in match.groups())
    if (not given or key(given) in UNKNOWN
            or len(name.all("SURN")) > 1 or len(name.all("GIVN")) > 1
            or name.get("SURN").strip() not in ("", surname)
            or name.get("GIVN").strip() not in ("", given)):
        return None
    return given, surname


def usable(person):
    names = person.all("NAME")
    return (len(person.all("SEX")) == 1 and person.get("SEX") in {"M", "F"}
            and person.get("_PUBLIC_MODE").upper() not in {"MASKED", "OWNER"}
            and person.xref != render.OWNER_XREF
            and not person.all("RESN") and not person.all("ADOP")
            and not any(nonbiological_membership(link) for link in person.all("FAMC"))
            and names and bool(name_parts(names[0]))
            and not any("*" in n.value for n in names))


def evidence(person, cited_only=True):
    if not usable(person) or render.field_status(person) == "hypothesis":
        return []
    names = person.all("NAME")
    sex = person.get("SEX")
    typed = [n for n in names if key(n.get("TYPE")) in BIRTH]
    candidates = typed or (names[:1] if sex == "M" and not names[0].get("TYPE") else [])
    found = []
    for name in candidates:
        if (name.get("_NAME_EVIDENCE") or name.get("_STATUS").upper() in
                {"HYPOTHESIS", "UNCERTAIN", "DISPUTED", "UNVERIFIED"}):
            continue
        if cited_only and not (name.all("SOUR") or person.all("SOUR")
                               or person.first("BIRT").all("SOUR") or person.first("CHR").all("SOUR")):
            continue
        parts = name_parts(name)
        if parts and SURNAME.fullmatch(parts[1]):
            surname = parts[1]
            found.append((surname if sex == "M" else gendered(surname, "M"), surname))
    return found


def editable(person, surname):
    names = person.all("NAME")
    if not usable(person) or render.field_status(person) == "hypothesis" or any(
            n.get("_NAME_EVIDENCE") for n in names):
        return None
    _, current = name_parts(names[0])
    name_type = key(names[0].get("TYPE"))
    if person.get("SEX") == "M":
        if current or name_type not in {"", "birth"} or any(
                not name_parts(n) or name_parts(n)[1] for n in names[1:]):
            return None
        return Edit(surname, "paternal", False)
    limited_names = person.get("_PUBLIC_MODE") in {"NAMEONLY", "GRANDPARENT"}
    if (any(key(n.get("TYPE")) in BIRTH for n in names)
            or (current and not SURNAME.fullmatch(current))
            or name_type not in {"", "married", "aka"} or (limited_names and len(names) >= 2)):
        return None
    kind = "maiden_role" if current and key(current) == key(surname) else "maiden"
    return Edit(surname, kind, bool(current or name_type))


def find_edits(roots):
    people = {node.xref: node for node in roots if node.tag == "INDI"}
    if not people or None in people:
        raise ValueError("Invalid individuals")
    relations = confirmed_parent_roles(roots, people)
    groups = defaultdict(set)
    stats = Counter()
    for child, person in people.items():
        roles = relations[child]
        fathers = {ref for ref, values in roles.items() if "father" in values}
        if len(fathers) > 1 or any("conflicting" in s or {"father", "other"} <= s for s in roles.values()):
            stats["ambiguous_father"] += 1
            continue
        if fathers and usable(person):
            father, = fathers
            if usable(people[father]):
                groups[father].add(child)
    known = {ref: evidence(person) for ref, person in people.items()}
    recorded = {ref: evidence(person, False) for ref, person in people.items()}
    proposals = defaultdict(list)
    for father, children in sorted(groups.items()):
        members = [father, *sorted(children)]
        if not known[father] and any(not name_parts(n) or name_parts(n)[1] for n in people[father].all("NAME")):
            stats["unresolved_father_surname"] += 1
            continue
        source = [base for ref in members for base, _ in known[ref] if base]
        seen = [(base, original) for ref in members for base, original in recorded[ref]]
        if not source:
            stats["no_supported_surname"] += 1
            continue
        base = source[0]
        feminine = gendered(base, "F")
        reviewed = REVIEWED_PATERNAL_SPELLINGS.get(father, ())
        if any((not equivalent_spelling(n, base, reviewed) if n else not feminine or key(original) != key(feminine))
               for n, original in seen):
            stats["conflicting_family_surnames"] += 1
            continue
        for ref in members:
            value = base if people[ref].get("SEX") == "M" else feminine
            if value and reviewed and people[ref].get("SEX") == "F":
                _, existing = name_parts(people[ref].all("NAME")[0])
                existing_base = gendered(existing, "M")
                if existing_base and equivalent_spelling(existing_base, base, reviewed):
                    value = existing
            if not known[ref] and value and (edit := editable(people[ref], value)):
                proposals[ref].append(edit)
    edits = {}
    for ref, changes in sorted(proposals.items()):
        if len({key(edit.surname) for edit in changes}) != 1:
            stats["competing_proposals"] += 1
            continue
        edits[ref] = changes[0]
        stats[changes[0].kind] += 1
    return edits, dict(stats)


def rewrite(text, edits):
    lines = text.splitlines(keepends=True)
    records, start, ref = [], None, None
    for i, line in enumerate(lines):
        if line.startswith("0 "):
            if start is not None:
                records.append((ref, start, i))
            top = render.LINE.fullmatch(line.rstrip("\r\n"))
            ref = top.group(2) if top and top.group(3).upper() == "INDI" else None
            start = i
    if start is not None:
        records.append((ref, start, len(lines)))
    applied = set()
    for ref, start, end in reversed(records):
        if ref not in edits:
            continue
        edit = edits[ref]
        i = next(i for i in range(start + 1, end) if lines[i][:7].upper() == "1 NAME ")
        raw = lines[i].rstrip("\r\n")
        nl = lines[i][len(raw):] or "\n"
        given = name_parts(render.Node("NAME", raw[7:]))[0]
        j = i + 1
        while j < end and not lines[j].startswith("1 "):
            j += 1
        fields = [f"1 NAME {given} /{edit.surname}/"]
        if edit.kind != "paternal":
            fields += ["2 TYPE maiden"]
        if edit.separate:
            fields += [f"2 GIVN {given}"]
        fields += [f"2 SURN {edit.surname}", "2 _NAME_EVIDENCE HYPOTHESIS"]
        if edit.separate:
            lines[j:j] = [field + nl for field in fields]
        else:
            lines[i:j] = [field + nl for field in fields] + [
                line for line in lines[i + 1:j] if line[:7].upper() != "2 SURN "]
        applied.add(ref)
    if applied != edits.keys():
        raise ValueError("Not all proposed names were found")
    return "".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gedcom", type=Path)
    parser.add_argument("--public", action="store_true")
    parser.add_argument("--bookmarks", type=Path)
    parser.add_argument("--details", action="store_true", help="include names and IDs in report")
    parser.add_argument("--output", type=Path, help="write to a new file")
    args = parser.parse_args()
    try:
        raw = args.gedcom.read_bytes()
        bom = b"\xef\xbb\xbf" if raw.startswith(b"\xef\xbb\xbf") else b""
        text = raw.decode("utf-8-sig")
        roots = render.parse(text)
        if args.public:
            path = args.bookmarks or args.gedcom.with_name(args.gedcom.stem + "-ids.json")
            bookmarks = json.loads(path.read_text(encoding="utf-8"))
            render.build_data(roots, public=True, bookmarks=bookmarks)
        edits, stats = find_edits(roots)
        result = rewrite(text, edits)
        final = render.parse(result)
        if args.public:
            render.build_data(final, public=True, bookmarks=bookmarks)
        if args.output:
            with args.output.open("xb") as target:
                target.write(bom + result.encode("utf-8"))
    except (OSError, ValueError, KeyError, TypeError):
        parser.exit(2, "Could not read, validate, or write the GEDCOM safely.\n")
    report = {"proposed": len(edits), **stats}
    if args.details:
        report["edits"] = {ref: edit.__dict__ for ref, edit in edits.items()}
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
