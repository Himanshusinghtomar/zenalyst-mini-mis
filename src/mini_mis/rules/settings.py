"""Provider configuration and explicit local environment-file loading."""

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from mini_mis.domain.errors import InputError, RulesError

_DEFAULTS = {
    "nvidia": ("https://integrate.api.nvidia.com/v1", "nvidia/nemotron-3.5-super-vl-120b-a12b"),
    "freeai": ("https://www.freeai.com/api/v1", "auto/coding:free"),
}


def load_environment_file(path: Path) -> None:
    """Read simple KEY=value settings as data, without evaluating shell expressions."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as error:
        raise InputError(f"Cannot read environment file: {path.name}") from error
    allowed = {
        "MIS_MODEL_PROVIDER",
        "MIS_MODEL_BASE_URL",
        "MIS_MODEL_NAME",
        "MIS_MODEL_API_KEY",
        "MIS_MODEL_TIMEOUT_SECONDS",
        "MIS_MODEL_MAX_TOKENS",
        "NVIDIA_API_KEY",
    }
    pending = {}
    for number, line in enumerate(lines, 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        name, separator, value = line.partition("=")
        name = name.strip()
        if not separator or name not in allowed:
            raise InputError(f"Environment file line {number}: unsupported setting name")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if any(character in value for character in ("\x00", "\r", "\n")):
            raise InputError(f"Environment file line {number}: invalid value")
        pending[name] = value
    for name, value in pending.items():
        os.environ.setdefault(name, value)


@dataclass(frozen=True)
class ProviderSettings:
    provider: str
    base_url: str
    model: str
    api_key: str = field(repr=False)
    timeout_seconds: int = 180
    max_tokens: int = 16384

    @classmethod
    def from_environment(cls) -> "ProviderSettings":
        provider = os.environ.get("MIS_MODEL_PROVIDER", "nvidia").lower()
        if provider not in (*_DEFAULTS, "compatible"):
            raise RulesError("MIS_MODEL_PROVIDER must be nvidia, freeai or compatible")
        default_base, default_model = _DEFAULTS.get(provider, ("", ""))
        base = os.environ.get("MIS_MODEL_BASE_URL", default_base).rstrip("/")
        model = os.environ.get("MIS_MODEL_NAME", default_model)
        parsed = urlsplit(base)
        if (
            parsed.scheme != "https"
            or not parsed.netloc
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
        ):
            raise RulesError("Model base URL must be an HTTPS API URL without credentials or query")
        if provider in _DEFAULTS and parsed.netloc != urlsplit(default_base).netloc:
            raise RulesError("Use provider=compatible to explicitly select a different API host")
        if not model or not re.fullmatch(r"[A-Za-z0-9_./:+-]+", model):
            raise RulesError("Model name is missing or invalid")
        try:
            timeout = int(os.environ.get("MIS_MODEL_TIMEOUT_SECONDS", "180"))
            maximum = int(os.environ.get("MIS_MODEL_MAX_TOKENS", "16384"))
        except ValueError as error:
            raise RulesError("Model timeout and token limit must be integers") from error
        if not 1 <= timeout <= 600 or not 256 <= maximum <= 32768:
            raise RulesError("Model timeout or token limit is outside the supported range")
        key = os.environ.get("MIS_MODEL_API_KEY", "")
        if provider == "nvidia" and not key:
            key = os.environ.get("NVIDIA_API_KEY", "")
        return cls(provider, base, model, key, timeout, maximum)

    @property
    def identity(self) -> dict[str, str]:
        """Only non-secret settings participate in plan cache identity and provenance."""
        return {"provider": self.provider, "base_url": self.base_url, "model": self.model}
