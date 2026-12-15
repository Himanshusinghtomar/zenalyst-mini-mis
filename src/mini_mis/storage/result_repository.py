"""Save run-scoped interpretations, accepted financial evidence and month snapshots."""

import sqlite3
from collections.abc import Mapping
from datetime import UTC, datetime

from mini_mis.domain.models import Dataset, Reconciliation, RecordKey
from mini_mis.domain.rules import RuleResult
from mini_mis.reconcile.groups import group_ids
from mini_mis.reporting.exports import exception_row
from mini_mis.reporting.json_codec import dumps
from mini_mis.reporting.monthly import MonthlyReport
from mini_mis.storage.import_repository import canonical_json, content_hash


class SqliteRunResultStore:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._db = connection

    def set_state(self, run_id: str, state: str, error_code: str | None = None) -> None:
        with self._db:
            self._db.execute(
                "UPDATE run SET state=?,finished_at=?,error_code=? WHERE run_id=?",
                (
                    state,
                    datetime.now(UTC).isoformat(),
                    error_code,
                    run_id,
                ),
            )

    def save(
        self,
        run_id: str,
        dataset: Dataset,
        reconciliation: Reconciliation,
        reports: tuple[MonthlyReport, ...],
        record_ids: Mapping[RecordKey, int],
    ) -> None:
        groups = group_ids(reconciliation.links)
        records = {transaction.key: transaction for transaction in dataset.transactions}
        with self._db:
            for key, resolution in sorted(reconciliation.resolutions.items()):
                self._db.execute(
                    "INSERT INTO resolved_txn VALUES(?,?,?,?,?,?)",
                    (
                        run_id,
                        record_ids[key],
                        resolution.party_id,
                        ";".join(resolution.references),
                        "1",
                        canonical_json(
                            {"reason": resolution.evidence, "ambiguous": resolution.ambiguous}
                        ),
                    ),
                )
            for group in sorted(set(groups.values())):
                self._db.execute("INSERT INTO match_group VALUES(?,?)", (run_id, group))
            for link in reconciliation.links:
                edge_id = content_hash([str(link.left), str(link.right)])[:24]
                evidence = {
                    "rule": link.rule_id,
                    "left_date": records[link.left].txn_date.isoformat(),
                    "right_date": records[link.right].txn_date.isoformat(),
                    "left_amount_paise": records[link.left].amount_paise,
                    "right_amount_paise": records[link.right].amount_paise,
                    "allocation_delta_paise": link.left_cash_paise - link.right_cash_paise,
                }
                self._db.execute(
                    "INSERT INTO match_edge VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        run_id,
                        groups[link.left],
                        edge_id,
                        record_ids[link.left],
                        link.left.source,
                        record_ids[link.right],
                        link.right.source,
                        link.match_type,
                        link.confidence,
                        link.left_cash_paise,
                        link.right_cash_paise,
                        link.rule_id,
                        link.reason,
                        canonical_json(evidence),
                    ),
                )
                self._db.execute(
                    "INSERT INTO candidate VALUES(?,?,?,?,?,?,?,?)",
                    (
                        run_id,
                        edge_id,
                        "sap_tally" if link.left.source == "sap" else "tally_bank",
                        canonical_json([str(link.left), str(link.right)]),
                        link.confidence,
                        link.rule_id,
                        "accepted",
                        canonical_json(evidence),
                    ),
                )
            for invoice in dataset.invoices:
                target = reconciliation.cash_targets.get(invoice.key)
                self._db.execute(
                    "INSERT INTO invoice_settlement_policy VALUES(?,?,?,?,?,?)",
                    (
                        run_id,
                        record_ids[invoice.key],
                        target,
                        (
                            str(reconciliation.tds_rates[invoice.party_id])
                            if invoice.party_id in reconciliation.tds_rates
                            else None
                        ),
                        canonical_json({"method": "Reference-supported party cash policy"}),
                        "resolved" if target is not None else "review",
                    ),
                )
            for exception in reconciliation.exceptions:
                self._db.execute(
                    "INSERT INTO exception VALUES(?,?,?,?,?,?)",
                    (
                        run_id,
                        record_ids[exception.key],
                        exception.exception_type,
                        exception.note,
                        record_ids.get(exception.related_key),
                        canonical_json({"note": exception.note}),
                    ),
                )
            for report in reports:
                summary = dumps(report.summary)
                exceptions = dumps([exception_row(exception) for exception in report.exceptions])
                self._db.execute(
                    "INSERT INTO monthly_snapshot VALUES(?,?,?,?,?)",
                    (
                        run_id,
                        report.month,
                        summary,
                        exceptions,
                        content_hash([summary, exceptions]),
                    ),
                )

    def save_rules(
        self,
        run_id: str,
        result: RuleResult,
        record_ids: Mapping[RecordKey, int],
    ) -> None:
        compiled = result.compiled
        with self._db:
            self._db.execute(
                "INSERT OR IGNORE INTO rule_plan VALUES(?,?,?,?,?,?,?)",
                (
                    compiled.cache_key,
                    "1",
                    compiled.model,
                    compiled.prompt_hash,
                    canonical_json(dict(compiled.raw_plan)),
                    "[]",
                    "valid",
                ),
            )
            self._db.execute(
                "UPDATE run SET rule_hash=? WHERE run_id=?", (compiled.cache_key, run_id)
            )
            for record in result.records:
                self._db.execute(
                    "INSERT INTO standard_record VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        run_id,
                        record_ids[record.key],
                        compiled.cache_key,
                        record.txn_date,
                        record.party_id or None,
                        record.direction,
                        record.amount_paise,
                        record.category,
                        record.reference,
                        record.flags,
                        canonical_json(dict(record.lineage)),
                    ),
                )
