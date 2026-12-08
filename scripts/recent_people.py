"""Find new public records from the published tree's Git history."""

import json
from pathlib import Path
import re
import subprocess

PUBLIC_GEDCOM = "data/public.ged"
PUBLIC_IDS = "data/public-ids.json"
INDIVIDUAL = re.compile(r"^0 (@[^@\s]+@) INDI\s*$", re.MULTILINE)


def git(directory, *args):
    return subprocess.run(
        ["git", "-C", str(directory), *args],
        capture_output=True, encoding="utf-8", check=False,
    )


def first_public_appearances(source, current_ids):
    """Return public bookmark IDs in first-publication order, newest first.

    Follow first parents so the batch is dated by its arrival on the published
    branch, not by an earlier date on a feature branch. Read only the public
    data and its bookmark mapping; never read the encrypted or private tree.
    """
    if not current_ids:
        return []
    try:
        info = git(source.parent, "rev-parse", "--show-toplevel", "--is-shallow-repository")
    except FileNotFoundError:
        return []
    if info.returncode:
        return []
    root, shallow = info.stdout.splitlines()
    root = Path(root)
    if shallow == "true" or source.resolve() != root / PUBLIC_GEDCOM:
        return []
    history = git(root, "log", "--first-parent", "--reverse", "--format=%H", "HEAD",
                  "--", PUBLIC_GEDCOM, PUBLIC_IDS)
    if history.returncode:
        raise ValueError("Could not read the public tree's Git history")
    current = set(current_ids.values())
    first_seen = {}
    for batch, commit in enumerate(history.stdout.splitlines()):
        snapshot = git(root, "show", f"{commit}:{PUBLIC_GEDCOM}")
        if snapshot.returncode:
            continue
        bookmarks = git(root, "show", f"{commit}:{PUBLIC_IDS}")
        previous_ids = json.loads(bookmarks.stdout)["people"] if not bookmarks.returncode else {}
        for ref in INDIVIDUAL.findall(snapshot.stdout):
            public_id = previous_ids.get(ref, current_ids.get(ref))
            if public_id in current:
                first_seen.setdefault(public_id, batch)
    # Within one published batch there is no reliable insertion order.
    return sorted(first_seen, key=lambda key: (-first_seen[key], -int(key[1:])))


def recently_added(tree, newest_first, limit=12):
    """Filter to the owner's graph component and the public name-index scope."""
    people, families = tree["people"], tree["families"]
    if tree.get("home") not in people:
        return []
    connected, seen_families, stack = set(), set(), [tree["home"]]
    while stack:
        key = stack.pop()
        if key in connected:
            continue
        connected.add(key)
        for family in people[key]["asChild"] + people[key]["asParent"]:
            if family in seen_families:
                continue
            seen_families.add(family)
            stack.extend(families[family]["partners"] + families[family]["children"])
    return [key for key in newest_first if key in connected and not people[key]["masked"]][:limit]
