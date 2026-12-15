"""Developer-only field comparison for bonus standard records; never used during production runs."""

import argparse
import csv
import json
from pathlib import Path

from mini_mis.reporting.exports import STANDARD_COLUMNS


def _read(path: Path, month: str) -> dict[tuple[str, str], dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != list(STANDARD_COLUMNS):
            raise ValueError(f"Invalid standard-record header in {path.name}")
        result = {}
        for row in reader:
            if not row["txn_date"].startswith(month + "-"):
                continue
            key = (row["source"], row["source_id"])
            if key in result:
                raise ValueError(f"Repeated source identity in {path.name}")
            result[key] = row
        return result


def compare(actual_path: Path, expected_path: Path, month: str) -> dict:
    actual, expected = _read(actual_path, month), _read(expected_path, month)
    fields = {field: 0 for field in STANDARD_COLUMNS}
    differences = []
    exact_rows = 0
    for key in sorted(expected):
        if key not in actual:
            continue
        row_exact = True
        for field in STANDARD_COLUMNS:
            if actual[key][field] == expected[key][field]:
                fields[field] += 1
            else:
                row_exact = False
                differences.append(
                    {
                        "source": key[0],
                        "source_id": key[1],
                        "field": field,
                        "actual": actual[key][field],
                        "expected": expected[key][field],
                    }
                )
        exact_rows += row_exact
    total_fields = len(expected) * len(STANDARD_COLUMNS)
    return {
        "month": month,
        "actual_rows": len(actual),
        "expected_rows": len(expected),
        "exact_rows": exact_rows,
        "missing_records": sorted(set(expected) - set(actual)),
        "extra_records": sorted(set(actual) - set(expected)),
        "matching_fields": sum(fields.values()),
        "total_fields": total_fields,
        "field_accuracy": sum(fields.values()) / total_fields if total_fields else 1,
        "per_field_matching_rows": fields,
        "differences": differences,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare bonus records field by field")
    parser.add_argument("--actual", type=Path, required=True)
    parser.add_argument("--expected", type=Path, required=True)
    parser.add_argument("--month", default="2026-07")
    parser.add_argument("--report", type=Path)
    arguments = parser.parse_args()
    result = compare(arguments.actual, arguments.expected, arguments.month)
    if arguments.report:
        arguments.report.parent.mkdir(parents=True, exist_ok=True)
        arguments.report.write_text(json.dumps(result, indent=2) + "\n")
    display = {key: value for key, value in result.items() if key != "differences"}
    display["differences_sample"] = result["differences"][:15]
    print(json.dumps(display, indent=2))
    return (
        0
        if not result["differences"]
        and not result["missing_records"]
        and not result["extra_records"]
        else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())
