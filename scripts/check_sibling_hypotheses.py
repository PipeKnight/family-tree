#!/usr/bin/env python3
"""Report tentative sibling evidence through a named common biological parent.

Checks pairs, not transitive closure. The default prints aggregate counts only.
Use --public for stable card links from a renderer-validated public snapshot.
"""
import argparse
from collections import defaultdict
from itertools import combinations
import json
from pathlib import Path
import sys

import render
from check_parent_ages import parent_claims, TREE_URL


def collect(roots):
    people, claims, _ = parent_claims(roots)
    children = defaultdict(dict)
    for (parent, child), evidence in claims.items():
        children[parent][child] = evidence
    pairs = defaultdict(list)
    for parent, links in children.items():
        for left, right in combinations(sorted(links), 2):
            pairs[left, right].append((parent, links[left], links[right]))
    return [
        (left, right, parent, "father" if people[parent].get("SEX") == "M"
         else "mother" if people[parent].get("SEX") == "F" else "parent")
        for (left, right), shared in sorted(pairs.items())
        if not any(a == b == "confirmed" for _, a, b in shared)
        for parent, _, _ in sorted(shared)
    ]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gedcom", type=Path)
    parser.add_argument("--public", action="store_true")
    args = parser.parse_args(argv)
    try:
        roots = render.parse(args.gedcom.read_text(encoding="utf-8-sig"))
        ids = None
        if args.public:
            bookmarks = json.loads(args.gedcom.with_name(args.gedcom.stem+"-ids.json").read_text(encoding="utf-8"))
            render.build_data(roots, public=True, bookmarks=bookmarks)
            ids = bookmarks["people"]
        leads = collect(roots)
    except (OSError, ValueError, KeyError, TypeError):
        print("Sibling audit could not read or validate the input.", file=sys.stderr)
        return 2
    print(f"Advisory: {len({(left, right) for left, right, _, _ in leads})} "
          "possible sibling pairs through a named common parent.")
    if ids is not None:
        for left, right, parent, side in leads:
            print(f"hypothesis: {TREE_URL+ids[left]} ↔ {TREE_URL+ids[right]} "
                  f"(possible shared {side}: {TREE_URL+ids[parent]})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
