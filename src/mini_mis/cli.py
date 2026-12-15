"""Command-line composition root: wire adapters, then delegate to the application service."""

import argparse
import json
import logging
import sqlite3
import sys
from contextlib import ExitStack
from dataclasses import asdict
from pathlib import Path

from mini_mis.application import RunService
from mini_mis.config import RunConfig
from mini_mis.domain.errors import MisError
from mini_mis.domain.policy import DEFAULT_POLICY
from mini_mis.reporting.publisher import FileBundlePublisher
from mini_mis.rules.cache import FilePlanCache
from mini_mis.rules.compiler import RuleCompiler
from mini_mis.rules.provider import CompatiblePlanGenerator
from mini_mis.rules.service import CompiledRulesEngine
from mini_mis.rules.settings import ProviderSettings, load_environment_file
from mini_mis.storage.database import open_database, writer_lock
from mini_mis.storage.import_repository import SqliteSnapshotImporter
from mini_mis.storage.result_repository import SqliteRunResultStore


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Reconcile SAP, Tally and bank exports into monthly MIS"
    )
    parser.add_argument(
        "--input", required=True, type=Path, help="Folder containing the four source files"
    )
    parser.add_argument("--output", required=True, type=Path, help="Managed output folder")
    parser.add_argument("--month", help="Optional YYYY-MM projection; full history is still loaded")
    parser.add_argument("--rules", type=Path, help="Optional natural-language bonus rules file")
    parser.add_argument(
        "--ingest-only", action="store_true", help="Import diagnostic; do not publish reports"
    )
    parser.add_argument("--env-file", type=Path, help="Explicit local KEY=value provider settings")
    parser.add_argument(
        "--rules-plan", type=Path, help="Apply a matching saved compiled plan offline"
    )
    parser.add_argument("--verbose", action="store_true", help="Log run phases to stderr")
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    logging.basicConfig(
        level=logging.INFO if arguments.verbose else logging.WARNING,
        format="%(levelname)s %(message)s",
    )
    try:
        if arguments.env_file:
            load_environment_file(arguments.env_file)
        config = RunConfig.from_paths(
            arguments.input,
            arguments.output,
            arguments.month,
            arguments.rules,
            arguments.rules_plan,
        )
        with ExitStack() as resources:
            # Lock both resources when a caller relocates state independently of output.
            for directory in sorted({config.state_dir, config.output_dir / ".state"}):
                resources.enter_context(writer_lock(directory))
            database = resources.enter_context(open_database(config.state_dir / "mis.sqlite3"))
            rules_engine = None
            if config.rules_path:
                rules_engine = CompiledRulesEngine(
                    RuleCompiler(
                        CompatiblePlanGenerator(ProviderSettings.from_environment()),
                        FilePlanCache(config.state_dir / "rules"),
                    )
                )
            service = RunService(
                SqliteSnapshotImporter(
                    database,
                    configuration={
                        "month": config.month,
                        "matching_policy": asdict(DEFAULT_POLICY),
                        "normalization_version": "1",
                    },
                ),
                SqliteRunResultStore(database),
                FileBundlePublisher(config.output_dir),
                rule_processor=rules_engine,
            )
            result = service.execute(config, ingest_only=arguments.ingest_only)
        print(
            json.dumps(
                {
                    "run_id": result.run_id,
                    "status": "imported" if arguments.ingest_only else "published",
                    "new_records": result.new_records,
                    "reused_records": result.reused_records,
                    "output": str(config.output_dir),
                }
            )
        )
        return 0
    except MisError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return error.exit_code
    except (OSError, sqlite3.Error) as error:
        print(f"ERROR: storage operation failed: {error}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
