"""Immutable financial facts and decisions shared by application components."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import StrEnum


class Source(StrEnum):
    SAP = "sap"
    TALLY = "tally"
    BANK = "bank"


class Direction(StrEnum):
    IN = "in"
    OUT = "out"

    @property
    def sign(self) -> int:
        return 1 if self is Direction.IN else -1


class MatchType(StrEnum):
    EXACT = "exact"
    FUZZY = "fuzzy"
    REVIEW = "review"


@dataclass(frozen=True, order=True)
class RecordKey:
    source: Source
    source_id: str

    def __str__(self) -> str:
        return f"{self.source}:{self.source_id}"


@dataclass(frozen=True, kw_only=True)
class Transaction:
    key: RecordKey
    txn_date: date
    direction: Direction
    amount_paise: int
    party_text: str
    narration: str
    reference_raw: str
    row_number: int

    @property
    def search_text(self) -> str:
        return " ".join((self.party_text, self.narration, self.reference_raw))


@dataclass(frozen=True, kw_only=True)
class Invoice(Transaction):
    party_id: str
    document_type: str
    net_paise: int
    gst_paise: int
    due_date: date


@dataclass(frozen=True, kw_only=True)
class Voucher(Transaction):
    voucher_type: str


@dataclass(frozen=True, kw_only=True)
class BankLine(Transaction):
    value_date: date
    balance_paise: int


@dataclass(frozen=True)
class ParsedRow:
    transaction: Transaction
    raw: Mapping[str, str]


@dataclass(frozen=True)
class OpeningBalance:
    as_of: date
    book_paise: int
    bank_paise: int


@dataclass(frozen=True)
class Dataset:
    invoices: tuple[Invoice, ...]
    vouchers: tuple[Voucher, ...]
    bank_lines: tuple[BankLine, ...]
    opening: OpeningBalance
    raw_rows: tuple[ParsedRow, ...]
    file_hashes: Mapping[str, str]

    @property
    def transactions(self) -> tuple[Transaction, ...]:
        return self.invoices + self.vouchers + self.bank_lines


@dataclass(frozen=True)
class Resolution:
    party_id: str | None
    references: tuple[str, ...] = ()
    evidence: str = ""
    ambiguous: bool = False


@dataclass(frozen=True)
class Link:
    left: RecordKey
    right: RecordKey
    match_type: MatchType
    confidence: int  # integer millionths, not a probability
    left_cash_paise: int
    right_cash_paise: int
    rule_id: str
    reason: str


@dataclass(frozen=True)
class ExceptionRecord:
    key: RecordKey
    exception_type: str
    note: str
    related_key: RecordKey | None = None


@dataclass(frozen=True)
class Reconciliation:
    links: tuple[Link, ...]
    exceptions: tuple[ExceptionRecord, ...]
    cash_targets: Mapping[RecordKey, int]
    resolutions: Mapping[RecordKey, Resolution]
    duplicate_keys: frozenset[RecordKey] = field(default_factory=frozenset)
    tds_rates: Mapping[str, Decimal] = field(default_factory=dict)


@dataclass(frozen=True)
class MonthlyReport:
    month: str
    summary: Mapping[str, object]
    exceptions: tuple[ExceptionRecord, ...]
