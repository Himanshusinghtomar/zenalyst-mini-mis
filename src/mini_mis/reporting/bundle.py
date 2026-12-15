"""Produce deterministic scorer files and the dashboard from a shared run projection."""

import csv
import io
from collections.abc import Mapping

from mini_mis.domain.models import Dataset, MonthlyReport, Reconciliation
from mini_mis.reporting.dashboard import render_dashboard
from mini_mis.reporting.exports import EXCEPTION_COLUMNS, MATCH_COLUMNS, exception_rows, match_rows
from mini_mis.reporting.json_codec import dumps


def csv_text(columns: tuple[str, ...], rows: list[Mapping[str, object]]) -> str:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


def build_bundle(
    dataset: Dataset,
    reconciliation: Reconciliation,
    reports: tuple[MonthlyReport, ...],
    run_id: str,
) -> dict[str, str]:
    matches = match_rows(dataset, reconciliation, {report.month for report in reports})
    return {
        "matches.csv": csv_text(MATCH_COLUMNS, matches),
        "exceptions.csv": csv_text(EXCEPTION_COLUMNS, exception_rows(reports)),
        "mis_summary.json": dumps({report.month: report.summary for report in reports}) + "\n",
        "dashboard.html": render_dashboard(reports, matches, run_id),
    }
