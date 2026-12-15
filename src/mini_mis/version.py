"""Identify the actual local build, including uncommitted development changes."""

import hashlib
from functools import cache
from pathlib import Path

APP_VERSION = "0.1.0"


@cache
def engine_version() -> str:
    package = Path(__file__).resolve().parent
    fingerprint = hashlib.sha256()
    for resource in sorted(package.rglob("*")):
        if resource.is_file() and resource.suffix in (".py", ".sql", ".html", ".css", ".js"):
            fingerprint.update(str(resource.relative_to(package)).encode())
            fingerprint.update(resource.read_bytes())
    return f"{APP_VERSION}+{fingerprint.hexdigest()[:12]}"
