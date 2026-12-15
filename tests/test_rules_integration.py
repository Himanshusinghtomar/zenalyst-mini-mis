import csv
import json
import tempfile
import unittest
from pathlib import Path

from rules_support import FakeGenerator
from test_ingestion import write_sample

from mini_mis.application import RunService
from mini_mis.config import RunConfig
from mini_mis.reporting.publisher import FileBundlePublisher
from mini_mis.rules.cache import FilePlanCache
from mini_mis.rules.compiler import RuleCompiler
from mini_mis.rules.service import CompiledRulesEngine
from mini_mis.storage.database import open_database
from mini_mis.storage.import_repository import SqliteSnapshotImporter
from mini_mis.storage.result_repository import SqliteRunResultStore


class RulesIntegrationTests(unittest.TestCase):
    def test_standard_rows_and_lineage_persist_and_publish_across_cached_replays(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source"
            source.mkdir()
            write_sample(source)
            rules = root / "rules.md"
            rules.write_text("Use the test fixture rules")
            output = root / "output"
            config = RunConfig.from_paths(source, output, rules_path=rules)
            generator = FakeGenerator()
            engine = CompiledRulesEngine(RuleCompiler(generator, FilePlanCache(root / "cache")))
            with open_database(root / "state.sqlite3") as database:
                service = RunService(
                    SqliteSnapshotImporter(database),
                    SqliteRunResultStore(database),
                    FileBundlePublisher(output),
                    rule_processor=engine,
                )
                for _ in range(2):
                    result = service.execute(config)
                    with (output / "standard_records.csv").open() as handle:
                        rows = list(csv.DictReader(handle))
                    self.assertEqual(len(rows), 3)
                    self.assertEqual(
                        database.execute(
                            "SELECT count(*) FROM standard_record WHERE run_id=?", (result.run_id,)
                        ).fetchone()[0],
                        3,
                    )
                    lineage = database.execute(
                        "SELECT lineage_json FROM standard_record WHERE run_id=? LIMIT 1",
                        (result.run_id,),
                    ).fetchone()[0]
                    self.assertIn("plan_hash", json.loads(lineage))
                self.assertEqual(generator.calls, 1)
                self.assertEqual(database.execute("PRAGMA foreign_key_check").fetchall(), [])


if __name__ == "__main__":
    unittest.main()
