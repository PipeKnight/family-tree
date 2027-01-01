#!/usr/bin/env python3
"""Compare family topology in two local, unencrypted UTF-8 GEDCOM files.

Run locally *before* encrypting a new archive; do not give public CI the
private file/key. Input order, names, attributes, evidence notes and ASSO
research leads (which are not family membership) are intentionally irrelevant.
Compare stable GEDCOM xrefs, not public HTML aliases or identifying details.
Exit 0: equal; 1: differences; 2: unreadable/invalid input.
"""
import argparse
from collections import Counter
from dataclasses import dataclass, field
import re
import sys

LINE = re.compile(r"(\d+) (?:(@[^@\s]+@) )?([A-Za-z0-9_]+)(?: (.*))?")
PARTNER_TAGS = {"HUSB", "WIFE", "_PARTNER"}
METRICS = (
    "people", "families", "family_member_roles", "person_family_memberships",
    "pedigree_types", "adoption_links", "family_statuses", "child_statuses", "other_parent_scopes",
    "recorded_marriages", "inferred_coparents",
)


class BadGedcom(ValueError):
    """Invalid or unresolved GEDCOM input. Never print raw input content."""


@dataclass
class Node:
    tag: str
    xref: str | None
    value: str
    children: list = field(default_factory=list)

    def all(self, tag):
        return [item for item in self.children if item.tag == tag]


def records(lines):
    """Yield one top-level record at a time; validate file boundaries and xrefs."""
    stack, ids = [], set()
    started = ended = False
    for line in lines:
        if not line.strip():
            continue
        match = LINE.fullmatch(line.rstrip("\r\n"))
        if not match:
            raise BadGedcom()
        raw_level, xref, tag, value = match.groups()
        level, tag = int(raw_level), tag.upper()
        if xref:
            if xref in ids:
                raise BadGedcom()
            ids.add(xref)
        if level > len(stack) or ended:
            raise BadGedcom()
        if level == 0:
            if stack:
                yield stack[0]
            if (not started) != (tag == "HEAD"):
                raise BadGedcom()
            started, ended = True, tag == "TRLR"
        stack = stack[:level]
        node = Node(tag, xref, (value or "").strip())
        if stack:
            stack[-1].children.append(node)
        stack.append(node)
    if not ended:
        raise BadGedcom()
    yield stack[0]


def family_status(family):
    statuses = family.all("_STATUS")
    if len(statuses) > 1:
        raise BadGedcom()
    value = statuses[0].value.upper() if statuses else ""
    if value in {"HYPOTHESIS", "UNCERTAIN", "DISPUTED"}:
        return "HYPOTHESIS"
    return "CONFIRMED" if value == "CONFIRMED" else "UNVERIFIED"


def snapshot(lines):
    result = {key: Counter() for key in METRICS}
    people_referenced, families_referenced = set(), set()
    for rec in records(lines):
        if rec.tag not in {"INDI", "FAM"}:
            continue
        ref = rec.xref
        if not ref:
            raise BadGedcom()
        if rec.tag == "INDI":
            result["people"][ref] += 1
            for link in rec.children:
                if link.tag in {"FAMC", "FAMS"}:
                    families_referenced.add(link.value)
                    result["person_family_memberships"][ref, link.tag, link.value] += 1
                    if link.tag == "FAMC":
                        for pedi in link.all("PEDI"):
                            result["pedigree_types"][ref, link.value, pedi.value.upper()] += 1
                elif link.tag == "ADOP":
                    for fam in link.all("FAMC"):
                        families_referenced.add(fam.value)
                        # GEDCOM may also indicate which parent(s) adopted.
                        roles = tuple(sorted(x.value.upper() for x in fam.all("ADOP")))
                        result["adoption_links"][ref, fam.value, roles] += 1
            continue
        result["families"][ref] += 1
        result["family_statuses"][ref, family_status(rec)] += 1
        for scope in rec.all("_OTHER_PARENT"):
            result["other_parent_scopes"][ref, scope.value.upper()] += 1
        partners = set()
        for member in rec.children:
            if member.tag not in PARTNER_TAGS and member.tag != "CHIL":
                continue
            people_referenced.add(member.value)
            result["family_member_roles"][ref, member.tag, member.value] += 1
            if member.tag in PARTNER_TAGS:
                partners.add(member.value)
            else:
                if member.all("_STATUS"):
                    result["child_statuses"][ref, member.value, family_status(member)] += 1
                for mark in member.all("_INFERRED_COPARENT"):
                    people_referenced.add(mark.value)
                    result["inferred_coparents"][ref, member.value, mark.value] += 1
        # Same event-presence predicate as the renderer. Compare the public
        # fact that a marriage was recorded, never its place/date.
        if len(partners) == 2 and any(
            x.value.upper() == "Y" or
            (not x.value and any(y.value for y in x.children if y.tag in {"DATE", "PLAC"}))
            for x in rec.all("MARR")
        ):
            result["recorded_marriages"][ref] += 1
    if not people_referenced.issubset(result["people"]) or not families_referenced.issubset(result["families"]):
        raise BadGedcom()
    if not result["people"]:
        raise BadGedcom()
    return result


def main(args=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("public", help="public GEDCOM")
    cli.add_argument("private", help="full plaintext GEDCOM (local only)")
    paths = cli.parse_args(args)
    graphs = []
    for label in ("public", "private"):
        try:
            with open(getattr(paths, label), encoding="utf-8-sig") as src:
                graphs.append(snapshot(src))
        except (OSError, ValueError):
            print(f"Invalid or unreadable {label} GEDCOM; comparison not performed.", file=sys.stderr)
            return 2
    public, private = graphs
    status = 0
    for key in METRICS:
        public_only = sum((public[key] - private[key]).values())
        private_only = sum((private[key] - public[key]).values())
        if public_only or private_only:
            status = 1
            print(f"{key}: public_only={public_only}, private_only={private_only}")
    if not status:
        print(f"Family topology matches: {len(public['people'])} people, {len(public['families'])} families.")
    return status


if __name__ == "__main__":
    sys.exit(main())
