"""Compile once per rules/master/provider identity and bind saved plans to their context."""

import hashlib
import json
from collections.abc import Mapping
from pathlib import Path

from mini_mis.domain.errors import RulesError
from mini_mis.domain.models import Dataset
from mini_mis.domain.rules import CompiledPlan
from mini_mis.ports import PlanCache, RulePlanGenerator
from mini_mis.rules.schema import COMPILER_VERSION, plan_schema
from mini_mis.rules.validation import validate_plan


def digest(value: object) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return hashlib.sha256(payload).hexdigest()


def party_context(dataset: Dataset) -> tuple[Mapping[str, str], ...]:
    parties = {
        invoice.party_id: {
            "party_id": invoice.party_id,
            "name": invoice.party_text,
            "type": "vendor" if invoice.document_type == "Purchase" else "customer",
        }
        for invoice in dataset.invoices
    }
    return tuple(parties[key] for key in sorted(parties))


class RuleCompiler:
    def __init__(self, generator: RulePlanGenerator, cache: PlanCache) -> None:
        self._generator = generator
        self._cache = cache

    def compile(
        self,
        rules_path: Path,
        dataset: Dataset,
        reviewed_plan: Path | None = None,
    ) -> CompiledPlan:
        try:
            rules_text = rules_path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as error:
            raise RulesError("Cannot read the requested UTF-8 rules file") from error
        if not rules_text.strip():
            raise RulesError("Rules file is empty")
        master = party_context(dataset)
        rules_hash, master_hash = digest(rules_text), digest(master)
        vendor_ids = {party["party_id"] for party in master if party["type"] == "vendor"}
        cache_key = digest(
            {
                "rules_hash": rules_hash,
                "master_hash": master_hash,
                "provider": dict(self._generator.identity),
                "compiler_version": COMPILER_VERSION,
                "schema": plan_schema(),
            }
        )
        if reviewed_plan is not None:
            try:
                envelope = json.loads(reviewed_plan.read_text())
            except (OSError, ValueError) as error:
                raise RulesError("Cannot read the explicit compiled-rule plan") from error
            return self._restore(envelope, vendor_ids, rules_hash, master_hash, expected_key=None)
        cached = self._cache.read(cache_key)
        if cached is not None:
            return self._restore(
                cached, vendor_ids, rules_hash, master_hash, expected_key=cache_key
            )
        raw = dict(self._generator.generate(rules_text, master, plan_schema()))
        plan = validate_plan(raw, vendor_ids)
        identity = self._generator.identity
        compiled = CompiledPlan(
            cache_key,
            rules_hash,
            master_hash,
            identity["provider"],
            identity["model"],
            digest(raw),
            identity.get("prompt_hash", digest(COMPILER_VERSION)),
            raw,
            plan,
        )
        self._cache.write(cache_key, compiled.envelope())
        return compiled

    @staticmethod
    def _restore(
        envelope: object,
        vendor_ids: set[str],
        rules_hash: str,
        master_hash: str,
        expected_key: str | None,
    ) -> CompiledPlan:
        required = {
            "compiler_version",
            "cache_key",
            "rules_hash",
            "master_hash",
            "provider",
            "model",
            "plan_hash",
            "prompt_hash",
            "plan",
        }
        if not isinstance(envelope, dict) or set(envelope) != required:
            raise RulesError("Compiled plan envelope has missing or unsupported fields")
        if any(
            not isinstance(envelope[field], str) or not envelope[field]
            for field in required - {"plan"}
        ):
            raise RulesError("Compiled plan metadata must be nonempty strings")
        if envelope["compiler_version"] != COMPILER_VERSION:
            raise RulesError("Compiled plan uses a different compiler version")
        if envelope["rules_hash"] != rules_hash or envelope["master_hash"] != master_hash:
            raise RulesError(
                "Compiled plan is stale for the current rules file or SAP party master"
            )
        if expected_key is not None and envelope["cache_key"] != expected_key:
            raise RulesError("Cached plan identity does not match this request")
        if digest(envelope["plan"]) != envelope["plan_hash"]:
            raise RulesError("Compiled plan contents changed without a matching plan hash")
        plan = validate_plan(envelope["plan"], vendor_ids)
        return CompiledPlan(
            envelope["cache_key"],
            rules_hash,
            master_hash,
            envelope["provider"],
            envelope["model"],
            envelope["plan_hash"],
            envelope["prompt_hash"],
            envelope["plan"],
            plan,
        )
