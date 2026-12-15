"""The JSON representation accepted from model compilers; never executable code."""

COMPILER_VERSION = "1"
FIELDS = (
    "source",
    "direction",
    "amount_paise",
    "party_id",
    "reference",
    "category",
    "is_cheque",
    "voucher_type",
    "narration",
    "txn_date",
)
OPERATORS = (
    "eq",
    "ne",
    "gte",
    "gt",
    "lte",
    "lt",
    "in",
    "not_in",
    "blank",
    "not_blank",
    "contains",
    "starts_with",
)
OPERATING_KINDS = ("bank_charges", "interest", "payroll", "tds", "pf_esi", "gst", "rent", "loan")


def _object(properties: dict, required: list[str] | None = None) -> dict:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties) if required is None else required,
        "additionalProperties": False,
    }


def plan_schema() -> dict:
    text = {"type": "string", "minLength": 1, "maxLength": 500}
    scalar = {"type": ["string", "integer", "boolean", "null"]}
    leaf = _object(
        {
            "field": {"type": "string", "enum": list(FIELDS)},
            "operator": {"type": "string", "enum": list(OPERATORS)},
            "value": {"anyOf": [scalar, {"type": "array", "items": scalar}]},
        }
    )
    condition = {
        "anyOf": [
            leaf,
            _object(
                {"all": {"type": "array", "items": {"$ref": "#/$defs/condition"}, "minItems": 1}}
            ),
            _object(
                {"any": {"type": "array", "items": {"$ref": "#/$defs/condition"}, "minItems": 1}}
            ),
            _object({"not": {"$ref": "#/$defs/condition"}}),
        ]
    }
    result = _object(
        {
            "version": {"type": "integer", "enum": [1]},
            "amount_basis": _object(
                {
                    "sap": {"type": "string", "enum": ["gross", "net"]},
                    "tally": {"type": "string", "enum": ["cash"]},
                    "bank": {"type": "string", "enum": ["cash"]},
                }
            ),
            "sales_category": text,
            "collections_category": text,
            "vendor_categories": {
                "type": "array",
                "items": _object({"party_id": text, "category": text, "rule_id": text}),
            },
            "operating_categories": {
                "type": "array",
                "items": _object(
                    {
                        "kind": {"type": "string", "enum": list(OPERATING_KINDS)},
                        "category": text,
                        "rule_id": text,
                    }
                ),
            },
            "reference_policy": _object(
                {
                    "same_party_only": {"type": "boolean", "enum": [True]},
                    "sales_template": text,
                    "purchase_template": text,
                }
            ),
            "flags": {
                "type": "array",
                "maxItems": 64,
                "items": _object(
                    {"name": text, "rule_id": text, "condition": {"$ref": "#/$defs/condition"}}
                ),
            },
            "unknown_category": text,
            "diagnostics": {"type": "array", "items": {"type": "string"}},
        }
    )
    result["$defs"] = {"condition": condition}
    return result
