"""Small financial fixtures designed to describe behavior rather than mirror implementation."""

from datetime import date
from types import MappingProxyType

from mini_mis.domain.models import (
    BankLine,
    Dataset,
    Direction,
    Invoice,
    OpeningBalance,
    RecordKey,
    Source,
    Voucher,
)


def invoice(
    identifier="I1",
    *,
    party="C1",
    name="Alpha Estates",
    gross=11800,
    net=10000,
    reference="INV-101",
    day=date(2026, 6, 1),
):
    return Invoice(
        key=RecordKey(Source.SAP, identifier),
        txn_date=day,
        direction=Direction.IN,
        amount_paise=gross,
        party_text=name,
        narration="",
        reference_raw=reference,
        row_number=1,
        party_id=party,
        document_type="Sales",
        net_paise=net,
        gst_paise=gross - net,
        due_date=date(2026, 7, 1),
    )


def voucher(
    identifier="V1",
    *,
    amount=11600,
    name="Alpha Estates",
    narration="INV 101",
    day=date(2026, 7, 1),
    row=1,
    kind="Receipt",
    direction=Direction.IN,
):
    return Voucher(
        key=RecordKey(Source.TALLY, identifier),
        txn_date=day,
        direction=direction,
        amount_paise=amount,
        party_text=name,
        narration=narration,
        reference_raw="",
        row_number=row,
        voucher_type=kind,
    )


def bank(
    identifier="B1",
    *,
    amount=11600,
    text="Alpha Estates INV-101",
    day=date(2026, 7, 2),
    balance=11600,
    direction=Direction.IN,
):
    return BankLine(
        key=RecordKey(Source.BANK, identifier),
        txn_date=day,
        direction=direction,
        amount_paise=amount,
        party_text="",
        narration=text,
        reference_raw="",
        row_number=1,
        value_date=day,
        balance_paise=balance,
    )


def dataset(invoices=(), vouchers=(), banks=()):
    return Dataset(
        tuple(invoices),
        tuple(vouchers),
        tuple(banks),
        OpeningBalance(date(2026, 7, 1), 0, 0),
        (),
        MappingProxyType({}),
    )
