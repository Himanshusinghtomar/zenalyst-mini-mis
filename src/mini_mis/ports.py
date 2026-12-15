"""Narrow external boundaries used by the application service, independent of adapters."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from mini_mis.domain.models import Dataset, MonthlyReport, Reconciliation, RecordKey, Resolution
from mini_mis.domain.rules import RuleResult


@dataclass(frozen=True)
class ImportResult:
    run_id: str
    new_records: int
    reused_records: int
    record_ids: Mapping[RecordKey, int]


@dataclass(frozen=True)
class StagedBundle:
    run_id: str
    directory: Path
    filenames: tuple[str, ...]


class SnapshotImporter(Protocol):
    def import_snapshot(self, dataset: Dataset, run_id: str) -> ImportResult: ...


class RunResultStore(Protocol):
    def save(
        self,
        run_id: str,
        dataset: Dataset,
        reconciliation: Reconciliation,
        reports: tuple[MonthlyReport, ...],
        record_ids: Mapping[RecordKey, int],
    ) -> None: ...

    def set_state(self, run_id: str, state: str, error_code: str | None = None) -> None: ...

    def save_rules(
        self,
        run_id: str,
        result: RuleResult,
        record_ids: Mapping[RecordKey, int],
    ) -> None: ...


class BundlePublisher(Protocol):
    def prepare(
        self,
        contents: Mapping[str, str],
        run_id: str,
        metadata: Mapping[str, object],
    ) -> StagedBundle: ...

    def commit(self, bundle: StagedBundle) -> None: ...

    def active_run_id(self) -> str | None: ...


class RulePlanGenerator(Protocol):
    @property
    def identity(self) -> Mapping[str, str]: ...

    def generate(
        self,
        rules_text: str,
        party_master: tuple[Mapping[str, str], ...],
        schema: Mapping[str, object],
    ) -> Mapping[str, object]: ...


class PlanCache(Protocol):
    def read(self, cache_key: str) -> Mapping[str, object] | None: ...

    def write(self, cache_key: str, envelope: Mapping[str, object]) -> None: ...


class RuleProcessor(Protocol):
    def process(
        self,
        dataset: Dataset,
        resolutions: Mapping[RecordKey, Resolution],
        rules_path: Path,
        reviewed_plan: Path | None = None,
    ) -> RuleResult: ...
