#!/usr/bin/env python3
"""Advisory: review biological parent ages outside 16–42 at childbirth.

Examples (from the repository root):
    python3 scripts/check_parent_ages.py --public data/public.ged
    python3 scripts/check_parent_ages.py --public --json data/public.ged
    python3 scripts/check_parent_ages.py /path/to/private/tree.ged

The default, even with --json, reports only counts. --public also names
findings, but only after the viewer's public privacy checks and bookmark
validation. This tool never changes the GEDCOM or treats an age as proof
for/against a recorded relationship. Unusual age findings exit successfully.
When ages cannot be bounded, a separate estimate may use the stated birth
years (including ABT/CAL/EST). It is not a completed age or a date bound.
"""

import argparse
import calendar
from collections import Counter
from dataclasses import dataclass
from datetime import date, timedelta
import json
from pathlib import Path
import re
import sys

import render


MIN_AGE, MAX_AGE = 16, 42
TREE_URL = "https://pipeknight.github.io/family-tree/tree/#"
EVIDENCE = ("confirmed", "hypothesis", "unverified")
OUTCOMES = ("within_range", "too_young", "too_old", "inconclusive", "unknown")
ESTIMATED_OUTCOMES = ("estimated_too_young", "estimated_too_old")
MONTHS = {name: i for i, name in enumerate(
    "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split(), 1)}
SIMPLE_DATE = re.compile(r"(?:(?:([0-9]{1,2}) )?(" + "|".join(MONTHS) + r") )?([0-9]{1,4})")
GREGORIAN_PREFIX = re.compile(r"^(?:@#DGREGORIAN@|GREGORIAN)\s+")
# The standard covers adopted, foster, sealing and other non-birth PEDI.
# Some exports explicitly identify a step, guardian or social parent. Any
# nonempty PEDI that is not BIRTH should not be assumed biological.
NONBIRTH_ROLES = {"ADOPTED", "ADOPTIVE", "FOSTER", "SEALING", "OTHER", "STEP",
                  "STEPCHILD", "STEP-PARENT", "STEPPARENT", "GUARDIAN", "SOCIAL",
                  "NON-BIOLOGICAL", "NONBIOLOGICAL"}
PARENT_TAGS = {"HUSB", "WIFE", "_PARTNER"}


@dataclass(frozen=True)
class Span:
    earliest: date | None
    latest: date | None


UNKNOWN = Span(None, None)


def simple_date(text):
    text = GREGORIAN_PREFIX.sub("", text)
    m = SIMPLE_DATE.fullmatch(text)
    if m is None:
        return UNKNOWN
    day, month, year = m.groups()
    year = int(year)
    try:
        if day is not None:
            value = date(year, MONTHS[month], int(day))
            return Span(value, value)
        if month is not None:
            number = MONTHS[month]
            return Span(date(year, number, 1), date(year, number, calendar.monthrange(year, number)[1]))
        return Span(date(year, 1, 1), date(year, 12, 31))
    except ValueError:
        return UNKNOWN


def date_span(value):
    """Use GEDCOM date bounds, not assumed precision for ABT, CAL or EST.

    See https://gedcom.io/specifications/FamilySearchGEDCOMv7.html#date. Interpret
    an unmarked date as Gregorian. Unsupported calendars/phrases stay unknown.
    """
    text = " ".join(value.upper().split())
    text = GREGORIAN_PREFIX.sub("", text)
    prefix, _, body = text.partition(" ")
    if prefix in {"ABT", "CAL", "EST", "INT"}:
        return UNKNOWN
    if prefix == "BET" or (prefix == "FROM" and " TO " in body):
        before, sep, after = body.partition(" AND " if prefix == "BET" else " TO ")
        start, end = simple_date(before).earliest, simple_date(after).latest
        return Span(start, end) if sep and start and end and start <= end else UNKNOWN
    if prefix in {"BEF", "AFT", "FROM", "TO"}:
        bound = simple_date(body)
        try:
            if prefix == "BEF" and bound.earliest:
                return Span(None, bound.earliest - timedelta(days=1))
            if prefix == "AFT" and bound.latest:
                return Span(bound.latest + timedelta(days=1), None)
        except OverflowError:
            return UNKNOWN
        if prefix == "FROM":
            return Span(bound.earliest, None)
        if prefix == "TO":
            return Span(None, bound.latest)
        return UNKNOWN
    return simple_date(text)


def birth_dates(person):
    return [d.value for event in person.all("BIRT") for d in event.all("DATE") if d.value.strip()]


def birth_span(person):
    # Distinct candidate birth dates widen the bounds; never silently pick the
    # first of conflicting entries or substitute a baptism or death date.
    dates = [date_span(value) for value in birth_dates(person)]
    if not dates:
        return UNKNOWN
    earliest = min(d.earliest for d in dates) if all(d.earliest for d in dates) else None
    latest = max(d.latest for d in dates) if all(d.latest for d in dates) else None
    return Span(earliest, latest)


def stated_birth_year(person):
    """Return one consistent stated Gregorian year, never an inferred bound."""
    years = set()
    for raw in birth_dates(person):
        value = GREGORIAN_PREFIX.sub("", " ".join(raw.upper().split()))
        prefix, _, body = value.partition(" ")
        if prefix in {"ABT", "CAL", "EST"}:
            value = body
        # simple_date rejects a date range/period, invalid calendar date,
        # interpreted phrase, or an explicitly unsupported calendar.
        bound = simple_date(value)
        if bound.earliest is None:
            return None
        years.add(bound.earliest.year)
    return next(iter(years)) if len(years) == 1 else None


def completed_years(born, at, *, upper=False):
    # On a non-leap Feb 28, the date boundary for a Feb 29 birthday can
    # be treated differently across sources. Keep both readings possible.
    if ((born.month, born.day) == (2, 29) and (at.month, at.day) == (2, 28)
            and not calendar.isleap(at.year) and upper):
        return at.year - born.year
    return at.year - born.year - ((at.month, at.day) < (born.month, born.day))


def assess(parent, child):
    low = (completed_years(parent.latest, child.earliest)
           if parent.latest is not None and child.earliest is not None else None)
    high = (completed_years(parent.earliest, child.latest, upper=True)
            if parent.earliest is not None and child.latest is not None else None)
    if high is not None and high < MIN_AGE:
        return "too_young", low, high
    if low is not None and low > MAX_AGE:
        return "too_old", low, high
    if low is None and high is None:
        return "unknown", low, high
    if low is not None and high is not None and MIN_AGE <= low <= high <= MAX_AGE:
        return "within_range", low, high
    return "inconclusive", low, high


def roles(node):
    return {entry.value.strip().upper() for tag in ("_ROLE", "_PARENTAGE")
            for entry in node.all(tag) if entry.value.strip()}


def parent_claims(roots):
    people = {r.xref: r for r in roots if r.tag == "INDI"}
    claims = {}
    nonbirth_memberships = set()
    for child, person in people.items():
        for link in person.all("FAMC"):
            pedigree = {entry.value.strip().upper() for entry in link.all("PEDI") if entry.value.strip()}
            if pedigree - {"BIRTH"} or roles(link) & NONBIRTH_ROLES:
                nonbirth_memberships.add((child, link.value))
        for adoption in person.all("ADOP"):
            nonbirth_memberships.update((child, link.value) for link in adoption.all("FAMC"))
    skipped_nonbirth = set()
    for family in (r for r in roots if r.tag == "FAM"):
        extra_role = bool(roles(family) & NONBIRTH_ROLES)
        for membership in family.all("CHIL"):
            child = membership.value
            pedigree = {entry.value.strip().upper() for entry in membership.all("PEDI") if entry.value.strip()}
            nonbirth = ((child, family.xref) in nonbirth_memberships or bool(pedigree - {"BIRTH"})
                        or extra_role or roles(membership) & NONBIRTH_ROLES)
            for link in (n for n in family.children if n.tag in PARENT_TAGS):
                parent = link.value
                if child not in people or parent not in people or parent == child:
                    raise ValueError("bad parent or child reference")
                if nonbirth or roles(link) & NONBIRTH_ROLES:
                    skipped_nonbirth.add((family.xref, parent, child))
                    continue
                evidence = render.field_status(family)
                if membership.get("_STATUS"):
                    child_evidence = render.field_status(membership)
                    if child_evidence == "hypothesis":
                        evidence = "hypothesis"
                    elif evidence == "confirmed" and child_evidence == "unverified":
                        evidence = child_evidence
                if any(marker.value == parent for marker in membership.all("_INFERRED_COPARENT")):
                    evidence = "hypothesis"
                # Count a parent→child link once at its strongest existing
                # evidence level, even when supported by multiple FAM records.
                key = (parent, child)
                if key not in claims or EVIDENCE.index(evidence) < EVIDENCE.index(claims[key]):
                    claims[key] = evidence
    return people, claims, len(skipped_nonbirth)


def audit(roots, bookmarks=None, include_inconclusive=False):
    public = render.build_data(roots, public=True, bookmarks=bookmarks) if bookmarks is not None else None
    people, claims, excluded = parent_claims(roots)
    spans = {key: birth_span(person) for key, person in people.items()}
    years = {key: stated_birth_year(person) for key, person in people.items()}
    counts = {confidence: dict.fromkeys(OUTCOMES, 0) for confidence in EVIDENCE}
    estimates = {confidence: dict.fromkeys(ESTIMATED_OUTCOMES, 0) for confidence in EVIDENCE}
    report = {"schema_version": 2, "minimum_age": MIN_AGE, "maximum_age": MAX_AGE,
              "audited_links": len(claims), "excluded_nonbiological_assertions": excluded,
              "counts": counts, "estimated_counts": estimates}
    if public is not None:
        report["findings"] = []
    for (parent, child), evidence in claims.items():
        outcome, low, high = assess(spans[parent], spans[child])
        counts[evidence][outcome] += 1
        nominal = None
        if outcome in {"unknown", "inconclusive"} and years[parent] is not None and years[child] is not None:
            delta = years[child] - years[parent]
            if not MIN_AGE <= delta <= MAX_AGE:
                outcome = "estimated_too_young" if delta < MIN_AGE else "estimated_too_old"
                estimates[evidence][outcome] += 1
                nominal = delta
        if public is None or outcome in {"within_range", "unknown"}:
            continue
        if outcome == "inconclusive" and not include_inconclusive:
            continue
        ids = bookmarks["people"]
        row = dict(evidence=evidence, outcome=outcome, age_min=low, age_max=high, **{
            role: {"id": ids[key], "name": public["people"][ids[key]]["name"], "url": TREE_URL + ids[key]}
            for role, key in (("parent", parent), ("child", child))})
        if nominal is not None:
            row["nominal_age"] = nominal
        report["findings"].append(row)
    if public is not None:
        report["findings"].sort(key=lambda row: (
            EVIDENCE.index(row["evidence"]), int(row["parent"]["id"][1:]), int(row["child"]["id"][1:])))
    return report


def textual_summary(report):
    print(f"Biological parent–child links audited: {report['audited_links']}; "
          f"explicitly non-biological assertions excluded: {report['excluded_nonbiological_assertions']}.")
    print(f"Advisory bounds: {MIN_AGE}–{MAX_AGE} completed years inclusive.")
    for evidence, counts in report["counts"].items():
        print(f"{evidence}: " + ", ".join(f"{outcome}={tally}" for outcome, tally in counts.items()))
    print("Additional review leads by stated year difference (no added date precision; already in unknown/inconclusive counts):")
    for evidence, counts in report["estimated_counts"].items():
        print(f"{evidence}: " + ", ".join(f"{outcome}={tally}" for outcome, tally in counts.items()))
    for row in report.get("findings", []):
        low, high = row["age_min"], row["age_max"]
        if "nominal_age" in row:
            age = f"stated year difference {row['nominal_age']} (estimate only)"
        elif low is None:
            age = f"age at most {high}"
        elif high is None:
            age = f"age at least {low}"
        else:
            age = f"age {low}" if low == high else f"age {low}–{high}"
        print(f"{row['evidence']} {row['outcome']}: {row['parent']['name']} ({row['parent']['url']}) → "
              f"{row['child']['name']} ({row['child']['url']}), {age}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("gedcom", type=Path)
    parser.add_argument("--json", action="store_true", help="emit a machine-readable report")
    parser.add_argument("--public", action="store_true", help="include findings and stable URLs from a validated public tree")
    parser.add_argument("--include-inconclusive", action="store_true", help="also list public findings that cross an age bound or have a single bound")
    args = parser.parse_args(argv)
    if args.include_inconclusive and not args.public:
        parser.error("--include-inconclusive requires --public")
    try:
        roots = render.parse(args.gedcom.read_text(encoding="utf-8-sig"))
        bookmarks = None
        if args.public:
            bookmarks = json.loads(args.gedcom.with_name(args.gedcom.stem + "-ids.json").read_text(encoding="utf-8"))
            if not isinstance(bookmarks, dict):
                raise ValueError("invalid bookmarks")
        report = audit(roots, bookmarks, args.include_inconclusive)
    except (OSError, ValueError, UnicodeError, KeyError) as error:
        # Do not expose private paths, records or content through an error.
        print(f"Age audit could not read or validate the input ({type(error).__name__}).", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, ensure_ascii=False))
    else:
        textual_summary(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
