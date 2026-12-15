"""Typed, non-executable rule plans and standardized records."""

from collections.abc import Mapping
from dataclasses import dataclass

from mini_mis.domain.models import RecordKey, Source


@dataclass(frozen=True)
class Condition:
    field: str = ""
    operator: str = ""
    value: object = None
    all_of: tuple["Condition", ...] = ()
    any_of: tuple["Condition", ...] = ()
    negated: "Condition | None" = None


@dataclass(frozen=True)
class FlagRule:
    name: str
    rule_id: str
    condition: Condition


@dataclass(frozen=True)
class RulePlan:
    amount_basis: Mapping[Source, str]
    sales_category: str
    collections_category: str
    vendor_categories: Mapping[str, str]
    operating_categories: Mapping[str, str]
    sales_reference_template: str
    purchase_reference_template: str
    flags: tuple[FlagRule, ...]
    unknown_category: str


@dataclass(frozen=True)
class CompiledPlan:
    cache_key: str
    rules_hash: str
    master_hash: str
    provider: str
    model: str
    plan_hash: str
    prompt_hash: str
    raw_plan: Mapping[str, object]
    plan: RulePlan

    def envelope(self) -> dict[str, object]:
        return {
            "compiler_version": "1",
            "cache_key": self.cache_key,
            "rules_hash": self.rules_hash,
            "master_hash": self.master_hash,
            "provider": self.provider,
            "model": self.model,
            "plan_hash": self.plan_hash,
            "prompt_hash": self.prompt_hash,
            "plan": dict(self.raw_plan),
        }


@dataclass(frozen=True)
class StandardRecord:
    key: RecordKey
    txn_date: str
    party_id: str
    direction: str
    amount_paise: int
    category: str
    reference: str
    flags: str
    lineage: Mapping[str, object]


@dataclass(frozen=True)
class RuleResult:
    compiled: CompiledPlan
    records: tuple[StandardRecord, ...]
