"""Apply a validated typed plan to every source fact without network calls or generated code."""

import re
from collections.abc import Mapping

from mini_mis.domain.errors import RulesError
from mini_mis.domain.models import (
    BankLine,
    Dataset,
    Invoice,
    RecordKey,
    Resolution,
    Transaction,
    Voucher,
)
from mini_mis.domain.rules import CompiledPlan, Condition, RulePlan, StandardRecord
from mini_mis.normalize.references import reference_parts, valid_explicit_mention
from mini_mis.normalize.text import operating_kind


def _test(condition: Condition, fields: Mapping[str, object]) -> bool:
    if condition.all_of:
        return all(_test(child, fields) for child in condition.all_of)
    if condition.any_of:
        return any(_test(child, fields) for child in condition.any_of)
    if condition.negated is not None:
        return not _test(condition.negated, fields)
    actual, operand = fields[condition.field], condition.value
    operation = condition.operator
    if operation == "blank":
        return actual is None or actual == ""
    if operation == "not_blank":
        return actual is not None and actual != ""
    if operation == "eq":
        return actual == operand
    if operation == "ne":
        return actual != operand
    if operation == "in":
        return actual in operand
    if operation == "not_in":
        return actual not in operand
    if operation == "gte":
        return actual >= operand
    if operation == "gt":
        return actual > operand
    if operation == "lte":
        return actual <= operand
    if operation == "lt":
        return actual < operand
    if operation == "contains":
        return str(operand).casefold() in str(actual).casefold()
    if operation == "starts_with":
        return str(actual).casefold().startswith(str(operand).casefold())
    raise RulesError("Validated plan contains an unknown condition operator")


def _is_cheque(transaction: Transaction) -> bool:
    if isinstance(transaction, BankLine):
        return bool(re.match(r"^(?:CHQ\s+PAID|CLG\s+CR)\b", transaction.narration, flags=re.I))
    if isinstance(transaction, Voucher):
        return bool(re.search(r"\b(?:cheque|chq)\b.*\d", transaction.narration, flags=re.I))
    return False


class PlanExecutor:
    """Use normalized source evidence, while keeping categories/thresholds/templates in the plan."""

    def execute(
        self,
        compiled: CompiledPlan,
        dataset: Dataset,
        resolutions: Mapping[RecordKey, Resolution],
    ) -> tuple[StandardRecord, ...]:
        plan = compiled.plan
        customers = {
            invoice.party_id for invoice in dataset.invoices if invoice.document_type == "Sales"
        }
        references = {
            (invoice.party_id, invoice.reference_raw): invoice for invoice in dataset.invoices
        }
        results = []
        for transaction in sorted(dataset.transactions, key=lambda row: row.key):
            resolution = resolutions[transaction.key]
            amount = (
                transaction.net_paise
                if isinstance(transaction, Invoice)
                and plan.amount_basis[transaction.key.source] == "net"
                else transaction.amount_paise
            )
            if amount <= 0:
                raise RulesError("A standard record must have a positive amount")
            category, category_rule = self._category(transaction, resolution, customers, plan)
            formatted, retained_references, rejected_references = [], [], []
            for reference in resolution.references:
                invoice = references.get((resolution.party_id, reference))
                if invoice is None:
                    continue
                if not valid_explicit_mention(invoice, transaction):
                    rejected_references.append(
                        {
                            "reference": reference,
                            "reason": "Explicit prefix or financial year does not match SAP",
                        }
                    )
                    continue
                template = (
                    plan.sales_reference_template
                    if invoice.document_type == "Sales"
                    else plan.purchase_reference_template
                )
                formatted.append(template.format_map(reference_parts(invoice)))
                retained_references.append(reference)
            reference_text = ";".join(sorted(set(formatted)))
            fields = {
                "source": transaction.key.source,
                "direction": transaction.direction,
                "amount_paise": amount,
                "party_id": resolution.party_id or "",
                "reference": reference_text,
                "category": category,
                "is_cheque": _is_cheque(transaction),
                "voucher_type": transaction.voucher_type
                if isinstance(transaction, Voucher)
                else "",
                "narration": transaction.search_text,
                "txn_date": transaction.txn_date.isoformat(),
            }
            matched_flags = [rule for rule in plan.flags if _test(rule.condition, fields)]
            lineage = {
                "source_id": str(transaction.key),
                "plan_hash": compiled.plan_hash,
                "amount": {
                    "rule": "amount_basis." + transaction.key.source,
                    "amount_paise": amount,
                },
                "party_id": {"rule": "sap_master_resolution", "evidence": resolution.evidence},
                "category": {"rule": category_rule, "value": category},
                "reference": {
                    "rule": "reference_policy",
                    "candidate_references": list(resolution.references),
                    "retained_references": retained_references,
                    "rejected_references": rejected_references,
                },
                "flags": {
                    "evaluated_rules": [rule.rule_id for rule in plan.flags],
                    "matched_rules": [rule.rule_id for rule in matched_flags],
                },
                "txn_date": {"rule": "source_date_convention"},
                "direction": {"rule": "source_direction_convention"},
            }
            results.append(
                StandardRecord(
                    transaction.key,
                    transaction.txn_date.isoformat(),
                    resolution.party_id or "",
                    transaction.direction,
                    amount,
                    category,
                    reference_text,
                    ";".join(sorted(rule.name for rule in matched_flags)),
                    lineage,
                )
            )
        return tuple(results)

    @staticmethod
    def _category(
        transaction: Transaction,
        resolution: Resolution,
        customers: set[str],
        plan: RulePlan,
    ) -> tuple[str, str]:
        if isinstance(transaction, Invoice) and transaction.document_type == "Sales":
            return plan.sales_category, "sales_category"
        if resolution.party_id in customers:
            return plan.collections_category, "collections_category"
        if resolution.party_id in plan.vendor_categories:
            return plan.vendor_categories[
                resolution.party_id
            ], "vendor_categories." + resolution.party_id
        kind = operating_kind(transaction.search_text)
        if kind in plan.operating_categories:
            return plan.operating_categories[kind], "operating_categories." + kind
        return plan.unknown_category, "unknown_category"
