"""Content-addressed local plan cache, outside Git and independently validated on reuse."""

import json
import os
import uuid
from collections.abc import Mapping
from pathlib import Path

from mini_mis.domain.errors import RulesError


class FilePlanCache:
    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def read(self, cache_key: str) -> Mapping[str, object] | None:
        path = self._directory / (cache_key + ".json")
        if not path.exists():
            return None
        try:
            value = json.loads(path.read_text())
        except (OSError, ValueError) as error:
            raise RulesError(
                "Cached rules plan cannot be read; inspect or remove that cache entry"
            ) from error
        if not isinstance(value, dict):
            raise RulesError("Cached rules plan must be an object")
        return value

    def write(self, cache_key: str, envelope: Mapping[str, object]) -> None:
        self._directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        temporary = self._directory / f".{uuid.uuid4().hex}.tmp"
        try:
            descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(descriptor, "w") as handle:
                json.dump(dict(envelope), handle, indent=2, ensure_ascii=False, sort_keys=True)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, self._directory / (cache_key + ".json"))
        finally:
            temporary.unlink(missing_ok=True)
