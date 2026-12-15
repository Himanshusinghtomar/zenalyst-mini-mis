"""Exact money conversion. Business calculations always use integer paise."""

import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from mini_mis.domain.errors import InputError

_GROUPED_AMOUNT = re.compile(
    r"-?(?:\d+|\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})*,\d{3})(?:\.\d{1,2})?\Z"
)


def parse_money(text: str, *, allow_negative: bool = False) -> int:
    """Parse valid ungrouped, Indian-grouped or international-grouped rupees."""
    value = text.strip()
    if not _GROUPED_AMOUNT.fullmatch(value):
        raise InputError(f"Invalid rupee amount: {text!r}")
    try:
        amount = Decimal(value.replace(",", ""))
    except InvalidOperation as error:
        raise InputError(f"Invalid rupee amount: {text!r}") from error
    if amount < 0 and not allow_negative:
        raise InputError(f"Negative transaction amount is unsupported: {text!r}")
    paise = int(amount * 100)
    if abs(paise) > 2**63 - 1:
        raise InputError("Amount exceeds SQLite's integer range")
    return paise


def format_money(paise: int) -> str:
    """Return a canonical decimal literal without a binary-float conversion."""
    sign = "-" if paise < 0 else ""
    rupees, fraction = divmod(abs(paise), 100)
    return f"{sign}{rupees}.{fraction:02d}"


def cash_after_tds(net_paise: int, gross_paise: int, rate: Decimal) -> int:
    """Withholding rounds to a whole rupee, as illustrated by the assignment."""
    withholding = (Decimal(net_paise) / 100 * rate).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return gross_paise - int(withholding * 100)
