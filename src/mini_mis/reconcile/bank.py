"""Trace Tally cash to actual bank movement, including grouped journals and discrepancies."""

from collections import defaultdict
from collections.abc import Mapping

from mini_mis.domain.models import (
    BankLine,
    Dataset,
    Direction,
    ExceptionRecord,
    Link,
    MatchType,
    RecordKey,
    Resolution,
    Transaction,
    Voucher,
)
from mini_mis.domain.money import format_money
from mini_mis.domain.policy import DEFAULT_POLICY, ReconciliationPolicy
from mini_mis.normalize.text import operating_kind
from mini_mis.reconcile.ledger import AllocationLedger
from mini_mis.reconcile.subsets import unique_subset


def _link(voucher: Voucher, bank: BankLine, left: int, right: int, rule: str, exact: bool) -> Link:
    return Link(
        voucher.key,
        bank.key,
        MatchType.EXACT if exact else MatchType.FUZZY,
        1_000_000 if exact else 800_000,
        left,
        right,
        rule,
        f"{rule}: party/type, direction, date and cash evidence",
    )


def _compatible(
    voucher: Voucher,
    bank: BankLine,
    resolutions: Mapping[RecordKey, Resolution],
    policy: ReconciliationPolicy,
) -> bool:
    if voucher.direction != bank.direction:
        return False
    cheque = "cheque" in voucher.narration.casefold() or bank.narration.startswith(("CHQ", "CLG"))
    if abs((bank.txn_date - voucher.txn_date).days) > (
        policy.cheque_bank_window_days if cheque else policy.ordinary_bank_window_days
    ):
        return False
    voucher_party, bank_party = resolutions[voucher.key].party_id, resolutions[bank.key].party_id
    if voucher_party or bank_party:
        return voucher_party is not None and voucher_party == bank_party
    voucher_kind = operating_kind(voucher.party_text + " " + voucher.narration)
    return voucher_kind is not None and voucher_kind == operating_kind(bank.narration)


class BankCandidateIndex:
    """Block by economic identity and direction before testing dates and cash capacity."""

    def __init__(
        self,
        vouchers: list[Voucher],
        bank_lines: tuple[BankLine, ...],
        resolutions: Mapping[RecordKey, Resolution],
        policy: ReconciliationPolicy,
    ) -> None:
        self._resolutions, self._policy = resolutions, policy
        self._vouchers, self._banks = defaultdict(list), defaultdict(list)
        for voucher in vouchers:
            key = self._key(voucher)
            if key is not None:
                self._vouchers[key].append(voucher)
        for bank in bank_lines:
            key = self._key(bank)
            if key is not None:
                self._banks[key].append(bank)

    def _key(self, transaction: Transaction) -> tuple[str, str, Direction] | None:
        party = self._resolutions[transaction.key].party_id
        identity = (
            ("party", party) if party else ("operation", operating_kind(transaction.search_text))
        )
        return (*identity, transaction.direction) if identity[1] is not None else None

    def vouchers_for(self, bank: BankLine) -> list[Voucher]:
        return [
            voucher
            for voucher in self._vouchers.get(self._key(bank), [])
            if _compatible(voucher, bank, self._resolutions, self._policy)
        ]

    def banks_for(self, voucher: Voucher) -> list[BankLine]:
        return [
            bank
            for bank in self._banks.get(self._key(voucher), [])
            if _compatible(voucher, bank, self._resolutions, self._policy)
        ]


def _journal_charges(dataset: Dataset, ledger: AllocationLedger) -> None:
    for voucher in dataset.vouchers:
        if (
            voucher.voucher_type != "Journal"
            or operating_kind(voucher.party_text) != "bank_charges"
        ):
            continue
        lines = [
            bank
            for bank in dataset.bank_lines
            if bank.txn_date.strftime("%Y-%m") == voucher.txn_date.strftime("%Y-%m")
            and operating_kind(bank.narration) == "bank_charges"
            and bank.direction == voucher.direction
            and ledger.remaining("bank", bank) > 0
        ]
        excess = sum(bank.amount_paise for bank in lines) - voucher.amount_paise
        if excess < 0:
            continue
        omitted = (
            ()
            if excess == 0
            else unique_subset(
                lines, excess, lambda bank: bank.amount_paise, max_items=2, max_candidates=500
            )
        )
        if omitted is None:
            continue
        included = [bank for bank in lines if bank not in omitted]
        if included:
            ledger.accept(
                "bank",
                [
                    _link(
                        voucher,
                        bank,
                        bank.amount_paise,
                        bank.amount_paise,
                        "bank.journal_aggregate",
                        exact=False,
                    )
                    for bank in included
                ],
            )


def _match_exact_cash(
    dataset: Dataset,
    index: BankCandidateIndex,
    ledger: AllocationLedger,
) -> None:
    for bank in dataset.bank_lines:
        if ledger.remaining("bank", bank) == 0:
            continue
        candidates = [
            voucher for voucher in index.vouchers_for(bank) if ledger.remaining("bank", voucher) > 0
        ]
        exact = [
            voucher
            for voucher in candidates
            if ledger.remaining("bank", voucher) == bank.amount_paise
        ]
        if len(exact) == 1:
            voucher = exact[0]
            ledger.accept(
                "bank",
                [
                    _link(
                        voucher,
                        bank,
                        bank.amount_paise,
                        bank.amount_paise,
                        "bank.exact_cash",
                        exact=True,
                    )
                ],
            )


def _match_grouped_vouchers(
    dataset: Dataset,
    index: BankCandidateIndex,
    ledger: AllocationLedger,
    policy: ReconciliationPolicy,
) -> None:
    for bank in dataset.bank_lines:
        if ledger.remaining("bank", bank) == 0:
            continue
        candidates = [
            voucher for voucher in index.vouchers_for(bank) if ledger.remaining("bank", voucher) > 0
        ]
        group = unique_subset(
            candidates,
            bank.amount_paise,
            lambda voucher: ledger.remaining("bank", voucher),
            max_items=policy.subset_max_items,
            max_candidates=policy.subset_max_candidates,
        )
        if group:
            ledger.accept(
                "bank",
                [
                    _link(
                        voucher,
                        bank,
                        ledger.remaining("bank", voucher),
                        ledger.remaining("bank", voucher),
                        "bank.grouped_vouchers",
                        exact=False,
                    )
                    for voucher in group
                ],
            )


def _match_split_transfers(
    available: list[Voucher],
    index: BankCandidateIndex,
    ledger: AllocationLedger,
    policy: ReconciliationPolicy,
) -> None:
    for voucher in available:
        remainder = ledger.remaining("bank", voucher)
        if remainder <= 0:
            continue
        candidates = [
            bank for bank in index.banks_for(voucher) if ledger.remaining("bank", bank) > 0
        ]
        group = unique_subset(
            candidates,
            remainder,
            lambda bank: ledger.remaining("bank", bank),
            max_items=policy.subset_max_items,
            max_candidates=policy.subset_max_candidates,
        )
        if group and len(group) > 1:
            ledger.accept(
                "bank",
                [
                    _link(
                        voucher,
                        bank,
                        bank.amount_paise,
                        bank.amount_paise,
                        "bank.split_transfer",
                        exact=False,
                    )
                    for bank in group
                ],
            )


def _match_amount_differences(
    dataset: Dataset,
    index: BankCandidateIndex,
    ledger: AllocationLedger,
    policy: ReconciliationPolicy,
) -> list[ExceptionRecord]:
    exceptions = []
    for bank in dataset.bank_lines:
        if ledger.remaining("bank", bank) == 0:
            continue
        candidates = [
            voucher
            for voucher in index.vouchers_for(bank)
            if ledger.remaining("bank", voucher) > 0
            and 0
            < abs(voucher.amount_paise - bank.amount_paise)
            <= policy.max_amount_difference_paise
        ]
        if len(candidates) != 1:
            continue
        voucher = candidates[0]
        ledger.accept(
            "bank",
            [
                _link(
                    voucher,
                    bank,
                    voucher.amount_paise,
                    bank.amount_paise,
                    "bank.amount_difference",
                    exact=False,
                )
            ],
        )
        exceptions.append(
            ExceptionRecord(
                voucher.key,
                "amount_mismatch",
                f"Voucher {format_money(voucher.amount_paise)}; "
                f"bank {format_money(bank.amount_paise)}; "
                f"difference {format_money(voucher.amount_paise - bank.amount_paise)} rupees",
            )
        )
    return exceptions


def _review_ambiguous_cash(
    dataset: Dataset,
    index: BankCandidateIndex,
    ledger: AllocationLedger,
) -> list[ExceptionRecord]:
    exceptions = []
    for bank in dataset.bank_lines:
        if ledger.remaining("bank", bank) == 0:
            continue
        competing = [
            voucher
            for voucher in index.vouchers_for(bank)
            if ledger.remaining("bank", voucher) == bank.amount_paise
        ]
        if len(competing) > 1:
            for key in [bank.key, *(voucher.key for voucher in competing)]:
                exceptions.append(
                    ExceptionRecord(
                        key,
                        "needs_review",
                        "Several equally supported cash counterparts; no allocation was forced",
                    )
                )
    return exceptions


def match_bank(
    dataset: Dataset,
    resolutions: Mapping[RecordKey, Resolution],
    duplicate_keys: set[RecordKey],
    ledger: AllocationLedger,
    policy: ReconciliationPolicy = DEFAULT_POLICY,
) -> list[ExceptionRecord]:
    """Run the strongest evidence first; later passes retain earlier ambiguity."""
    _journal_charges(dataset, ledger)
    available = [voucher for voucher in dataset.vouchers if voucher.key not in duplicate_keys]
    index = BankCandidateIndex(available, dataset.bank_lines, resolutions, policy)
    _match_exact_cash(dataset, index, ledger)
    _match_grouped_vouchers(dataset, index, ledger, policy)
    _match_split_transfers(available, index, ledger, policy)
    differences = _match_amount_differences(dataset, index, ledger, policy)
    return differences + _review_ambiguous_cash(dataset, index, ledger)
