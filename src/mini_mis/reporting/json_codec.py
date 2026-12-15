"""Serialize Decimal money as JSON number literals without passing through float."""

import json
from collections.abc import Mapping
from decimal import Decimal


def dumps(value: object, level: int = 0) -> str:
    """A deliberately small JSON writer for the application's explicitly typed payloads."""
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError("Non-finite JSON number")
        return format(value, ".2f")
    if value is None or isinstance(value, (str, bool, int)):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(dumps(item, level + 1) for item in value) + "]"
    if isinstance(value, Mapping):
        padding, closing = "  " * (level + 1), "  " * level
        members = [
            json.dumps(str(key), ensure_ascii=False) + ": " + dumps(value[key], level + 1)
            for key in sorted(value)
        ]
        return "{\n" + ",\n".join(padding + member for member in members) + "\n" + closing + "}"
    raise TypeError(f"Unsupported JSON payload type: {type(value).__name__}")
