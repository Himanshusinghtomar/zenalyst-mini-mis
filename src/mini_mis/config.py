"""Validated application settings; paths are supplied at runtime."""

import os
from dataclasses import dataclass
from pathlib import Path

from mini_mis.domain.dates import month_end
from mini_mis.domain.errors import InputError


@dataclass(frozen=True)
class RunConfig:
    input_dir: Path
    output_dir: Path
    state_dir: Path
    month: str | None = None
    rules_path: Path | None = None
    rules_plan_path: Path | None = None

    @classmethod
    def from_paths(
        cls,
        input_dir: Path,
        output_dir: Path,
        month: str | None = None,
        rules_path: Path | None = None,
        rules_plan_path: Path | None = None,
    ) -> "RunConfig":
        source, destination = input_dir.resolve(), output_dir.resolve()
        if not source.is_dir():
            raise InputError(f"Input directory does not exist: {source}")
        if source == destination or source.is_relative_to(destination):
            raise InputError("Output must not be the input directory or an ancestor of it")
        if month is not None:
            month_end(month)
        if rules_path is not None and not rules_path.is_file():
            raise InputError(f"Rules file does not exist: {rules_path}")
        if rules_plan_path is not None and (rules_path is None or not rules_plan_path.is_file()):
            raise InputError("--rules-plan requires --rules and an existing compiled-plan file")
        state = Path(os.environ.get("MIS_STATE_DIR", destination / ".state")).resolve()
        return cls(source, destination, state, month, rules_path, rules_plan_path)
