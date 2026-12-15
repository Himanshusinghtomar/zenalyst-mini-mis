"""Read an authoritative folder snapshot; answer keys and archives are never discovered."""

import csv
import hashlib
import io
import json
import logging
from decimal import Decimal
from pathlib import Path
from types import MappingProxyType

from mini_mis.domain.dates import parse_date
from mini_mis.domain.errors import InputError
from mini_mis.domain.models import BankLine, Dataset, Invoice, OpeningBalance, ParsedRow, Voucher
from mini_mis.domain.money import parse_money
from mini_mis.ingest.adapters import ADAPTERS, CsvAdapter

_LOG = logging.getLogger(__name__)


def _read_bytes(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except OSError as error:
        raise InputError(f"Cannot read required input {path.name}: {error.strerror}") from error


def _read_csv(payload: bytes, adapter: CsvAdapter) -> tuple[ParsedRow, ...]:
    try:
        text = payload.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise InputError(f"{adapter.filename}: expected UTF-8 text") from error
    reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
    if reader.fieldnames is None or len(reader.fieldnames) != len(set(reader.fieldnames)):
        raise InputError(f"{adapter.filename}: missing or duplicate header fields")
    missing = set(adapter.headers) - set(reader.fieldnames)
    if missing:
        raise InputError(f"{adapter.filename}: missing columns: {', '.join(sorted(missing))}")
    extra = set(reader.fieldnames) - set(adapter.headers)
    if extra:
        _LOG.warning("%s: retaining additional columns: %s", adapter.filename, sorted(extra))
    rows, identities = [], set()
    try:
        for row_number, raw in enumerate(reader, 1):
            if None in raw or any(value is None for value in raw.values()):
                raise InputError("CSV row has a different number of fields than its header")
            transaction = adapter.parser(raw, row_number)
            if transaction.key in identities:
                raise InputError(f"Repeated source ID within the file: {transaction.key.source_id}")
            identities.add(transaction.key)
            rows.append(ParsedRow(transaction, MappingProxyType(dict(raw))))
    except (InputError, csv.Error) as error:
        raise InputError(f"{adapter.filename}, CSV line {reader.line_num}: {error}") from error
    return tuple(rows)


def _read_opening(payload: bytes) -> OpeningBalance:
    try:
        data = json.loads(payload, parse_float=Decimal)
        return OpeningBalance(
            parse_date(data["as_of"], "opening"),
            parse_money(str(data["tally_bank_ledger_opening_balance"]), allow_negative=True),
            parse_money(str(data["bank_statement_opening_balance"]), allow_negative=True),
        )
    except (KeyError, TypeError, ValueError, InputError) as error:
        raise InputError(f"opening_balances.json: {error}") from error


def _validate_bank_continuity(lines: tuple[BankLine, ...], opening: OpeningBalance) -> None:
    previous_balance, previous_date = opening.bank_paise, opening.as_of
    for line in lines:
        if line.txn_date < previous_date:
            raise InputError(f"{line.key}: bank statement is not in chronological source order")
        expected = previous_balance + line.direction.sign * line.amount_paise
        if expected != line.balance_paise:
            raise InputError(f"{line.key}: running bank balance does not agree with movement")
        previous_balance, previous_date = line.balance_paise, line.txn_date


def load_dataset(input_dir: Path) -> Dataset:
    """Load only allowlisted files, preserving exact source rows and statement order."""
    payloads = {adapter.filename: _read_bytes(input_dir / adapter.filename) for adapter in ADAPTERS}
    payloads["opening_balances.json"] = _read_bytes(input_dir / "opening_balances.json")
    rows = tuple(
        row for adapter in ADAPTERS for row in _read_csv(payloads[adapter.filename], adapter)
    )
    opening = _read_opening(payloads["opening_balances.json"])
    invoices = tuple(row.transaction for row in rows if isinstance(row.transaction, Invoice))
    vouchers = tuple(row.transaction for row in rows if isinstance(row.transaction, Voucher))
    bank_lines = tuple(row.transaction for row in rows if isinstance(row.transaction, BankLine))
    _validate_bank_continuity(bank_lines, opening)
    if any(voucher.txn_date < opening.as_of for voucher in vouchers):
        raise InputError("Tally includes movements before the opening-balance date")
    parties = {}
    for invoice in invoices:
        identity = (invoice.party_text, invoice.document_type)
        if invoice.party_id in parties and parties[invoice.party_id] != identity:
            raise InputError(f"Conflicting SAP party master: {invoice.party_id}")
        parties[invoice.party_id] = identity
    hashes = MappingProxyType(
        {name: hashlib.sha256(data).hexdigest() for name, data in payloads.items()}
    )
    return Dataset(invoices, vouchers, bank_lines, opening, rows, hashes)
