"""Stable connected-component identifiers for the accepted financial trace graph."""

import hashlib
from collections import defaultdict
from collections.abc import Iterable

from mini_mis.domain.models import Link, RecordKey


def group_ids(links: Iterable[Link]) -> dict[RecordKey, str]:
    adjacency = defaultdict(set)
    for link in links:
        adjacency[link.left].add(link.right)
        adjacency[link.right].add(link.left)
    groups, seen = {}, set()
    for key in sorted(adjacency):
        if key in seen:
            continue
        pending, component = [key], set()
        while pending:
            current = pending.pop()
            if current in component:
                continue
            component.add(current)
            pending.extend(adjacency[current] - component)
        fingerprint = "|".join(str(item) for item in sorted(component))
        group_id = "M" + hashlib.sha256(fingerprint.encode()).hexdigest()[:16]
        groups.update({item: group_id for item in component})
        seen.update(component)
    return groups
