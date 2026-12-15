# TRD implementation batches

Source: [TRD](design/trd.html), [HLD](design/hld.html), [LLD](design/lld.html).

| Batch | Scope and TRD mapping | Acceptance gate | Status |
|---|---|---|---|
| B01 — Foundation | Project layout, value types, config, typed errors, dependency boundaries (§2–3; FR-01/07/08) | Money/date/identity tests; importable Python 3.12 package; no runtime dependencies | Complete |
| B02 — Database ingestion | Explicit source adapters, raw revisions, typed tables, run membership, locking (§3; FR-01) | All 2,945 supplied rows; 51 parties; replay changes no identities/revisions; conflicting payload fails atomically | Complete |
| B03 — Normalization | Party resolution, aliases, reference extraction, versioned evidence (§3.3/4.2; FR-02) | Alias/truncation ambiguity tests; party-valid reference tests; no hard-coded sample IDs | Complete |
| B04 — Reconciliation | Duplicates, TDS, exact/fuzzy/grouped matches, allocations, exceptions (§4–5; FR-03/04) | Synthetic edge cases; July pair/exception F1 reported; conservation and no ambiguous forced acceptance | Complete |
| B05 — Monthly MIS | Posting/bank/voucher cutoffs, full-gross outstanding, vendor ranking (§6; FR-05) | July metrics within ₹1, target exact paise; opening invoices and future-voucher cutoff tests | Complete |
| B06 — Dashboard and publication | Exact exports, month-filtered offline dashboard, coherent versioned bundle (§2/7/9; FR-06/07) | Official command; repeat output hashes; dashboard/export parity; failure preserves prior generation | Complete |
| B07 — Optional AI rules | Typed DSL, compile/cache, deterministic execution and field lineage (§8; FR-09) | Changed rules tests; 874 July rows field comparison; unsupported rules diagnosed; provider-independent tests | Complete: live NVIDIA sample and exact 874-row comparison |
| B08 — Release checks | Developer validation CLI, Docker, README, concise design note, complete run evidence (§10–12; FR-08/10) | Fresh-state run; all months; no-key offline core; documented limitations; recording checklist | Private GitHub repository published; CI passed; Docker/recording unverified |

## Quality gate for every batch

1. Responsibilities and dependency direction are clear; no database/model imports in domain modules.
2. Names explain intent; public boundaries use types and short behavior-focused docstrings.
3. Financial choices and uncertain matches have evidence, not hidden special cases.
4. Focused behavior tests pass before proceeding; new failures block dependent batches.
5. Status records actual evidence. Planned functionality is not presented as implemented.

## Scope of authorization

Implementation and private GitHub publication are authorized by the user's follow-ups. Email sending and assignment submission remain separate candidate actions. The optional bonus may need provider credentials at runtime; core must never need them.

## Current verified milestone

B01–B07 are complete. The official core command produces all three scored files and an offline dashboard for July–September. Ruff lint and formatting pass. All 51 tests pass when MIS_TEST_DATA enables the supplied-data checks.

- Source import: 1,179 invoices + 785 vouchers + 981 bank rows; 51 parties.
- Replay: no new source identities/revisions; byte-identical scored exports.
- July links: 591 true positives, zero false positives, zero false negatives (F1 1.0).
- July exceptions: exact five record/type pairs (F1 1.0).
- July MIS: every numeric figure and ordered vendor list matches exactly.
- Browser: 1440px desktop and 390px mobile, all three months, card/export parity, exception search, no JavaScript errors or page overflow.

Evidence: [July comparison](evidence/july-validation.json), [browser checks](evidence/browser-check.json), [quality gate](evidence/quality-gate.json).

## Completed B07: optional AI rule engine

1. Define a restricted, typed rule plan and contradiction/unsupported-rule diagnostics.
2. Add an injected model compiler and content/version/context cache; no per-row model calls.
3. Execute validated plans deterministically, with field-level provenance and rule-change reprocessing.
4. Emit all nine required standard-record columns, retaining every transaction including duplicates.
5. Compare the 874 July rows field by field and test category/threshold/reference-format mutations.
6. Keep core independent of model keys and networking; test missing-key/provider failure and preservation of the previous generation.

B07 uses the NVIDIA provider to compile a restricted JSON plan and applies it locally. The supplied sample matches 874/874 July rows and 7,866/7,866 fields. Explicit reviewed-plan replay needs no provider key and produces identical scored files. FreeAI is configurable but not live-tested.

## Remaining release evidence

Docker is not installed in this environment, so its packaging path is provided but unexecuted. The [private repository](https://github.com/Himanshusinghtomar/zenalyst-mini-mis) and pushed implementation commit `1950477` are verified; its [initial GitHub Actions run](https://github.com/Himanshusinghtomar/zenalyst-mini-mis/actions/runs/49588879406) passed. A candidate-owned screen recording and email submission remain separate actions. Hidden October and future 50-client scale remain unverified. August/September outputs are generated, but no answer keys were supplied for those months.


## B07 verification details

- Live NVIDIA compilation completed using rules text and SAP party IDs/names/types; no financial rows were sent.
- All 874 July rows and all 7,866 fields match the provided bonus key exactly.
- Offline mutation tests cover a changed category, threshold and reference format without executor edits.
- Saved-plan application replays byte-identical core and standard outputs without a model call.
- Live modified-rules compilation has not been measured; mutation checks were completed locally.
- An explicit wrong reference year is dropped in standard output rather than repaired silently; reconciliation can still use its separate identity evidence.
- Fifty-one tests and Ruff lint/format pass. Runtime inputs, caches and credentials are excluded from the outgoing package. Curated `submission/` exports are included for private review at the user's request.
