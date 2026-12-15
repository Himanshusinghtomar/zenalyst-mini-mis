"""Render one self-contained offline view from the same snapshots used by exporters."""

from importlib.resources import files

from mini_mis.reporting.exports import exception_row
from mini_mis.reporting.json_codec import dumps
from mini_mis.reporting.monthly import MonthlyReport


def render_dashboard(reports: tuple[MonthlyReport, ...], matches: list[dict], run_id: str) -> str:
    payload = {
        "run_id": run_id,
        "months": {
            report.month: {
                "summary": report.summary,
                "exceptions": [exception_row(exception) for exception in report.exceptions],
            }
            for report in reports
        },
        "matches": matches,
    }
    serialized = (
        dumps(payload)
        .replace("<", "\\u003c")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )
    template = files("mini_mis").joinpath("reporting/dashboard.html").read_text()
    assets = files("mini_mis").joinpath("reporting")
    return (
        template.replace("__MIS_STYLES__", assets.joinpath("dashboard.css").read_text())
        .replace("__MIS_SCRIPT__", assets.joinpath("dashboard.js").read_text())
        .replace("__MIS_PAYLOAD__", serialized)
    )
