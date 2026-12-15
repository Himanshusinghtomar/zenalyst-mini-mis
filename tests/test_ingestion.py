import csv
import json
import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from mini_mis.domain.errors import InputError, StorageError
from mini_mis.domain.models import Direction, ParsedRow
from mini_mis.ingest.adapters import ADAPTERS
from mini_mis.ingest.loader import load_dataset
from mini_mis.storage.database import open_database
from mini_mis.storage.import_repository import SqliteSnapshotImporter


def write_sample(folder: Path) -> None:
    data = (
        [
            "01.07.2026",
            "001",
            "Sales",
            "C01",
            "Example Customer",
            "INV-100",
            "100.00",
            "18.00",
            "118.00",
            "31.07.2026",
        ],
        ["1-Jul-26", "Receipt", "RCT-1", "Example Customer", "Against Inv 100", "116.00", ""],
        [
            "02/07/2026",
            "02/07/2026",
            "Example Customer INV-100",
            "UTR-1",
            "",
            "116.00",
            "1116.00",
            "B1",
        ],
    )
    for adapter, row in zip(ADAPTERS, data, strict=True):
        with (folder / adapter.filename).open("w", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(adapter.headers)
            writer.writerow(row)
    (folder / "opening_balances.json").write_text(
        json.dumps(
            {
                "as_of": "2026-07-01",
                "tally_bank_ledger_opening_balance": 1000,
                "bank_statement_opening_balance": 1000,
            }
        )
    )


class ImportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)
        write_sample(self.folder)

    def tearDown(self):
        self.temp.cleanup()

    def test_source_direction_and_leading_zero_identity(self):
        dataset = load_dataset(self.folder)
        self.assertEqual(dataset.invoices[0].key.source_id, "001")
        self.assertEqual(dataset.bank_lines[0].direction, Direction.IN)
        self.assertEqual(dataset.vouchers[0].direction, Direction.IN)
        self.assertEqual(len(dataset.transactions), 3)

    def test_repeat_import_reuses_revisions_but_freezes_new_run_order(self):
        dataset = load_dataset(self.folder)
        with open_database(self.folder / "state.sqlite3") as database:
            importer = SqliteSnapshotImporter(database)
            first = importer.import_snapshot(dataset, "run-1")
            rows = tuple(
                ParsedRow(replace(row.transaction, row_number=10), row.raw)
                for row in dataset.raw_rows
            )
            second = importer.import_snapshot(replace(dataset, raw_rows=rows), "run-2")
            self.assertEqual(
                (first.new_records, second.new_records, second.reused_records), (3, 0, 3)
            )
            self.assertEqual(database.execute("SELECT count(*) FROM raw_revision").fetchone()[0], 3)
            self.assertEqual(
                database.execute(
                    "SELECT DISTINCT source_row_no FROM run_record WHERE run_id='run-2'"
                ).fetchone()[0],
                10,
            )
            self.assertEqual(database.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_identity_conflict_rolls_back_the_entire_new_run(self):
        dataset = load_dataset(self.folder)
        with open_database(self.folder / "state.sqlite3") as database:
            importer = SqliteSnapshotImporter(database)
            importer.import_snapshot(dataset, "run-1")
            first = dataset.raw_rows[0]
            changed = replace(first, raw={**first.raw, "Net Amount": "999.00"})
            with self.assertRaisesRegex(StorageError, "changed content"):
                importer.import_snapshot(
                    replace(dataset, raw_rows=(changed,) + dataset.raw_rows[1:]), "run-2"
                )
            self.assertEqual(database.execute("SELECT count(*) FROM run").fetchone()[0], 1)
            self.assertEqual(
                database.execute("SELECT count(*) FROM source_record").fetchone()[0], 3
            )

    def test_missing_header_has_context(self):
        (self.folder / "sap_invoices.csv").write_text("wrong,column\na,b\n")
        with self.assertRaisesRegex(InputError, "sap_invoices.csv: missing columns"):
            load_dataset(self.folder)

    def test_running_bank_balance_must_agree(self):
        path = self.folder / "bank_statement.csv"
        path.write_text(path.read_text().replace("1116.00", "1117.00"))
        with self.assertRaisesRegex(InputError, "running bank balance"):
            load_dataset(self.folder)


@unittest.skipUnless(os.environ.get("MIS_TEST_DATA"), "Set MIS_TEST_DATA for supplied-data checks")
class SuppliedDataTests(unittest.TestCase):
    def test_all_supplied_rows_import_and_replay(self):
        dataset = load_dataset(Path(os.environ["MIS_TEST_DATA"]))
        self.assertEqual(
            (len(dataset.invoices), len(dataset.vouchers), len(dataset.bank_lines)),
            (1179, 785, 981),
        )
        with (
            tempfile.TemporaryDirectory() as temporary,
            open_database(Path(temporary) / "state.sqlite3") as database,
        ):
            importer = SqliteSnapshotImporter(database)
            self.assertEqual(importer.import_snapshot(dataset, "first").new_records, 2945)
            self.assertEqual(importer.import_snapshot(dataset, "second").new_records, 0)
            self.assertEqual(database.execute("SELECT count(*) FROM party").fetchone()[0], 51)


if __name__ == "__main__":
    unittest.main()
