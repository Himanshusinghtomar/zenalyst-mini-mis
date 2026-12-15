"""Application workflow composed from small domain functions and injected external ports."""

import logging
import uuid
from collections.abc import Callable
from pathlib import Path

from mini_mis.config import RunConfig
from mini_mis.domain.errors import RulesError
from mini_mis.domain.models import Dataset
from mini_mis.ingest.loader import load_dataset
from mini_mis.ports import (
    BundlePublisher,
    ImportResult,
    RuleProcessor,
    RunResultStore,
    SnapshotImporter,
)
from mini_mis.reconcile.engine import reconcile
from mini_mis.reporting.bundle import build_bundle
from mini_mis.reporting.monthly import project_all
from mini_mis.reporting.standard import standard_contents
from mini_mis.reporting.validation import validate_bundle
from mini_mis.version import engine_version

_LOG = logging.getLogger(__name__)


class RunService:
    def __init__(
        self,
        importer: SnapshotImporter,
        results: RunResultStore,
        publisher: BundlePublisher,
        loader: Callable[[Path], Dataset] = load_dataset,
        rule_processor: RuleProcessor | None = None,
    ) -> None:
        self._importer = importer
        self._results = results
        self._publisher = publisher
        self._loader = loader
        self._rule_processor = rule_processor

    def execute(self, config: RunConfig, *, ingest_only: bool = False) -> ImportResult:
        run_id = uuid.uuid4().hex
        active = self._publisher.active_run_id()
        if active is not None:
            self._results.set_state(
                active, "published"
            )  # repair metadata after a post-commit crash
        _LOG.info("run=%s phase=import", run_id)
        dataset: Dataset = self._loader(config.input_dir)
        imported = self._importer.import_snapshot(dataset, run_id)
        try:
            if ingest_only:
                return imported
            _LOG.info("run=%s phase=reconciliation", run_id)
            reconciliation = reconcile(dataset)
            reports = project_all(dataset, reconciliation, config.month)
            self._results.save(run_id, dataset, reconciliation, reports, imported.record_ids)
            contents = build_bundle(dataset, reconciliation, reports, run_id)
            if config.rules_path:
                if self._rule_processor is None:
                    raise RulesError("No rule compiler adapter is configured")
                _LOG.info("run=%s phase=rules", run_id)
                result = self._rule_processor.process(
                    dataset, reconciliation.resolutions, config.rules_path, config.rules_plan_path
                )
                self._results.save_rules(run_id, result, imported.record_ids)
                contents.update(standard_contents(result, config.month))
            validate_bundle(contents, dataset, reports, config.month)
            self._results.set_state(run_id, "validated")
            staged = self._publisher.prepare(
                contents,
                run_id,
                {
                    "input_hashes": dict(dataset.file_hashes),
                    "engine_version": engine_version(),
                    "months": [report.month for report in reports],
                },
            )
            self._results.set_state(run_id, "ready")
            self._publisher.commit(staged)
            self._results.set_state(run_id, "published")
            _LOG.info(
                "run=%s phase=published links=%s exceptions=%s",
                run_id,
                len(reconciliation.links),
                len(reconciliation.exceptions),
            )
            return imported
        except Exception as error:
            if self._publisher.active_run_id() != run_id:
                self._results.set_state(run_id, "failed", type(error).__name__)
            raise
