"""Search text and operating-entry recognition; original source text is never replaced."""

import re
import unicodedata

_ABBREVIATIONS = {
    "edu": "educational",
    "comm": "commercial",
    "dev": "developers",
    "oa": "owners association",
    "rmc": "ready mix concrete",
    "labs": "laboratories",
    "painters": "painting",
    "diesels": "diesel",
    "saikrupa": "sai krupa",
}
_STOP_WORDS = {"pvt", "private", "ltd", "limited", "llp", "and", "co", "sri", "shree", "p"}


def normalize_name(text: str) -> str:
    words = re.findall(r"[a-z0-9]+", unicodedata.normalize("NFKC", text).casefold())
    expanded = " ".join(_ABBREVIATIONS.get(word, word) for word in words)
    return " ".join(word for word in expanded.split() if word not in _STOP_WORDS)


def counterparty_text(text: str) -> str:
    """Remove transfer routing prefixes while retaining potentially useful party text."""
    text = re.sub(r"^(?:RTGS|NEFT)\s+(?:CR|DR)-[A-Z0-9]+-", "", text, flags=re.I)
    text = re.sub(r"^(?:CHQ PAID|CLG CR)-\d+-", "", text, flags=re.I)
    text = re.sub(
        r"\b(?:INV[- /]*\d+|[A-Z]{2,8}[-/]\d{2,}(?:/\d{2}-\d{2})?|[A-Z]{2,8}\d{2,})",
        "",
        text,
        flags=re.I,
    )
    return re.sub(r"\b(?:PART|\d+)\b", "", text, flags=re.I)


def operating_kind(text: str) -> str | None:
    """Recognize non-SAP bank-book operations before attempting party matching."""
    upper = text.upper()
    checks = (
        (r"\b(?:CHGS|CHARGES)\b", "bank_charges"),
        (r"INTEREST|\bFD INT\b", "interest"),
        (r"SALARIES|SALARY|BULK SAL", "payroll"),
        (r"\bTDS\b.*PAYABLE|\bTAX PMT\b|\bCBDT\b", "tds"),
        (r"\bPF\b.*PAYABLE|\bEPFO\b|\bESI\b", "pf_esi"),
        (r"GST ELECTRONIC|\bGST PMT\b", "gst"),
        (r"\bRENT\b", "rent"),
        (r"\bLOAN\b|\bEMI\b", "loan"),
    )
    return next((kind for pattern, kind in checks if re.search(pattern, upper)), None)
