"""Named, versioned matching hypotheses; these are application choices, not source facts."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ReconciliationPolicy:
    ordinary_bank_window_days: int = 7
    cheque_bank_window_days: int = 30
    duplicate_window_days: int = 3
    max_amount_difference_paise: int = 5000
    subset_max_candidates: int = 14
    subset_max_items: int = 4


DEFAULT_POLICY = ReconciliationPolicy()
