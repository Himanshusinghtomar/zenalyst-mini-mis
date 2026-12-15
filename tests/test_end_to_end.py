import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from mini_mis.validate import compare


@unittest.skipUnless(os.environ.get("MIS_TEST_DATA"), "Set MIS_TEST_DATA for supplied-data checks")
class EndToEndTests(unittest.TestCase):
    def test_clean_no_key_run_without_answer_folder_and_repeat_hashes(self):
        supplied = Path(os.environ["MIS_TEST_DATA"])
        project = Path(__file__).resolve().parent.parent
        with tempfile.TemporaryDirectory() as temporary:
            workspace = Path(temporary)
            source = workspace / "input with spaces"
            source.mkdir()
            for filename in (
                "sap_invoices.csv",
                "tally_vouchers.csv",
                "bank_statement.csv",
                "opening_balances.json",
            ):
                shutil.copyfile(supplied / filename, source / filename)
            output = workspace / "output with spaces"
            environment = {
                name: value
                for name, value in os.environ.items()
                if not name.startswith("MIS_MODEL_")
                and name not in ("MIS_STATE_DIR", "NVIDIA_API_KEY")
            }
            environment["PYTHONPATH"] = str(project / "src")
            command = [
                sys.executable,
                "-m",
                "mini_mis",
                "--input",
                str(source),
                "--output",
                str(output),
            ]
            hashes = []
            for attempt in range(2):
                completed = subprocess.run(
                    command,
                    cwd=workspace,
                    env=environment,
                    text=True,
                    capture_output=True,
                    check=True,
                )
                result = json.loads(completed.stdout)
                self.assertEqual(result["status"], "published")
                self.assertEqual(result["new_records"], 2945 if attempt == 0 else 0)
                hashes.append(
                    {
                        name: hashlib.sha256((output / name).read_bytes()).hexdigest()
                        for name in ("matches.csv", "exceptions.csv", "mis_summary.json")
                    }
                )
            self.assertEqual(hashes[0], hashes[1])
            report = compare(source, output, supplied / "answer_key_july", "2026-07")
            self.assertEqual(report["links"]["f1"], 1)
            self.assertEqual(report["exceptions"]["f1"], 1)
            self.assertTrue(
                all(
                    value.get("exact", value.get("exact_values", False))
                    for value in report["mis"].values()
                )
            )
            with sqlite3.connect(output / ".state/mis.sqlite3") as database:
                self.assertEqual(
                    database.execute("SELECT count(*) FROM source_record").fetchone()[0], 2945
                )
                self.assertEqual(database.execute("PRAGMA foreign_key_check").fetchall(), [])
            previous = (output / "current").resolve()
            rules = workspace / "unsupported.md"
            rules.write_text("Change these categories")
            failed = subprocess.run(
                command + ["--rules", str(rules)],
                cwd=workspace,
                env=environment,
                text=True,
                capture_output=True,
            )
            self.assertEqual(failed.returncode, 4)
            self.assertEqual((output / "current").resolve(), previous)


if __name__ == "__main__":
    unittest.main()
