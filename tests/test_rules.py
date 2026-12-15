import copy
import json
import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from rules_support import FakeGenerator, sample_plan
from support import bank, dataset, invoice, voucher

from mini_mis.domain.errors import InputError, RulesError
from mini_mis.domain.models import Direction
from mini_mis.normalize.resolver import resolve_dataset
from mini_mis.rules.cache import FilePlanCache
from mini_mis.rules.compiler import RuleCompiler
from mini_mis.rules.executor import PlanExecutor
from mini_mis.rules.provider import CompatiblePlanGenerator
from mini_mis.rules.service import CompiledRulesEngine
from mini_mis.rules.settings import ProviderSettings, load_environment_file
from mini_mis.rules.validation import validate_plan


class RulesTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.directory = Path(self.temporary.name)
        self.rules = self.directory / "rules.md"
        self.rules.write_text("Use gross, Revenue and Collections. Flag high values at ten lakh.")
        self.generator = FakeGenerator()
        self.compiler = RuleCompiler(self.generator, FilePlanCache(self.directory / "cache"))
        self.data = dataset((invoice(),), (voucher(),), (bank(),))

    def tearDown(self):
        self.temporary.cleanup()

    def test_rules_compile_once_and_all_rows_are_retained(self):
        engine = CompiledRulesEngine(self.compiler)
        first = engine.process(self.data, resolve_dataset(self.data), self.rules)
        second = engine.process(self.data, resolve_dataset(self.data), self.rules)
        self.assertEqual(self.generator.calls, 1)
        self.assertEqual(len(first.records), 3)
        self.assertEqual(first.records, second.records)
        self.assertTrue(all(record.reference == "INV-101" for record in first.records))
        self.assertTrue(
            all(record.lineage["plan_hash"] == first.compiled.plan_hash for record in first.records)
        )

    def test_changed_rules_change_threshold_category_and_format_without_executor_changes(self):
        first = self.compiler.compile(self.rules, self.data)
        changed = copy.deepcopy(self.generator.plan)
        changed["sales_category"] = "Operating income"
        changed["reference_policy"]["sales_template"] = "CUSTOMER/{number}"
        changed["flags"][0]["condition"]["value"] = 10000
        self.generator.plan = changed
        self.rules.write_text("New category, new reference format, approval threshold 100 rupees.")
        second = self.compiler.compile(self.rules, self.data)
        rows = PlanExecutor().execute(second, self.data, resolve_dataset(self.data))
        sales = next(record for record in rows if record.key.source == "sap")
        self.assertEqual(sales.category, "Operating income")
        self.assertEqual(sales.reference, "CUSTOMER/101")
        self.assertEqual(sales.flags, "high_value")
        self.assertNotEqual(first.cache_key, second.cache_key)
        self.assertEqual(self.generator.calls, 2)

    def test_short_vendor_reference_gets_the_rules_format_and_fiscal_year(self):
        bill = replace(
            invoice(party="V1", reference="HEH-752"),
            document_type="Purchase",
            direction=Direction.OUT,
        )
        data = dataset((bill,))
        self.generator.plan = sample_plan(("V1",))
        result = CompiledRulesEngine(self.compiler).process(data, resolve_dataset(data), self.rules)
        self.assertEqual(result.records[0].reference, "HEH/752/26-27")

    def test_contradictory_numeric_plan_is_rejected(self):
        raw = sample_plan()
        raw["flags"][0]["condition"] = {
            "all": [
                {"field": "amount_paise", "operator": "gte", "value": 10000},
                {"field": "amount_paise", "operator": "lt", "value": 5000},
            ]
        }
        with self.assertRaisesRegex(RulesError, "Contradictory amount"):
            validate_plan(raw, set())

    def test_wrong_explicit_financial_year_is_not_silently_repaired_for_bonus(self):
        bill = replace(
            invoice(party="V1", reference="ABC/101/26-27"),
            document_type="Purchase",
            direction=Direction.OUT,
        )
        payment = replace(
            voucher(name="Alpha Estates", narration="ABC/101/26-72"),
            direction=Direction.OUT,
            voucher_type="Payment",
        )
        data = dataset((bill,), (payment,))
        self.generator.plan = sample_plan(("V1",))
        result = CompiledRulesEngine(self.compiler).process(data, resolve_dataset(data), self.rules)
        record = next(row for row in result.records if row.key.source == "tally")
        self.assertEqual(record.reference, "")
        self.assertEqual(record.flags, "no_reference")
        self.assertTrue(record.lineage["reference"]["rejected_references"])

    def test_duplicate_economic_vouchers_still_get_standard_rows(self):
        data = dataset((invoice(),), (voucher(), voucher("V2", row=2)), (bank(),))
        result = CompiledRulesEngine(self.compiler).process(data, resolve_dataset(data), self.rules)
        self.assertEqual(len(result.records), 4)
        self.assertEqual(
            {row.key.source_id for row in result.records if row.key.source == "tally"}, {"V1", "V2"}
        )

    def test_explicit_matching_plan_can_run_without_a_provider_call(self):
        compiled = self.compiler.compile(self.rules, self.data)
        path = self.directory / "reviewed.json"
        path.write_text(json.dumps(compiled.envelope()))
        generator = FakeGenerator()
        generator.generate = lambda *args: self.fail("Provider must not be called")
        compiler = RuleCompiler(generator, FilePlanCache(self.directory / "fresh-cache"))
        restored = compiler.compile(self.rules, self.data, path)
        self.assertEqual(restored.plan_hash, compiled.plan_hash)

    def test_stale_plan_and_tampered_cache_are_rejected(self):
        compiled = self.compiler.compile(self.rules, self.data)
        path = self.directory / "reviewed.json"
        envelope = compiled.envelope()
        path.write_text(json.dumps(envelope))
        self.rules.write_text("A different rule")
        with self.assertRaisesRegex(RulesError, "stale"):
            self.compiler.compile(self.rules, self.data, path)
        self.rules.write_text("Use gross, Revenue and Collections. Flag high values at ten lakh.")
        envelope["plan"]["sales_category"] = "Tampered"
        cache_file = self.directory / "cache" / (compiled.cache_key + ".json")
        cache_file.write_text(json.dumps(envelope))
        with self.assertRaisesRegex(RulesError, "plan hash"):
            self.compiler.compile(self.rules, self.data)

    def test_model_diagnostics_and_unsupported_operations_fail_before_execution(self):
        raw = sample_plan()
        raw["diagnostics"] = ["Two contradictory approval thresholds"]
        with self.assertRaisesRegex(RulesError, "contradictory"):
            validate_plan(raw, set())
        raw = sample_plan()
        raw["flags"][0]["condition"] = {"eval": "dangerous()"}
        with self.assertRaises(RulesError):
            validate_plan(raw, set())
        raw = sample_plan()
        raw["reference_policy"]["sales_template"] = "{number.__class__}"
        with self.assertRaisesRegex(RulesError, "templates"):
            validate_plan(raw, set())

    def test_missing_or_duplicate_vendor_category_is_rejected(self):
        with self.assertRaisesRegex(RulesError, "every SAP vendor"):
            validate_plan(sample_plan(), {"V1"})
        raw = sample_plan(("V1", "V1"))
        with self.assertRaisesRegex(RulesError, "contradictory"):
            validate_plan(raw, {"V1"})

    def test_no_reference_and_cheque_flags_respect_source_semantics(self):
        payment = voucher(narration="Cheque 123456", name="Alpha Estates")
        line = bank(text="CHQ PAID-123456-ALPHA ESTATES")
        data = dataset((invoice(),), (payment,), (line,))
        result = CompiledRulesEngine(self.compiler).process(data, resolve_dataset(data), self.rules)
        for record in result.records:
            if record.key.source in ("bank", "tally"):
                self.assertEqual(record.flags, "cheque;no_reference")
            else:
                self.assertEqual(record.flags, "")


class ProviderTests(unittest.TestCase):
    def test_key_is_not_in_repr_or_error_and_only_final_json_is_used(self):
        secret = "test-key-never-log"
        settings = ProviderSettings(
            "nvidia", "https://integrate.api.nvidia.com/v1", "test-model", secret
        )
        self.assertNotIn(secret, repr(settings))
        requests = []

        def transport(request, timeout):
            requests.append(request)
            return json.dumps(
                {
                    "choices": [
                        {
                            "finish_reason": "stop",
                            "message": {
                                "content": json.dumps(sample_plan()),
                                "reasoning_content": "do not log this",
                            },
                        }
                    ]
                }
            ).encode()

        plan = CompatiblePlanGenerator(settings, transport).generate("rules", (), {})
        self.assertEqual(plan["version"], 1)
        self.assertEqual(
            requests[0].full_url, "https://integrate.api.nvidia.com/v1/chat/completions"
        )
        body = json.loads(requests[0].data)
        self.assertFalse(body["stream"])
        self.assertEqual(body["reasoning_effort"], "low")

    def test_http_error_does_not_echo_provider_body_or_secret(self):
        settings = ProviderSettings(
            "nvidia", "https://integrate.api.nvidia.com/v1", "test", "secret"
        )

        def denied(request, timeout):
            raise HTTPError(request.full_url, 401, "secret response body", {}, None)

        with self.assertRaises(RulesError) as raised:
            CompatiblePlanGenerator(settings, denied).generate("rules", (), {})
        self.assertNotIn("secret", str(raised.exception))
        self.assertIn("401", str(raised.exception))

    def test_missing_key_is_diagnosed_before_network(self):
        settings = ProviderSettings("nvidia", "https://integrate.api.nvidia.com/v1", "test", "")
        with self.assertRaisesRegex(RulesError, "MIS_MODEL_API_KEY"):
            CompatiblePlanGenerator(settings, lambda *args: self.fail("Network call")).generate(
                "rules", (), {}
            )

    def test_alternative_endpoint_configuration_and_http_rejection(self):
        with patch.dict(os.environ, {"MIS_MODEL_PROVIDER": "freeai"}, clear=True):
            settings = ProviderSettings.from_environment()
            self.assertEqual(settings.base_url, "https://www.freeai.com/api/v1")
            self.assertEqual(settings.model, "auto/coding:free")
        with (
            patch.dict(os.environ, {"MIS_MODEL_BASE_URL": "http://example.test/v1"}, clear=True),
            self.assertRaises(RulesError),
        ):
            ProviderSettings.from_environment()

    def test_environment_file_is_data_and_does_not_execute_shell(self):
        with tempfile.TemporaryDirectory() as temporary, patch.dict(os.environ, {}, clear=True):
            path = Path(temporary) / ".env"
            path.write_text("MIS_MODEL_API_KEY='$(echo not-a-shell)'\n")
            load_environment_file(path)
            self.assertEqual(os.environ["MIS_MODEL_API_KEY"], "$(echo not-a-shell)")
            path.write_text("UNSUPPORTED_SECRET=do-not-echo\n")
            with self.assertRaises(InputError) as raised:
                load_environment_file(path)
            self.assertNotIn("do-not-echo", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
