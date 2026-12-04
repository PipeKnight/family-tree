#!/usr/bin/env python3
"""Find research leads for a missing second biological parent, not proofs.

    python3 scripts/check_missing_coparents.py data/public.ged --public
    python3 scripts/check_missing_coparents.py /local/full.ged --json

The default gives aggregate counts only. --public adds links using the
adjacent public bookmark table and only after the viewer's privacy checks.
This audit never edits the GEDCOM. Findings are advisory, not failures:
marriage or parentage of a different child does not identify this child's
other parent. Several unions, stepchildren and different dates are possible.
"""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys

import render

PARTNER_TAGS = {"HUSB", "WIFE", "_PARTNER"}
NONBIOLOGICAL_ROLES = {
    "ADOPTED", "ADOPTIVE", "FOSTER", "SEALING", "OTHER", "STEP", "STEPCHILD",
    "STEP-PARENT", "STEPPARENT", "GUARDIAN", "SOCIAL", "NON-BIOLOGICAL", "NONBIOLOGICAL",
}
TREE_URL = "https://pipeknight.github.io/family-tree/tree/#"


def nonbiological(node):
    pedigrees = {entry.value.strip().upper() for entry in node.all("PEDI") if entry.value.strip()}
    roles = {entry.value.strip().upper() for tag in ("_ROLE", "_PARENTAGE") for entry in node.all(tag)}
    return bool(pedigrees - {"BIRTH"} or roles & NONBIOLOGICAL_ROLES)


def documented_marriage(family):
    # A marriage event with an explicit tentative status does not qualify.
    # HUSB/WIFE, family membership, NOTE, or unsigned co-residence alone do not count.
    return render.field_status(family) == "confirmed" and any(
        (not event.get("_STATUS").strip() or render.field_status(event) == "confirmed") and
        (event.value.strip().upper() == "Y" or
         (not event.value.strip() and (event.get("DATE").strip() or event.get("PLAC").strip())))
        for event in family.all("MARR")
    )


def collect_leads(roots):
    people = {rec.xref: rec for rec in roots if rec.tag == "INDI"}
    families = {rec.xref: rec for rec in roots if rec.tag == "FAM"}
    if not people or None in people or None in families:
        raise ValueError("invalid GEDCOM inventory")

    nonbirth = set()
    for person, record in people.items():
        for link in record.all("FAMC"):
            if link.value not in families:
                raise ValueError("unresolved FAMC")
            if nonbiological(link):
                nonbirth.add((person, link.value))
        for event in record.all("ADOP"):
            for link in event.all("FAMC"):
                if link.value not in families:
                    raise ValueError("unresolved adoption FAMC")
                nonbirth.add((person, link.value))

    confirmed, recorded = defaultdict(set), defaultdict(set)
    distinct_union = set()
    witnesses = defaultdict(lambda: defaultdict(set))

    def add_witness(pair, reason):
        left, right = sorted(pair)
        witnesses[left][right].add(reason)
        witnesses[right][left].add(reason)

    for fid, family in families.items():
        partners = {link.value for link in family.children if link.tag in PARTNER_TAGS}
        bio_partners = {link.value for link in family.children
                        if link.tag in PARTNER_TAGS and not nonbiological(link)}
        if not partners <= people.keys():
            raise ValueError("unresolved family partner")
        if len(partners) == 2 and documented_marriage(family):
            add_witness(partners, "documented_marriage")
        family_confirmed = render.field_status(family) == "confirmed"
        for membership in family.all("CHIL"):
            child = membership.value
            if child not in people or child in partners:
                raise ValueError("unresolved or cyclic family child")
            if ((child, fid) in nonbirth or nonbiological(family) or nonbiological(membership)):
                continue
            recorded[child].update(bio_partners)
            membership_confirmed = (not membership.get("_STATUS").strip()
                                    or render.field_status(membership) == "confirmed")
            if not (family_confirmed and membership_confirmed):
                continue
            inferred = {tag.value for tag in membership.all("_INFERRED_COPARENT")}
            known = bio_partners - inferred
            if not inferred <= bio_partners:
                raise ValueError("unresolved inferred parent")
            confirmed[child].update(known)
            if known and "DISTINCT_UNION" in {
                family.get("_OTHER_PARENT").strip().upper(),
                membership.get("_OTHER_PARENT").strip().upper(),
            }:
                distinct_union.add(child)

    # Joint biological parentage of an independently recorded child counts as
    # a lead even when the corresponding confirmed assertions are in separate
    # records. This does not require or imply a documented marriage.
    for parents in confirmed.values():
        if len(parents) == 2:
            add_witness(parents, "other_confirmed_child")

    leads = []
    for child, known in sorted(confirmed.items()):
        if child in distinct_union or len(known) != 1:
            continue
        parent, = known
        existing = recorded[child] - known
        for candidate, reasons in sorted(witnesses[parent].items()):
            if candidate == child:
                continue
            leads.append({
                "child": child,
                "known_parent": parent,
                "candidate": candidate,
                "status": "already_candidate" if candidate in existing else "unexplored",
                "other_candidate_already_in_tree": bool(existing - {candidate}),
                "reasons": sorted(reasons),
            })
    return leads


def audit(roots, bookmarks=None):
    if bookmarks is not None:
        render.build_data(roots, public=True, bookmarks=bookmarks)
    leads = collect_leads(roots)
    report = {
        "children_with_leads": len({lead["child"] for lead in leads}),
        "already_candidate": sum(lead["status"] == "already_candidate" for lead in leads),
        "unexplored": sum(lead["status"] == "unexplored" for lead in leads),
    }
    if bookmarks is not None:
        stable = bookmarks["people"]
        # Never output names, dates, source text or internal GEDCOM xrefs.
        report["leads"] = [
            {key: TREE_URL + stable[value] if key in {"child", "known_parent", "candidate"} else value
             for key, value in lead.items()}
            for lead in leads
        ]
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("gedcom", type=Path)
    parser.add_argument("--public", action="store_true", help="include stable links from a validated public tree")
    parser.add_argument("--json", action="store_true", help="write JSON instead of a text report")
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
        print("Co-parent audit could not read or validate the input.", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report))
    else:
        print(f"Advisory: {report['children_with_leads']} children with research leads.")
        print(f"Candidate already recorded: {report['already_candidate']}; "
              f"unexplored candidate leads: {report['unexplored']}.")
        print("A marriage or another child does not prove that the candidate is this child's parent.")
        for row in report.get("leads", []):
            suffix = "; another candidate already recorded" if row["other_candidate_already_in_tree"] else ""
            print(f"{row['status']}: child {row['child']}, known parent {row['known_parent']}, "
                  f"candidate {row['candidate']} ({', '.join(row['reasons'])}{suffix})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
