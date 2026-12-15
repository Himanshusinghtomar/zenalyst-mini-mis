import json
import tempfile
import unittest
from pathlib import Path

from mini_mis.domain.errors import StorageError
from mini_mis.reporting.publisher import FileBundlePublisher


def contents(value="first"):
    return {
        "matches.csv": value,
        "exceptions.csv": value,
        "mis_summary.json": "{}",
        "dashboard.html": value,
    }


class PublicationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.output = Path(self.temp.name)
        self.publisher = FileBundlePublisher(self.output)

    def tearDown(self):
        self.temp.cleanup()

    def test_staged_failure_preserves_the_previous_generation(self):
        self.publisher.commit(self.publisher.prepare(contents(), "first", {}))
        self.publisher.prepare(contents("second"), "second", {})
        self.assertEqual(self.publisher.active_run_id(), "first")
        self.assertEqual((self.output / "matches.csv").read_text(), "first")

    def test_committed_files_resolve_to_one_immutable_generation(self):
        for run_id in ("first", "second"):
            self.publisher.commit(self.publisher.prepare(contents(run_id), run_id, {}))
        self.assertEqual(self.publisher.active_run_id(), "second")
        self.assertEqual((self.output / "matches.csv").read_text(), "second")
        self.assertEqual((self.output / "exceptions.csv").read_text(), "second")
        self.assertTrue((self.output / "generations/first/matches.csv").is_file())

    def test_existing_user_files_are_not_overwritten(self):
        (self.output / "matches.csv").write_text("precious")
        with self.assertRaisesRegex(StorageError, "unmanaged"):
            self.publisher.prepare(contents(), "first", {})
        self.assertEqual((self.output / "matches.csv").read_text(), "precious")

    def test_changed_published_bytes_are_detected_before_reuse(self):
        self.publisher.commit(self.publisher.prepare(contents(), "first", {}))
        (self.output / "matches.csv").write_text("changed")
        with self.assertRaisesRegex(StorageError, "changed unexpectedly"):
            self.publisher.active_run_id()

    def test_core_only_run_does_not_expose_stale_bonus_file(self):
        bonus = {**contents(), "standard_records.csv": "old bonus"}
        self.publisher.commit(self.publisher.prepare(bonus, "bonus", {}))
        self.publisher.commit(self.publisher.prepare(contents(), "core", {}))
        self.assertFalse((self.output / "standard_records.csv").is_file())
        manifest = json.loads((self.output / "manifest.json").read_text())
        self.assertNotIn("standard_records.csv", manifest["files"])


if __name__ == "__main__":
    unittest.main()
