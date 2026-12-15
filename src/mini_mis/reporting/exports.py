"""Build the exact scorer-facing rows from shared domain decisions."""

from mini_mis.domain.models import Dataset, ExceptionRecord, Reconciliation, Source
from mini_mis.reconcile.groups import group_ids
from mini_mis.reporting.monthly import MonthlyReport

MATCH_COLUMNS = (
    "match_id",
    "left_source",
    "left_id",
    "right_source",
    "right_id",
    "match_type",
    "confidence",
    "reason",
)
EXCEPTION_COLUMNS = ("source", "record_id", "exception_type", "note")
STANDARD_COLUMNS = (
    "source",
    "source_id",
    "txn_date",
    "party_id",
    "direction",
    "amount",
    "category",
    "reference",
    "flags",
)


def match_rows(dataset: Dataset, reconciliation: Reconciliation, months: set[str]) -> list[dict]:
    records = {transaction.key: transaction for transaction in dataset.transactions}
    groups = group_ids(reconciliation.links)
    rows = []
    for link in sorted(reconciliation.links, key=lambda edge: (edge.left, edge.right)):
        membership = {records[link.right].txn_date.strftime("%Y-%m")}
        if link.left.source is Source.TALLY:
            membership.add(records[link.left].txn_date.strftime("%Y-%m"))
        if not months.intersection(membership):
            continue
        rows.append(
            dict(
                zip(
                    MATCH_COLUMNS,
                    (
                        groups[link.left],
                        link.left.source,
                        link.left.source_id,
                        link.right.source,
                        link.right.source_id,
                        link.match_type,
                        f"{link.confidence / 1_000_000:.6f}",
                        link.reason,
                    ),
                    strict=True,
                )
            )
        )
    return rows


def exception_row(exception: ExceptionRecord) -> dict[str, str]:
    return dict(
        zip(
            EXCEPTION_COLUMNS,
            (
                exception.key.source,
                exception.key.source_id,
                exception.exception_type,
                exception.note,
            ),
            strict=True,
        )
    )


def exception_rows(reports: tuple[MonthlyReport, ...]) -> list[dict[str, str]]:
    precedence = {"unmatched": 0, "needs_review": 1, "amount_mismatch": 2, "duplicate": 3}
    chosen = {}
    for report in reports:
        for exception in report.exceptions:
            previous = chosen.get(exception.key)
            if (
                previous is None
                or precedence[exception.exception_type] > precedence[previous.exception_type]
            ):
                chosen[exception.key] = exception
    return [exception_row(chosen[key]) for key in sorted(chosen)]
