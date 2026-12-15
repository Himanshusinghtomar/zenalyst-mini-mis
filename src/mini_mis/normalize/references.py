"""Separate reference identity evidence from strict mentions retained in bonus output."""

import re

from mini_mis.domain.errors import RulesError
from mini_mis.domain.models import Invoice, Transaction

_MENTION = re.compile(r"\b([A-Za-z][A-Za-z0-9]*?)[/-]?(\d+)(?:/(\d{2}-\d{2}))?\b")


def reference_parts(invoice: Invoice) -> dict[str, str]:
    reference = invoice.reference_raw
    sale = re.fullmatch(r"INV[- /]*(\d+)", reference, flags=re.I)
    purchase = re.fullmatch(r"([A-Za-z0-9]+)[/-]([0-9]+)(?:/(\d{2}-\d{2}))?", reference)
    if sale:
        return {"prefix": "INV", "number": sale[1], "year": "", "reference": reference}
    if purchase:
        fiscal_year = (
            invoice.txn_date.year if invoice.txn_date.month >= 4 else invoice.txn_date.year - 1
        )
        return {
            "prefix": purchase[1],
            "number": purchase[2],
            "year": purchase[3] or f"{fiscal_year % 100:02d}-{(fiscal_year + 1) % 100:02d}",
            "reference": reference,
        }
    raise RulesError("Cannot format a SAP reference outside the supported canonical forms")


def valid_explicit_mention(invoice: Invoice, transaction: Transaction) -> bool:
    """Retain bare resolved numbers, while rejecting explicit prefix/year conflicts."""
    if isinstance(transaction, Invoice):
        return True
    parts = reference_parts(invoice)
    mentions = [
        match for match in _MENTION.finditer(transaction.search_text) if match[2] == parts["number"]
    ]
    if not mentions:
        return True  # the party-scoped resolver already supported a bare reference number
    return any(
        match[1].casefold() == parts["prefix"].casefold()
        and (match[3] is None or match[3] == parts["year"])
        for match in mentions
    )
