"""Bounded subset matching. Multiple solutions deliberately produce no accepted choice."""

from collections.abc import Callable
from itertools import combinations


def unique_subset[T](
    candidates: list[T],
    target: int,
    amount: Callable[[T], int],
    *,
    max_items: int = 4,
    max_candidates: int = 14,
) -> tuple[T, ...] | None:
    """Find exactly one conserving subset; do not choose by incidental iteration order."""
    if len(candidates) > max_candidates:
        return None
    solution = None
    for size in range(1, min(max_items, len(candidates)) + 1):
        for group in combinations(candidates, size):
            if sum(amount(item) for item in group) == target:
                if solution is not None:
                    return None
                solution = group
    return solution
