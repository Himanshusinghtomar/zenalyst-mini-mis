"""Validate serialized interfaces before an output generation becomes visible."""

import csv
import io
import json
import re
from collections.abc import Mapping
from decimal import Decimal

from mini_mis.domain.errors import InvariantError
from mini_mis.domain.models import Dataset, MonthlyReport
from mini_mis.reporting.exports import EXCEPTION_COLUMNS, MATCH_COLUMNS, STANDARD_COLUMNS


def _rows(contents: str, columns: tuple[str, ...]) -> list[dict[str, str]]:
    reader = csv.DictReader(io.StringIO(contents))
    if reader.fieldnames != list(columns):
        raise InvariantError("Scorer CSV header does not match the required contract")
    return list(reader)


def validate_bundle(
    contents: Mapping[str, str],
    dataset: Dataset,
    reports: tuple[MonthlyReport, ...],
    selected_month: str | None = None,
) -> None:
    """Roundtrip the bytes-to-be-published, including dashboard/export value parity."""
    summary = json.loads(contents["mis_summary.json"], parse_float=Decimal)
    if summary != {report.month: dict(report.summary) for report in reports}:
        raise InvariantError("Serialized MIS differs from the calculated snapshot")
    identities = {
        (transaction.key.source, transaction.key.source_id) for transaction in dataset.transactions
    }
    pairs = set()
    matches = _rows(contents["matches.csv"], MATCH_COLUMNS)
    for row in matches:
        left = (row["left_source"], row["left_id"])
        right = (row["right_source"], row["right_id"])
        if left not in identities or right not in identities:
            raise InvariantError("Exported link references an unknown source ID")
        if (left[0], right[0]) not in (("sap", "tally"), ("tally", "bank")):
            raise InvariantError("Exported link has an unsupported source pair")
        if (left, right) in pairs:
            raise InvariantError("The same link occurs more than once in the export")
        pairs.add((left, right))
        if row["match_type"] not in ("exact", "fuzzy", "review") or not row["reason"]:
            raise InvariantError("Exported link lacks a valid type or reason")
        confidence = Decimal(row["confidence"])
        if not confidence.is_finite() or not 0 <= confidence <= 1:
            raise InvariantError("Link confidence must be between zero and one")
    exceptions = _rows(contents["exceptions.csv"], EXCEPTION_COLUMNS)
    seen = set()
    for row in exceptions:
        key = (row["source"], row["record_id"])
        if key not in identities or key in seen:
            raise InvariantError("Exception export has an unknown or repeated source record")
        if row["exception_type"] not in (
            "unmatched",
            "duplicate",
            "amount_mismatch",
            "needs_review",
        ):
            raise InvariantError("Exception export has an unsupported type")
        seen.add(key)
    embedded = re.search(
        r'<script id="mis-data" type="application/json">(.*?)</script>',
        contents["dashboard.html"],
        flags=re.S,
    )
    if embedded is None:
        raise InvariantError("Dashboard has no embedded snapshot")
    dashboard = json.loads(embedded[1], parse_float=Decimal)
    if {month: report["summary"] for month, report in dashboard["months"].items()} != summary:
        raise InvariantError("Dashboard MIS differs from JSON output")
    if dashboard["matches"] != matches:
        raise InvariantError("Dashboard trace differs from CSV output")

    if "standard_records.csv" in contents:
        standards = _rows(contents["standard_records.csv"], STANDARD_COLUMNS)
        expected_keys = {
            (row.key.source, row.key.source_id)
            for row in dataset.transactions
            if selected_month is None or row.txn_date.strftime("%Y-%m") == selected_month
        }
        keys = [(row["source"], row["source_id"]) for row in standards]
        if len(keys) != len(set(keys)) or set(keys) != expected_keys:
            raise InvariantError(
                "Standard records do not cover exactly the requested source records"
            )
        for row in standards:
            amount = Decimal(row["amount"])
            if not amount.is_finite() or amount <= 0 or amount.as_tuple().exponent != -2:
                raise InvariantError(
                    "Standard amounts require positive rupees with two decimal places"
                )
            for field in ("reference", "flags"):
                if row[field] and row[field].split(";") != sorted(set(row[field].split(";"))):
                    raise InvariantError(
                        "Standard references and flags must be sorted unique values"
                    )
