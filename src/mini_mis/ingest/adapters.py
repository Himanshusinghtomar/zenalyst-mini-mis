"""Source-specific CSV contracts. Each adapter converts one row into a typed fact."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from types import MappingProxyType

from mini_mis.domain.dates import parse_date
from mini_mis.domain.errors import InputError
from mini_mis.domain.models import (
    BankLine,
    Direction,
    Invoice,
    RecordKey,
    Source,
    Transaction,
    Voucher,
)
from mini_mis.domain.money import parse_money

Row = Mapping[str, str]


def _required(row: Row, field: str) -> str:
    value = row[field].strip()
    if not value:
        raise InputError(f"Required field is blank: {field}")
    return value


def _movement(row: Row, incoming_field: str, outgoing_field: str) -> tuple[Direction, int]:
    incoming, outgoing = row[incoming_field].strip(), row[outgoing_field].strip()
    if bool(incoming) == bool(outgoing):
        raise InputError("Exactly one of Debit or Credit must be populated")
    amount = parse_money(incoming or outgoing)
    if amount <= 0:
        raise InputError("Transaction amount must be positive")
    return (Direction.IN if incoming else Direction.OUT), amount


def parse_invoice(row: Row, row_number: int) -> Invoice:
    kind = _required(row, "Document Type")
    if kind not in ("Sales", "Purchase"):
        raise InputError(f"Unsupported SAP document type: {kind!r}")
    net, gst, gross = (
        parse_money(row[name]) for name in ("Net Amount", "GST Amount", "Gross Amount")
    )
    if gross <= 0 or net + gst != gross:
        raise InputError(
            "Invoice requires positive gross and Net Amount + GST Amount = Gross Amount"
        )
    return Invoice(
        key=RecordKey(Source.SAP, _required(row, "Document No")),
        txn_date=parse_date(row["Posting Date"].strip(), "sap"),
        direction=Direction.IN if kind == "Sales" else Direction.OUT,
        amount_paise=gross,
        party_text=_required(row, "Customer/Vendor Name"),
        narration="",
        reference_raw=row["Reference"].strip(),
        row_number=row_number,
        party_id=_required(row, "Customer/Vendor ID"),
        document_type=kind,
        net_paise=net,
        gst_paise=gst,
        due_date=parse_date(row["Due Date"].strip(), "sap"),
    )


def parse_voucher(row: Row, row_number: int) -> Voucher:
    kind = _required(row, "Voucher Type")
    if kind not in ("Receipt", "Payment", "Journal"):
        raise InputError(f"Unsupported Tally voucher type: {kind!r}")
    direction, amount = _movement(row, "Debit", "Credit")
    if (kind == "Receipt" and direction is Direction.OUT) or (
        kind == "Payment" and direction is Direction.IN
    ):
        raise InputError(f"{kind} has contradictory Debit/Credit direction")
    return Voucher(
        key=RecordKey(Source.TALLY, _required(row, "Voucher No")),
        txn_date=parse_date(row["Date"].strip(), "tally"),
        direction=direction,
        amount_paise=amount,
        party_text=row["Party Ledger"].strip(),
        narration=row["Narration"].strip(),
        reference_raw="",
        row_number=row_number,
        voucher_type=kind,
    )


def parse_bank_line(row: Row, row_number: int) -> BankLine:
    direction, amount = _movement(row, "Credit", "Debit")
    return BankLine(
        key=RecordKey(Source.BANK, _required(row, "Txn ID")),
        txn_date=parse_date(row["Txn Date"].strip(), "bank"),
        direction=direction,
        amount_paise=amount,
        party_text="",
        narration=row["Description"].strip(),
        reference_raw=row["Ref / Cheque No"].strip(),
        row_number=row_number,
        value_date=parse_date(row["Value Date"].strip(), "bank"),
        balance_paise=parse_money(row["Balance"], allow_negative=True),
    )


@dataclass(frozen=True)
class CsvAdapter:
    source: Source
    filename: str
    headers: tuple[str, ...]
    parser: Callable[[Row, int], Transaction]


ADAPTERS = (
    CsvAdapter(
        Source.SAP,
        "sap_invoices.csv",
        (
            "Posting Date",
            "Document No",
            "Document Type",
            "Customer/Vendor ID",
            "Customer/Vendor Name",
            "Reference",
            "Net Amount",
            "GST Amount",
            "Gross Amount",
            "Due Date",
        ),
        parse_invoice,
    ),
    CsvAdapter(
        Source.TALLY,
        "tally_vouchers.csv",
        (
            "Date",
            "Voucher Type",
            "Voucher No",
            "Party Ledger",
            "Narration",
            "Debit",
            "Credit",
        ),
        parse_voucher,
    ),
    CsvAdapter(
        Source.BANK,
        "bank_statement.csv",
        (
            "Txn Date",
            "Value Date",
            "Description",
            "Ref / Cheque No",
            "Debit",
            "Credit",
            "Balance",
            "Txn ID",
        ),
        parse_bank_line,
    ),
)
ADAPTER_BY_SOURCE = MappingProxyType({adapter.source: adapter for adapter in ADAPTERS})
