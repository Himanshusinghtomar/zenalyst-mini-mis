"""Developer-only comparison against supplied keys. Never imported by the production workflow."""

import argparse
import csv
import json
from decimal import Decimal
from pathlib import Path

from mini_mis.domain.models import RecordKey, Source
from mini_mis.ingest.loader import load_dataset


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def _f1(predicted: set, expected: set) -> dict[str, int | float]:
    true_positives = len(predicted & expected)
    denominator = len(predicted) + len(expected)
    return {
        "true_positives": true_positives,
        "false_positives": len(predicted - expected),
        "false_negatives": len(expected - predicted),
        "f1": 2 * true_positives / denominator if denominator else 1.0,
    }


def compare(input_dir: Path, output_dir: Path, reference_dir: Path, month: str) -> dict:
    dataset = load_dataset(input_dir)
    records = {transaction.key: transaction for transaction in dataset.transactions}

    def pair(row: dict) -> tuple[str, str]:
        return tuple(
            sorted(
                (
                    row["left_source"] + ":" + row["left_id"],
                    row["right_source"] + ":" + row["right_id"],
                )
            )
        )

    def in_month(row: dict) -> bool:
        left = RecordKey(Source(row["left_source"]), row["left_id"])
        right = RecordKey(Source(row["right_source"]), row["right_id"])
        endpoints = (right,) if left.source is Source.SAP else (left, right)
        return any(records[key].txn_date.strftime("%Y-%m") == month for key in endpoints)

    predicted = {
        pair(row)
        for row in _read_csv(output_dir / "matches.csv")
        if row["match_type"] != "review" and in_month(row)
    }
    expected = {pair(row) for row in _read_csv(reference_dir / "matches.csv")}
    predicted_exceptions = {
        (row["source"], row["record_id"], row["exception_type"])
        for row in _read_csv(output_dir / "exceptions.csv")
        if records[RecordKey(Source(row["source"]), row["record_id"])].txn_date.strftime("%Y-%m")
        == month
    }
    expected_exceptions = {
        (row["source"], row["record_id"], row["exception_type"])
        for row in _read_csv(reference_dir / "exceptions.csv")
    }
    actual_mis = json.loads((output_dir / "mis_summary.json").read_text(), parse_float=Decimal)[
        month
    ]
    expected_mis = json.loads(
        (reference_dir / "mis_summary.json").read_text(), parse_float=Decimal
    )[month]
    figures = {}
    for key, expected_value in expected_mis.items():
        actual = actual_mis[key]
        if key == "top_5_vendors":
            figures[key] = {
                "ordered_vendors_match": [v["vendor"] for v in actual]
                == [v["vendor"] for v in expected_value],
                "exact_values": actual == expected_value,
            }
        else:
            figures[key] = {
                "actual": str(actual),
                "expected": str(expected_value),
                "exact": actual == expected_value,
                "within_one_rupee": abs(actual - expected_value) <= 1,
            }
    return {
        "month": month,
        "links": _f1(predicted, expected),
        "exceptions": _f1(predicted_exceptions, expected_exceptions),
        "mis": figures,
        "missing_links": sorted(expected - predicted),
        "extra_links": sorted(predicted - expected),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare a run to a provided month reference")
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--reference", required=True, type=Path)
    parser.add_argument("--month", default="2026-07")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    result = compare(args.input, args.output, args.reference, args.month)
    text = json.dumps(result, indent=2)
    print(text)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(text + "\n")
    exact_mis = all(
        value.get("exact", value.get("exact_values", False)) for value in result["mis"].values()
    )
    return 0 if result["links"]["f1"] == result["exceptions"]["f1"] == 1 and exact_mis else 1


if __name__ == "__main__":
    raise SystemExit(main())
