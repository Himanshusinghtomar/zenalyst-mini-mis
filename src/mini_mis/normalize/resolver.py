"""Resolve source identities conservatively against the SAP-derived party master."""

import math
import re
from collections import Counter, defaultdict
from difflib import SequenceMatcher

from mini_mis.domain.models import Dataset, Invoice, RecordKey, Resolution, Transaction
from mini_mis.normalize.text import counterparty_text, normalize_name, operating_kind


def _tokens_agree(left: str, right: str) -> bool:
    if left == right:
        return True
    shorter, longer = sorted((left, right), key=len)
    return len(shorter) >= 3 and longer.startswith(shorter)


class PartyResolver:
    """Use distinctive token overlap, spelling similarity and competing-party separation."""

    def __init__(self, invoices: tuple[Invoice, ...]) -> None:
        self._names = {invoice.party_id: normalize_name(invoice.party_text) for invoice in invoices}
        frequency = Counter(token for name in self._names.values() for token in set(name.split()))
        self._weights = {
            token: 1 + math.log((len(self._names) + 1) / (count + 1))
            for token, count in frequency.items()
        }
        self._invoices = defaultdict(list)
        for invoice in invoices:
            self._invoices[invoice.party_id].append(invoice)

    def resolve(self, transaction: Transaction) -> Resolution:
        if isinstance(transaction, Invoice):
            return Resolution(
                transaction.party_id, (transaction.reference_raw,), "SAP party master"
            )
        if operating_kind(transaction.party_text or transaction.narration):
            return Resolution(None, evidence="Non-SAP operating entry")
        query = normalize_name(transaction.party_text or counterparty_text(transaction.narration))
        ranked = sorted(
            ((self._score(query, name), party_id) for party_id, name in self._names.items()),
            reverse=True,
        )
        if not ranked or ranked[0][0] < 0.57:
            return Resolution(None, evidence="No sufficiently supported SAP party")
        best_score, party_id = ranked[0]
        if len(ranked) > 1 and best_score - ranked[1][0] < 0.08:
            return Resolution(None, evidence="Competing SAP party names", ambiguous=True)
        references = self._references(transaction.search_text, party_id)
        return Resolution(party_id, references, f"SAP name evidence score={best_score:.3f}")

    def _score(self, query: str, name: str) -> float:
        query_tokens, name_tokens = query.split(), name.split()
        if not query_tokens:
            return 0
        matched = [
            token
            for token in name_tokens
            if any(_tokens_agree(token, candidate) for candidate in query_tokens)
        ]
        if not matched:
            return 0
        name_coverage = sum(self._weights[token] for token in matched) / sum(
            self._weights[token] for token in name_tokens
        )
        meaningful_query = [token for token in query_tokens if not token.isdigit()]
        query_coverage = sum(
            any(_tokens_agree(token, candidate) for candidate in name_tokens)
            for token in meaningful_query
        ) / max(len(meaningful_query), 1)
        similarity = SequenceMatcher(None, query.replace(" ", ""), name.replace(" ", "")).ratio()
        return 0.5 * name_coverage + 0.35 * query_coverage + 0.15 * similarity

    def _references(self, text: str, party_id: str) -> tuple[str, ...]:
        references = set()
        number_to_references = defaultdict(set)
        for invoice in self._invoices[party_id]:
            match = re.search(r"(?:INV[- /]*|[A-Z]+[-/])(\d+)", invoice.reference_raw, flags=re.I)
            if match:
                number_to_references[match[1]].add(invoice.reference_raw)
        for number, candidates in number_to_references.items():
            if len(candidates) == 1 and re.search(rf"(?<!\d){re.escape(number)}(?!\d)", text):
                references.update(candidates)
        return tuple(sorted(references))


def resolve_dataset(dataset: Dataset) -> dict[RecordKey, Resolution]:
    resolver = PartyResolver(dataset.invoices)
    return {transaction.key: resolver.resolve(transaction) for transaction in dataset.transactions}
