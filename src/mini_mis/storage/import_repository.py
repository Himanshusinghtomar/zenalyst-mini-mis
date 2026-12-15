"""Persist immutable source revisions and run-scoped membership without financial inference."""

import hashlib
import json
import sqlite3
from collections.abc import Mapping
from dataclasses import asdict
from datetime import UTC, datetime

from mini_mis.domain.errors import StorageError
from mini_mis.domain.models import BankLine, Dataset, Invoice, ParsedRow, Voucher
from mini_mis.domain.policy import DEFAULT_POLICY
from mini_mis.ingest.adapters import ADAPTER_BY_SOURCE
from mini_mis.ports import ImportResult
from mini_mis.version import engine_version


def canonical_json(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def content_hash(value: object) -> str:
    return hashlib.sha256(canonical_json(value).encode()).hexdigest()


class SqliteSnapshotImporter:
    def __init__(
        self,
        connection: sqlite3.Connection,
        *,
        configuration: Mapping[str, object] | None = None,
    ) -> None:
        self._db = connection
        self._configuration_hash = content_hash(
            configuration
            or {"matching_policy": asdict(DEFAULT_POLICY), "normalization_version": "1"}
        )

    def import_snapshot(self, dataset: Dataset, run_id: str) -> ImportResult:
        new_records = 0
        record_ids = {}
        try:
            with self._db:
                self._db.execute(
                    "INSERT INTO run(run_id,input_hash,config_hash,engine_version,"
                    "normalization_version,"
                    "alias_version,rule_hash,state,started_at,finished_at,error_code) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        run_id,
                        content_hash(dict(dataset.file_hashes)),
                        self._configuration_hash,
                        engine_version(),
                        "1",
                        "1",
                        None,
                        "staging",
                        datetime.now(UTC).isoformat(),
                        None,
                        None,
                    ),
                )
                batches = self._insert_batches(dataset, run_id)
                self._insert_parties(dataset, run_id)
                opening = dataset.opening
                self._db.execute(
                    "INSERT INTO opening_balance VALUES (?,?,?,?,?)",
                    (
                        run_id,
                        opening.as_of.isoformat(),
                        opening.book_paise,
                        opening.bank_paise,
                        dataset.file_hashes["opening_balances.json"],
                    ),
                )
                for row in dataset.raw_rows:
                    record_pk, created = self._insert_record(row, run_id, batches)
                    record_ids[row.transaction.key] = record_pk
                    new_records += created
        except sqlite3.Error as error:
            raise StorageError(f"Database import failed: {error}") from error
        return ImportResult(run_id, new_records, len(dataset.raw_rows) - new_records, record_ids)

    def _insert_batches(self, dataset: Dataset, run_id: str) -> dict[str, int]:
        batches = {}
        for source, adapter in ADAPTER_BY_SOURCE.items():
            count = sum(row.transaction.key.source == source for row in dataset.raw_rows)
            cursor = self._db.execute(
                "INSERT INTO import_batch(run_id,source,filename,file_hash,row_count) "
                "VALUES(?,?,?,?,?)",
                (run_id, source, adapter.filename, dataset.file_hashes[adapter.filename], count),
            )
            batches[source] = cursor.lastrowid
        return batches

    def _insert_parties(self, dataset: Dataset, run_id: str) -> None:
        parties = {invoice.party_id: invoice for invoice in dataset.invoices}
        for party_id, invoice in sorted(parties.items()):
            party_type = "customer" if invoice.document_type == "Sales" else "vendor"
            self._db.execute(
                "INSERT OR IGNORE INTO party VALUES(?,?,?)",
                (
                    party_id,
                    invoice.party_text,
                    party_type,
                ),
            )
            self._db.execute(
                "INSERT INTO party_snapshot VALUES(?,?,?,?)",
                (
                    run_id,
                    party_id,
                    invoice.party_text,
                    party_type,
                ),
            )

    def _insert_record(
        self, row: ParsedRow, run_id: str, batches: dict[str, int]
    ) -> tuple[int, bool]:
        transaction = row.transaction
        source, source_id = transaction.key.source, transaction.key.source_id
        self._db.execute(
            "INSERT OR IGNORE INTO source_record(source,source_id) VALUES(?,?)",
            (
                source,
                source_id,
            ),
        )
        record_pk = self._db.execute(
            "SELECT record_pk FROM source_record WHERE source=? AND source_id=?",
            (source, source_id),
        ).fetchone()[0]
        raw_hash = content_hash(dict(row.raw))
        existing = self._db.execute(
            "SELECT revision_pk, content_hash FROM raw_revision WHERE record_pk=?", (record_pk,)
        ).fetchone()
        if existing is not None and existing["content_hash"] != raw_hash:
            raise StorageError(
                f"{transaction.key}: source ID already exists with changed content; "
                "use a new state directory to inspect the corrected snapshot"
            )
        created = existing is None
        if created:
            cursor = self._db.execute(
                "INSERT INTO raw_revision(record_pk,content_hash,payload_json,first_batch_id,"
                "source_row_no) VALUES(?,?,?,?,?)",
                (
                    record_pk,
                    raw_hash,
                    canonical_json(dict(row.raw)),
                    batches[source],
                    transaction.row_number,
                ),
            )
            revision_pk = cursor.lastrowid
            self._insert_typed(row, revision_pk)
        else:
            revision_pk = existing["revision_pk"]
        self._db.execute(
            "INSERT INTO run_record VALUES(?,?,?,?)",
            (
                run_id,
                record_pk,
                revision_pk,
                transaction.row_number,
            ),
        )
        return record_pk, created

    def _insert_typed(self, row: ParsedRow, revision_pk: int) -> None:
        transaction = row.transaction
        self._db.execute(
            "INSERT INTO txn VALUES(?,?,?,?,?,?,?,?)",
            (
                revision_pk,
                transaction.key.source,
                transaction.txn_date.isoformat(),
                transaction.direction,
                transaction.amount_paise,
                transaction.party_text,
                transaction.narration,
                transaction.reference_raw,
            ),
        )
        if isinstance(transaction, Invoice):
            self._db.execute(
                "INSERT INTO invoice VALUES(?,?,?,?,?,?,?)",
                (
                    revision_pk,
                    transaction.key.source,
                    transaction.document_type,
                    transaction.net_paise,
                    transaction.gst_paise,
                    transaction.amount_paise,
                    transaction.due_date.isoformat(),
                ),
            )
        elif isinstance(transaction, Voucher):
            self._db.execute(
                "INSERT INTO voucher VALUES(?,?,?)",
                (
                    revision_pk,
                    transaction.key.source,
                    transaction.voucher_type,
                ),
            )
        elif isinstance(transaction, BankLine):
            self._db.execute(
                "INSERT INTO bank_line VALUES(?,?,?,?,?)",
                (
                    revision_pk,
                    transaction.key.source,
                    transaction.value_date.isoformat(),
                    transaction.balance_paise,
                    transaction.reference_raw,
                ),
            )
