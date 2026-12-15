"""Compose explainable matching passes; no file, database or answer-key dependency."""

from mini_mis.domain.models import Dataset, ExceptionRecord, Reconciliation
from mini_mis.domain.policy import DEFAULT_POLICY, ReconciliationPolicy
from mini_mis.normalize.resolver import resolve_dataset
from mini_mis.reconcile.bank import match_bank
from mini_mis.reconcile.duplicates import find_duplicates
from mini_mis.reconcile.invoices import match_invoices
from mini_mis.reconcile.ledger import AllocationLedger
from mini_mis.reconcile.tds import infer_cash_targets


def reconcile(
    dataset: Dataset,
    policy: ReconciliationPolicy = DEFAULT_POLICY,
) -> Reconciliation:
    resolutions = resolve_dataset(dataset)
    duplicate_keys, exceptions = find_duplicates(dataset, resolutions, policy)
    cash_targets, rates = infer_cash_targets(dataset, resolutions, duplicate_keys)
    ledger = AllocationLedger(dataset, cash_targets)
    match_invoices(dataset, resolutions, duplicate_keys, ledger, policy)
    exceptions.extend(match_bank(dataset, resolutions, duplicate_keys, ledger, policy))
    exceptional = {exception.key for exception in exceptions}
    linked = {key for link in ledger.links for key in (link.left, link.right)}
    for transaction in dataset.vouchers + dataset.bank_lines:
        if transaction.key in exceptional or transaction.key in linked:
            continue
        resolution = resolutions[transaction.key]
        kind = "needs_review" if resolution.ambiguous else "unmatched"
        exceptions.append(
            ExceptionRecord(
                transaction.key,
                kind,
                "No unique supported counterpart; inspect source records and candidate evidence",
            )
        )
    return Reconciliation(
        tuple(ledger.links),
        tuple(
            sorted(
                {exception.key: exception for exception in exceptions}.values(),
                key=lambda item: item.key,
            )
        ),
        cash_targets,
        resolutions,
        frozenset(duplicate_keys),
        rates,
    )
