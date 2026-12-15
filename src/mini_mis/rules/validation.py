"""Validate generated plans and convert them to small typed domain objects."""

import re
from string import Formatter
from types import MappingProxyType

from mini_mis.domain.errors import RulesError
from mini_mis.domain.models import Source
from mini_mis.domain.rules import Condition, FlagRule, RulePlan
from mini_mis.rules.schema import FIELDS, OPERATING_KINDS, OPERATORS, plan_schema


def _text(value: object, label: str) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > 500:
        raise RulesError(f"Compiled plan requires a nonempty {label}")
    return value


def _condition(value: object, depth: int = 0) -> Condition:
    if not isinstance(value, dict) or depth > 8:
        raise RulesError("Invalid or excessively nested flag condition")
    if set(value) in ({"all"}, {"any"}):
        operation = next(iter(value))
        children = value[operation]
        if not isinstance(children, list) or not 1 <= len(children) <= 32:
            raise RulesError("Boolean rule conditions require 1–32 children")
        conditions = tuple(_condition(child, depth + 1) for child in children)
        result = (
            Condition(all_of=conditions) if operation == "all" else Condition(any_of=conditions)
        )
        _check_conjunction(result)
        return result
    if set(value) == {"not"}:
        return Condition(negated=_condition(value["not"], depth + 1))
    if set(value) != {"field", "operator", "value"}:
        raise RulesError("Unknown flag-condition operation or missing value")
    field, operator, operand = value["field"], value["operator"], value["value"]
    if field not in FIELDS or operator not in OPERATORS:
        raise RulesError("Unsupported flag field or operator")
    if operator in ("gte", "gt", "lte", "lt"):
        if field != "amount_paise" or type(operand) is not int or operand < 0:
            raise RulesError("Numeric conditions require integer positive paise")
    elif operator in ("in", "not_in"):
        if not isinstance(operand, list) or any(
            type(item) not in (str, int, bool) for item in operand
        ):
            raise RulesError("Membership conditions require a scalar list")
        operand = tuple(operand)
    elif operator in ("contains", "starts_with"):
        if not isinstance(operand, str):
            raise RulesError("Text conditions require a string")
    elif type(operand) not in (str, int, bool, type(None)):
        raise RulesError("Condition value must be scalar")
    if field == "amount_paise" and operator in ("eq", "ne") and type(operand) is not int:
        raise RulesError("Amount comparisons require integer paise")
    if field == "is_cheque" and (operator not in ("eq", "ne") or type(operand) is not bool):
        raise RulesError("Cheque conditions require a boolean equality comparison")
    if operator in ("blank", "not_blank") and (
        field in ("amount_paise", "is_cheque") or operand is not None
    ):
        raise RulesError("Blank tests require a text field and a null operand")
    if field not in ("amount_paise", "is_cheque"):
        if operator in ("eq", "ne", "contains", "starts_with") and not isinstance(operand, str):
            raise RulesError("Text field comparisons require strings")
        if operator in ("in", "not_in") and any(not isinstance(item, str) for item in operand):
            raise RulesError("Text field membership requires string values")
    return Condition(field=field, operator=operator, value=operand)


def _check_conjunction(condition: Condition) -> None:
    """Reject simple contradictory generated clauses without attempting arbitrary rule inference."""
    if not condition.all_of:
        return
    pending = list(condition.all_of)
    leaves = []
    while pending:
        current = pending.pop()
        if current.all_of:
            pending.extend(current.all_of)
        elif not current.any_of and current.negated is None:
            leaves.append(current)
    lower, upper = 1, 2**63 - 1
    equalities = {}
    for leaf in leaves:
        if leaf.operator == "eq":
            if leaf.field in equalities and equalities[leaf.field] != leaf.value:
                raise RulesError("Contradictory equality clauses in generated plan")
            equalities[leaf.field] = leaf.value
        if leaf.field == "amount_paise":
            if leaf.operator == "gte":
                lower = max(lower, leaf.value)
            if leaf.operator == "gt":
                lower = max(lower, leaf.value + 1)
            if leaf.operator == "lte":
                upper = min(upper, leaf.value)
            if leaf.operator == "lt":
                upper = min(upper, leaf.value - 1)
            if leaf.operator == "eq":
                lower, upper = max(lower, leaf.value), min(upper, leaf.value)
    if lower > upper:
        raise RulesError("Contradictory amount thresholds in generated plan")


def _template(value: object, label: str) -> str:
    template = _text(value, label)
    try:
        parts = list(Formatter().parse(template))
    except ValueError as error:
        raise RulesError("Invalid reference template") from error
    for _literal, name, format_spec, conversion in parts:
        if name is not None and name not in ("prefix", "number", "year", "reference"):
            raise RulesError("Reference templates can use only prefix, number, year and reference")
        if format_spec or conversion:
            raise RulesError("Reference templates cannot execute conversions or format expressions")
    return template


def _parse_plan(raw: object, vendor_ids: set[str]) -> RulePlan:
    if not isinstance(raw, dict) or set(raw) != set(plan_schema()["properties"]):
        raise RulesError("Compiled plan has missing or unsupported top-level fields")
    if type(raw["version"]) is not int or raw["version"] != 1:
        raise RulesError("Unsupported compiled-rule version")
    if not isinstance(raw["diagnostics"], list) or raw["diagnostics"]:
        raise RulesError(
            "Rules are ambiguous, contradictory or unsupported: "
            + "; ".join(map(str, raw["diagnostics"] or ["invalid diagnostics"]))
        )
    basis = raw["amount_basis"]
    if not isinstance(basis, dict) or set(basis) != {"sap", "tally", "bank"}:
        raise RulesError("Every source requires an explicit amount basis")
    if (
        basis["sap"] not in ("gross", "net")
        or basis["tally"] != basis["bank"]
        or basis["bank"] != "cash"
    ):
        raise RulesError("Unsupported amount basis")
    vendors = {}
    if not isinstance(raw["vendor_categories"], list):
        raise RulesError("Vendor categories must be an array")
    for item in raw["vendor_categories"]:
        if not isinstance(item, dict) or set(item) != {"party_id", "category", "rule_id"}:
            raise RulesError("Invalid vendor-category rule")
        party_id = _text(item["party_id"], "vendor ID")
        if party_id not in vendor_ids or party_id in vendors:
            raise RulesError("Unknown, repeated or contradictory vendor-category assignment")
        vendors[party_id] = _text(item["category"], "vendor category")
        _text(item["rule_id"], "category rule ID")
    if set(vendors) != vendor_ids:
        raise RulesError("Compiled plan does not categorize every SAP vendor")
    operations = {}
    if not isinstance(raw["operating_categories"], list):
        raise RulesError("Operating categories must be an array")
    for item in raw["operating_categories"]:
        if not isinstance(item, dict) or set(item) != {"kind", "category", "rule_id"}:
            raise RulesError("Invalid operating-category rule")
        kind = item["kind"]
        if kind not in OPERATING_KINDS or kind in operations:
            raise RulesError("Unknown or repeated operating category")
        operations[kind] = _text(item["category"], "operating category")
        _text(item["rule_id"], "category rule ID")
    if set(operations) != set(OPERATING_KINDS):
        raise RulesError("Compiled plan must categorize every supported operating kind")
    references = raw["reference_policy"]
    if (
        not isinstance(references, dict)
        or set(references) != {"same_party_only", "sales_template", "purchase_template"}
        or references["same_party_only"] is not True
    ):
        raise RulesError("Reference rules must retain only validated same-party SAP references")
    flags, names = [], set()
    if not isinstance(raw["flags"], list) or len(raw["flags"]) > 64:
        raise RulesError("Flags must be an array with at most 64 rules")
    for item in raw["flags"]:
        if not isinstance(item, dict) or set(item) != {"name", "rule_id", "condition"}:
            raise RulesError("Invalid flag rule")
        name = _text(item["name"], "flag name")
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_ -]{0,79}", name) or name in names:
            raise RulesError("Flag names must be unique and cannot contain separators")
        flags.append(
            FlagRule(name, _text(item["rule_id"], "flag rule ID"), _condition(item["condition"]))
        )
        names.add(name)
    return RulePlan(
        MappingProxyType({Source(key): value for key, value in basis.items()}),
        _text(raw["sales_category"], "sales category"),
        _text(raw["collections_category"], "collections category"),
        MappingProxyType(vendors),
        MappingProxyType(operations),
        _template(references["sales_template"], "sales reference template"),
        _template(references["purchase_template"], "purchase reference template"),
        tuple(flags),
        _text(raw["unknown_category"], "unknown category"),
    )


def validate_plan(raw: object, vendor_ids: set[str]) -> RulePlan:
    """Normalize malformed model output into an actionable rule error, never a raw traceback."""
    try:
        return _parse_plan(raw, vendor_ids)
    except (KeyError, TypeError, ValueError) as error:
        raise RulesError("Compiled plan has inconsistent JSON field types") from error
