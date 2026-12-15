"""Optional rule-standardization service, independent of reconciliation allocations."""

from collections.abc import Mapping
from pathlib import Path

from mini_mis.domain.models import Dataset, RecordKey, Resolution
from mini_mis.domain.rules import RuleResult
from mini_mis.rules.compiler import RuleCompiler
from mini_mis.rules.executor import PlanExecutor


class CompiledRulesEngine:
    def __init__(self, compiler: RuleCompiler, executor: PlanExecutor | None = None) -> None:
        self._compiler = compiler
        self._executor = executor or PlanExecutor()

    def process(
        self,
        dataset: Dataset,
        resolutions: Mapping[RecordKey, Resolution],
        rules_path: Path,
        reviewed_plan: Path | None = None,
    ) -> RuleResult:
        compiled = self._compiler.compile(rules_path, dataset, reviewed_plan)
        return RuleResult(compiled, self._executor.execute(compiled, dataset, resolutions))
