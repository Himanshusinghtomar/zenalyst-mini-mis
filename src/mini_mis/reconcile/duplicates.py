"""Detect repeated economic vouchers without confusing idempotent imports or instalments."""

from collections import defaultdict
from collections.abc import Mapping

from mini_mis.domain.models import Dataset, ExceptionRecord, RecordKey, Resolution
from mini_mis.domain.policy import DEFAULT_POLICY, ReconciliationPolicy
from mini_mis.normalize.text import normalize_name


def find_duplicates(
    dataset: Dataset,
    resolutions: Mapping[RecordKey, Resolution],
    policy: ReconciliationPolicy = DEFAULT_POLICY,
) -> tuple[set[RecordKey], list[ExceptionRecord]]:
    groups = defaultdict(list)
    for voucher in dataset.vouchers:
        resolution = resolutions[voucher.key]
        if not resolution.party_id or not resolution.references:
            continue
        if "part" in voucher.narration.casefold():
            continue  # equal instalments are not duplicate evidence
        signature = (
            resolution.party_id,
            resolution.references,
            voucher.direction,
            voucher.amount_paise,
            normalize_name(voucher.narration),
        )
        groups[signature].append(voucher)
    duplicates, exceptions = set(), []
    for vouchers in groups.values():
        ordered = sorted(vouchers, key=lambda voucher: (voucher.txn_date, voucher.row_number))
        original = ordered[0]
        corroborating = [
            bank
            for bank in dataset.bank_lines
            if resolutions[bank.key].party_id == resolutions[original.key].party_id
            and bank.direction == original.direction
            and bank.amount_paise == original.amount_paise
            and abs((bank.txn_date - original.txn_date).days) <= policy.ordinary_bank_window_days
        ]
        if len(corroborating) >= len(ordered):
            continue  # distinct real bank movements corroborate distinct vouchers
        for later in ordered[1:]:
            if (later.txn_date - original.txn_date).days <= policy.duplicate_window_days:
                duplicates.add(later.key)
                exceptions.append(
                    ExceptionRecord(
                        later.key,
                        "duplicate",
                        f"Repeated payment entry; retained original {original.key.source_id}",
                        original.key,
                    )
                )
    return duplicates, exceptions
