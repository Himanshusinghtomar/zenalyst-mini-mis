"""The fixed nine-column bonus interface and inspectable non-secret plan sidecar."""

import json

from mini_mis.domain.money import format_money
from mini_mis.domain.rules import RuleResult, StandardRecord
from mini_mis.reporting.bundle import csv_text
from mini_mis.reporting.exports import STANDARD_COLUMNS


def standard_row(record: StandardRecord) -> dict[str, str]:
    return dict(
        zip(
            STANDARD_COLUMNS,
            (
                record.key.source,
                record.key.source_id,
                record.txn_date,
                record.party_id,
                record.direction,
                format_money(record.amount_paise),
                record.category,
                record.reference,
                record.flags,
            ),
            strict=True,
        )
    )


def standard_contents(result: RuleResult, month: str | None = None) -> dict[str, str]:
    rows = [
        standard_row(record)
        for record in result.records
        if month is None or record.txn_date[:7] == month
    ]
    return {
        "standard_records.csv": csv_text(STANDARD_COLUMNS, rows),
        "compiled_rules.json": json.dumps(
            result.compiled.envelope(), indent=2, sort_keys=True, ensure_ascii=False
        )
        + "\n",
    }
