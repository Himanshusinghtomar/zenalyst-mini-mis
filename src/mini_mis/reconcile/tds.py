"""Learn cash targets from unambiguous, reference-supported complete settlements."""

from collections import Counter, defaultdict
from collections.abc import Mapping
from decimal import Decimal

from mini_mis.domain.models import Dataset, RecordKey, Resolution
from mini_mis.domain.money import cash_after_tds

# Search hypotheses, not legal advice. A rate is used only when source cash supports it.
CANDIDATE_RATES = tuple(Decimal(rate) for rate in ("0", "0.001", "0.01", "0.02", "0.05", "0.1"))


def infer_cash_targets(
    dataset: Dataset,
    resolutions: Mapping[RecordKey, Resolution],
    duplicate_keys: set[RecordKey],
) -> tuple[dict[RecordKey, int], dict[str, Decimal]]:
    invoices = {(invoice.party_id, invoice.reference_raw): invoice for invoice in dataset.invoices}
    votes = defaultdict(Counter)
    for voucher in dataset.vouchers:
        resolution = resolutions[voucher.key]
        if voucher.key in duplicate_keys or len(resolution.references) != 1:
            continue
        invoice = invoices.get((resolution.party_id, resolution.references[0]))
        if invoice is None:
            continue
        plausible = [
            rate
            for rate in CANDIDATE_RATES
            if abs(
                cash_after_tds(invoice.net_paise, invoice.amount_paise, rate) - voucher.amount_paise
            )
            <= 1
        ]
        if len(plausible) == 1:
            votes[invoice.party_id][plausible[0]] += 1
    rates = {}
    for party_id, counts in votes.items():
        ranked = counts.most_common()
        if len(ranked) == 1 or ranked[0][1] > ranked[1][1]:
            rates[party_id] = ranked[0][0]
    targets = {
        invoice.key: cash_after_tds(
            invoice.net_paise, invoice.amount_paise, rates[invoice.party_id]
        )
        for invoice in dataset.invoices
        if invoice.party_id in rates
    }
    return targets, rates
