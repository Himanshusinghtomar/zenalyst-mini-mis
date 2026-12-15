"""Explicit source date formats and month boundaries, independent of machine locale."""

import calendar
import re
from datetime import date

from mini_mis.domain.errors import InputError

_MONTHS = {
    name.lower(): number
    for number, name in enumerate(
        ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"), 1
    )
}


def parse_date(text: str, source: str) -> date:
    """Parse source formats; Tally two-digit years explicitly mean 2000–2099."""
    try:
        if source == "sap" and re.fullmatch(r"\d{2}\.\d{2}\.\d{4}", text):
            day, month, year = map(int, text.split("."))
        elif source == "bank" and re.fullmatch(r"\d{2}/\d{2}/\d{4}", text):
            day, month, year = map(int, text.split("/"))
        elif source == "tally" and re.fullmatch(r"\d{1,2}-[A-Za-z]{3}-\d{2}", text):
            day_text, month_text, year_text = text.split("-")
            day, month, year = int(day_text), _MONTHS[month_text.lower()], 2000 + int(year_text)
        elif source in ("tally", "opening") and re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            return date.fromisoformat(text)
        else:
            raise ValueError("Unsupported source date format")
        return date(year, month, day)
    except (ValueError, KeyError) as error:
        raise InputError(f"Invalid {source} date: {text!r}") from error


def month_end(month: str) -> date:
    """Validate YYYY-MM and return its inclusive final date."""
    if not re.fullmatch(r"\d{4}-\d{2}", month):
        raise InputError(f"Expected YYYY-MM, received {month!r}")
    try:
        year, number = map(int, month.split("-"))
        return date(year, number, calendar.monthrange(year, number)[1])
    except ValueError as error:
        raise InputError(f"Invalid reporting month: {month!r}") from error


def reporting_months(start: date, end: date) -> tuple[str, ...]:
    months = []
    year, month = start.year, start.month
    while (year, month) <= (end.year, end.month):
        months.append(f"{year:04d}-{month:02d}")
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return tuple(months)
