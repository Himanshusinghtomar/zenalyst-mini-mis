"""Match invoice cash by reference first, then by uniquely supported residual amounts."""

from collections import defaultdict
from collections.abc import Mapping

from mini_mis.domain.models import Dataset, Invoice, Link, MatchType, RecordKey, Resolution, Voucher
from mini_mis.domain.money import format_money
from mini_mis.domain.policy import DEFAULT_POLICY, ReconciliationPolicy
from mini_mis.reconcile.ledger import AllocationLedger
from mini_mis.reconcile.subsets import unique_subset


def _invoice_link(
    invoice: Invoice,
    voucher: Voucher,
    cash: int,
    exact: bool,
    *,
    voucher_cash: int | None = None,
) -> Link:
    return Link(
        invoice.key,
        voucher.key,
        MatchType.EXACT if exact else MatchType.FUZZY,
        1_000_000 if exact else 850_000,
        cash,
        cash if voucher_cash is None else voucher_cash,
        "invoice.reference" if exact else "invoice.party_cash",
        f"{'Reference' if exact else 'Party and cash target'} {invoice.reference_raw}; "
        f"cash allocated INR {format_money(cash)}",
    )


def _reference_group(
    invoices: list[Invoice],
    voucher: Voucher,
    ledger: AllocationLedger,
    policy: ReconciliationPolicy,
) -> list[Link]:
    total_capacity = sum(ledger.remaining("invoice", invoice) for invoice in invoices)
    if not invoices:
        return []
    if len(invoices) == 1:
        invoice = invoices[0]
        partial_is_explicit = "part" in voucher.narration.casefold()
        shortfall = total_capacity - voucher.amount_paise
        if shortfall == 0 or (partial_is_explicit and shortfall > 0):
            return [_invoice_link(invoice, voucher, voucher.amount_paise, exact=True)]
        if 0 < shortfall <= min(policy.max_amount_difference_paise, total_capacity // 100):
            return [_invoice_link(invoice, voucher, voucher.amount_paise, exact=True)]
        if 0 < voucher.amount_paise - total_capacity <= policy.max_amount_difference_paise:
            return [
                _invoice_link(
                    invoice, voucher, total_capacity, exact=True, voucher_cash=voucher.amount_paise
                )
            ]
    if len(invoices) > 1 and total_capacity == voucher.amount_paise:
        return [
            _invoice_link(invoice, voucher, ledger.remaining("invoice", invoice), exact=True)
            for invoice in sorted(invoices, key=lambda invoice: invoice.key)
        ]
    # A partial amount across several references has no defensible per-invoice allocation.
    return []


def match_invoices(
    dataset: Dataset,
    resolutions: Mapping[RecordKey, Resolution],
    duplicate_keys: set[RecordKey],
    ledger: AllocationLedger,
    policy: ReconciliationPolicy = DEFAULT_POLICY,
) -> None:
    by_party = defaultdict(list)
    for invoice in dataset.invoices:
        by_party[invoice.party_id].append(invoice)
    ordered = sorted(dataset.vouchers, key=lambda voucher: (voucher.txn_date, voucher.row_number))
    for use_references in (True, False):
        for voucher in ordered:
            if voucher.key in duplicate_keys or voucher.voucher_type == "Journal":
                continue
            if ledger.remaining("invoice", voucher) == 0:
                continue
            resolution = resolutions[voucher.key]
            eligible = [
                invoice
                for invoice in by_party.get(resolution.party_id, [])
                if invoice.direction == voucher.direction
                and invoice.txn_date <= voucher.txn_date
                and ledger.remaining("invoice", invoice) > 0
            ]
            if use_references:
                referenced = [
                    invoice
                    for invoice in eligible
                    if invoice.reference_raw in resolution.references
                ]
                proposals = _reference_group(referenced, voucher, ledger, policy)
                if proposals:
                    ledger.accept("invoice", proposals)
                continue
            if resolution.references and "part" in voucher.narration.casefold():
                continue  # ambiguous partial allocations cannot be inferred from a full-target sum
            exact_cash = [
                invoice
                for invoice in eligible
                if ledger.remaining("invoice", invoice) == voucher.amount_paise
            ]
            if len(exact_cash) == 1:
                ledger.accept(
                    "invoice",
                    [_invoice_link(exact_cash[0], voucher, voucher.amount_paise, exact=False)],
                )
                continue
            group = unique_subset(
                eligible,
                voucher.amount_paise,
                lambda invoice: ledger.remaining("invoice", invoice),
                max_items=policy.subset_max_items,
                max_candidates=policy.subset_max_candidates,
            )
            if group:
                ledger.accept(
                    "invoice",
                    [
                        _invoice_link(
                            invoice, voucher, ledger.remaining("invoice", invoice), exact=False
                        )
                        for invoice in group
                    ],
                )
