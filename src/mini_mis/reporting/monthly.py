"""Month-end MIS projections with the assignment's deliberately full-gross open-item convention."""

from collections import defaultdict
from decimal import Decimal

from mini_mis.domain.dates import month_end, reporting_months
from mini_mis.domain.models import Dataset, ExceptionRecord, MonthlyReport, Reconciliation, Source


def _rupees(paise: int) -> Decimal:
    return Decimal(paise) / 100


def project_month(dataset: Dataset, reconciliation: Reconciliation, month: str) -> MonthlyReport:
    cutoff = month_end(month)
    records = {transaction.key: transaction for transaction in dataset.transactions}
    invoices = [invoice for invoice in dataset.invoices if invoice.txn_date <= cutoff]
    posted = [invoice for invoice in invoices if invoice.txn_date.strftime("%Y-%m") == month]
    bank_lines = [bank for bank in dataset.bank_lines if bank.txn_date.strftime("%Y-%m") == month]
    covered = defaultdict(int)
    linked_bank = set()
    for link in reconciliation.links:
        if link.left.source is Source.SAP and records[link.right].txn_date <= cutoff:
            if link.right not in reconciliation.duplicate_keys:
                covered[link.left] += link.left_cash_paise
        elif link.left.source is Source.TALLY and records[link.left].txn_date <= cutoff:
            linked_bank.add(link.right)
    outstanding = defaultdict(int)
    for invoice in invoices:
        target = reconciliation.cash_targets.get(invoice.key)
        if target is None or covered[invoice.key] < target - 1:
            outstanding[invoice.document_type] += invoice.amount_paise
    vendors = defaultdict(int)
    names = {}
    for invoice in posted:
        if invoice.document_type == "Purchase":
            vendors[invoice.party_id] += invoice.net_paise
            names[invoice.party_id] = invoice.party_text
    top = sorted(vendors, key=lambda party: (-vendors[party], names[party], party))[:5]
    last_line = next(
        (bank for bank in reversed(dataset.bank_lines) if bank.txn_date <= cutoff), None
    )
    unreconciled = [bank for bank in bank_lines if bank.key not in linked_bank]
    exceptions = {
        exception.key: exception
        for exception in reconciliation.exceptions
        if records[exception.key].txn_date.strftime("%Y-%m") == month
    }
    for bank in unreconciled:
        exceptions.setdefault(
            bank.key,
            ExceptionRecord(bank.key, "unmatched", "No accepted book link by this month end"),
        )
    summary = {
        "revenue": _rupees(
            sum(invoice.net_paise for invoice in posted if invoice.document_type == "Sales")
        ),
        "expenses": _rupees(
            sum(invoice.net_paise for invoice in posted if invoice.document_type == "Purchase")
        ),
        "net_cash_flow": _rupees(
            sum(bank.direction.sign * bank.amount_paise for bank in bank_lines)
        ),
        "closing_bank_balance": _rupees(
            last_line.balance_paise if last_line else dataset.opening.bank_paise
        ),
        "receivables_outstanding": _rupees(outstanding["Sales"]),
        "payables_outstanding": _rupees(outstanding["Purchase"]),
        "top_5_vendors": [
            {"vendor": names[party], "net_amount": _rupees(vendors[party])} for party in top
        ],
        "unreconciled_count": len(unreconciled),
        "unreconciled_amount": _rupees(sum(bank.amount_paise for bank in unreconciled)),
    }
    return MonthlyReport(
        month, summary, tuple(sorted(exceptions.values(), key=lambda item: item.key))
    )


def project_all(
    dataset: Dataset,
    reconciliation: Reconciliation,
    selected_month: str | None = None,
) -> tuple[MonthlyReport, ...]:
    latest = max(
        (transaction.txn_date for transaction in dataset.vouchers + dataset.bank_lines),
        default=dataset.opening.as_of,
    )
    months = (
        (selected_month,) if selected_month else reporting_months(dataset.opening.as_of, latest)
    )
    return tuple(project_month(dataset, reconciliation, month) for month in months)
