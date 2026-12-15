"""Enforce independent allocation capacities for the two reconciliation stages."""

from collections import defaultdict
from collections.abc import Mapping

from mini_mis.domain.errors import InvariantError
from mini_mis.domain.models import Dataset, Link, MatchType, RecordKey, Source, Transaction


class AllocationLedger:
    """Accepted edges consume cash; a trace to bank never consumes invoice-stage capacity."""

    def __init__(self, dataset: Dataset, cash_targets: Mapping[RecordKey, int]) -> None:
        self.links: list[Link] = []
        self._records = {transaction.key: transaction for transaction in dataset.transactions}
        self._amounts = {
            transaction.key: transaction.amount_paise for transaction in dataset.transactions
        }
        self._targets = cash_targets
        self._consumed: dict[tuple[str, RecordKey], int] = defaultdict(int)
        self._pairs: set[tuple[RecordKey, RecordKey]] = set()

    def remaining(self, stage: str, transaction: Transaction) -> int:
        capacity = self._targets.get(transaction.key, transaction.amount_paise)
        return capacity - self._consumed[stage, transaction.key]

    def accept(self, stage: str, proposals: list[Link]) -> None:
        """Validate the entire group before adding any of its allocations."""
        additions = defaultdict(int)
        proposed_pairs = set()
        for link in proposals:
            allowed_pair = (
                (Source.SAP, Source.TALLY) if stage == "invoice" else (Source.TALLY, Source.BANK)
            )
            if (
                stage not in ("invoice", "bank")
                or (link.left.source, link.right.source) != allowed_pair
            ):
                raise InvariantError("Allocation has an unsupported stage or source pair")
            if link.left not in self._records or link.right not in self._records:
                raise InvariantError("Allocation refers to an unknown source record")
            if self._records[link.left].direction != self._records[link.right].direction:
                raise InvariantError("Linked cash directions contradict one another")
            if not 0 <= link.confidence <= 1_000_000:
                raise InvariantError("Confidence lies outside the accepted bounds")
            pair = (link.left, link.right)
            if pair in self._pairs or pair in proposed_pairs:
                raise InvariantError(f"Duplicate reconciliation edge: {pair}")
            if link.match_type is MatchType.REVIEW:
                raise InvariantError("Review candidates cannot consume allocation capacity")
            if min(link.left_cash_paise, link.right_cash_paise) <= 0:
                raise InvariantError("Accepted allocations must be positive")
            proposed_pairs.add(pair)
            additions[stage, link.left] += link.left_cash_paise
            additions[stage, link.right] += link.right_cash_paise
        for key, amount in additions.items():
            record_key = key[1]
            capacity = self._targets.get(record_key, self._amounts[record_key])
            if self._consumed[key] + amount > capacity:
                raise InvariantError(f"Allocation exceeds capacity: {record_key}")
        self._pairs.update(proposed_pairs)
        self.links.extend(proposals)
        for key, amount in additions.items():
            self._consumed[key] += amount
