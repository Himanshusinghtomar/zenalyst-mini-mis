"""A small hand-authored plan fixture used only for deterministic rule behavior tests."""

import copy

from mini_mis.rules.schema import OPERATING_KINDS


def leaf(field, operator, value=None):
    return {"field": field, "operator": operator, "value": value}


def sample_plan(vendors=()):
    labels = {
        "bank_charges": "Bank charges",
        "interest": "Interest income",
        "payroll": "Payroll",
        "tds": "Statutory",
        "pf_esi": "Statutory",
        "gst": "Statutory",
        "rent": "Rent",
        "loan": "Finance cost",
    }
    return {
        "version": 1,
        "amount_basis": {"sap": "gross", "tally": "cash", "bank": "cash"},
        "sales_category": "Revenue",
        "collections_category": "Collections",
        "vendor_categories": [
            {"party_id": vendor, "category": "Materials", "rule_id": "R5"} for vendor in vendors
        ],
        "operating_categories": [
            {"kind": kind, "category": labels[kind], "rule_id": "R5"} for kind in OPERATING_KINDS
        ],
        "reference_policy": {
            "same_party_only": True,
            "sales_template": "INV-{number}",
            "purchase_template": "{prefix}/{number}/{year}",
        },
        "flags": [
            {
                "name": "high_value",
                "rule_id": "R7a",
                "condition": leaf("amount_paise", "gte", 100000000),
            },
            {
                "name": "no_reference",
                "rule_id": "R7b",
                "condition": {
                    "all": [
                        leaf("source", "in", ["tally", "bank"]),
                        leaf("party_id", "not_blank"),
                        leaf("reference", "blank"),
                        {
                            "any": [
                                leaf("source", "eq", "bank"),
                                leaf("voucher_type", "in", ["Receipt", "Payment"]),
                            ]
                        },
                    ]
                },
            },
            {"name": "cheque", "rule_id": "R7c", "condition": leaf("is_cheque", "eq", True)},
        ],
        "unknown_category": "Uncategorized",
        "diagnostics": [],
    }


class FakeGenerator:
    def __init__(self, plan=None):
        self.plan = sample_plan() if plan is None else plan
        self.calls = 0

    @property
    def identity(self):
        return {
            "provider": "fixture",
            "model": "test-model",
            "base_url": "https://invalid.example/v1",
            "prompt_hash": "test-prompt-v1",
        }

    def generate(self, rules_text, party_master, schema):
        self.calls += 1
        return copy.deepcopy(self.plan)
