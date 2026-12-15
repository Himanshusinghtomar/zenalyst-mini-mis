"""Publish complete immutable generations with one POSIX pointer change."""

import hashlib
import json
import os
import re
from collections.abc import Mapping
from pathlib import Path

from mini_mis.domain.errors import StorageError
from mini_mis.ports import StagedBundle

_REQUIRED = {"matches.csv", "exceptions.csv", "mis_summary.json", "dashboard.html"}
_PUBLIC = _REQUIRED | {"standard_records.csv", "compiled_rules.json"}


def _sync_directory(directory: Path) -> None:
    descriptor = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


class FileBundlePublisher:
    def __init__(self, output_dir: Path) -> None:
        self._output = output_dir.resolve()

    def active_run_id(self) -> str | None:
        pointer = self._output / "current"
        if not pointer.is_symlink() and not pointer.exists():
            return None
        if not pointer.is_symlink() or pointer.resolve().parent != self._output / "generations":
            raise StorageError("Output current pointer is not a managed generation")
        try:
            manifest = json.loads((pointer / "manifest.json").read_text())
        except (OSError, ValueError) as error:
            raise StorageError("Active generation manifest is missing or invalid") from error
        if manifest.get("application") != "mini-mis":
            raise StorageError("Existing output belongs to another application")
        for name, expected_hash in manifest["files"].items():
            if Path(name).name != name:
                raise StorageError("Unsafe path in active generation manifest")
            if hashlib.sha256((pointer / name).read_bytes()).hexdigest() != expected_hash:
                raise StorageError(f"Active generation has changed unexpectedly: {name}")
        return manifest["run_id"]

    def _check_public_paths(self) -> None:
        self._output.mkdir(parents=True, exist_ok=True, mode=0o700)
        generations = self._output / "generations"
        if generations.is_symlink() or (generations.exists() and not generations.is_dir()):
            raise StorageError("Output generations must be a local managed directory")
        for name in _PUBLIC | {"manifest.json"}:
            path = self._output / name
            if path.is_symlink():
                if os.readlink(path) != f"current/{name}":
                    raise StorageError(f"Output symlink is not managed by Mini MIS: {name}")
            elif path.exists():
                raise StorageError(f"Refusing to replace an existing unmanaged output file: {name}")
        self.active_run_id()

    def prepare(
        self,
        contents: Mapping[str, str],
        run_id: str,
        metadata: Mapping[str, object],
    ) -> StagedBundle:
        if not re.fullmatch(r"[a-zA-Z0-9-]+", run_id):
            raise StorageError("Invalid generation ID")
        if not _REQUIRED.issubset(contents) or not set(contents).issubset(_PUBLIC):
            raise StorageError("Generation does not have the required output file set")
        self._check_public_paths()
        directory = self._output / "generations" / f".staging-{run_id}"
        directory.mkdir(parents=True, exist_ok=False)
        hashes = {}
        for name, text in sorted(contents.items()):
            payload = text.encode("utf-8")
            with (directory / name).open("xb") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            hashes[name] = hashlib.sha256(payload).hexdigest()
        manifest = {
            "application": "mini-mis",
            "schema_version": 1,
            **metadata,
            "run_id": run_id,
            "files": hashes,
        }
        with (directory / "manifest.json").open("x") as handle:
            json.dump(manifest, handle, indent=2, sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())
        _sync_directory(directory)
        return StagedBundle(run_id, directory, tuple(sorted(contents)))

    def commit(self, bundle: StagedBundle) -> None:
        """Switch visibility only after every immutable file has reached stable storage."""
        final_directory = bundle.directory.parent / bundle.run_id
        bundle.directory.rename(final_directory)
        _sync_directory(final_directory.parent)
        for name in set(bundle.filenames) | {
            "manifest.json",
            "standard_records.csv",
            "compiled_rules.json",
        }:
            target = self._output / name
            if not target.is_symlink():
                target.symlink_to(f"current/{name}")
        pending = self._output / f".current-{bundle.run_id}"
        pending.symlink_to(f"generations/{bundle.run_id}")
        os.replace(pending, self._output / "current")
        _sync_directory(self._output)
