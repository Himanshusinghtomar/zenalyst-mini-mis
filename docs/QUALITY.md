# Code quality and architecture

## How SOLID is applied

| Principle | Concrete boundary |
|---|---|
| Single responsibility | Source adapters parse; the resolver establishes identity; matchers produce evidence; the ledger enforces allocation conservation; monthly projections calculate MIS; the publisher changes visibility. |
| Open/closed | Matching policy is an immutable value. Repository, publisher and input-loader implementations can be replaced at their actual boundaries without rewriting financial formulas. New matching passes remain small named functions. |
| Liskov substitution | External adapters satisfy narrow Protocol contracts. Invoice, Voucher and BankLine extend an immutable common fact without overriding its behavioral assumptions. |
| Interface segregation | SnapshotImporter, RunResultStore and BundlePublisher expose only what the workflow needs. There is no universal repository or service-locator interface. |
| Dependency inversion | RunService receives its adapters. Domain and matching modules do not import SQLite, model APIs or CLI code; cli.py is the composition root. |

## Human readability

Names describe economic meaning: `amount_paise`, `cash_after_tds`, `project_month`, `remaining`, `party_id`, and `reference_raw`. The two allocation stages are explicit. Small matching passes expose evidence order and ambiguity rules. SQL remains visible instead of being hidden in an ORM. Dashboard HTML, CSS and JavaScript are separate readable source assets, then embedded into one offline output file.

Comments explain financial decisions and failure boundaries, rather than restating syntax. Public boundaries have type hints. Money and dates have one authoritative conversion implementation. Errors identify the input source/row, not an unexplained parser traceback.

## Quality gates

- Ruff 0.17.7: lint with E/F/I/B/UP/SIM rules and a 100-character line target; formatter verification.
- Standard-library behavior tests, including malformed input, immutable replay and conflicts, source-scoped identity, group conservation, typo handling, review preservation, cutoffs, safe rendering and publication.
- An opt-in end-to-end fixture test runs core twice without source answer keys or model credentials and checks stable scored-file hashes.
- Developer validation reports known July pair and exception F1 plus exact monetary values; the production dependency graph excludes the key comparator.
- Browser verification checks both mobile and desktop, every reported month, filter behavior and export parity.

## Scope choices

The AI branch uses an injected provider, a validated typed DSL and a deterministic executor. Provider failures and ambiguous/unsupported plans fail explicitly; there is no per-row model call or generated code execution. Changed source content is rejected rather than silently corrected. Oversized/tied matching groups are reviewed. Current source files stay outside this repository. Docker and 50-client scale are not called tested simply because configuration/design exists.

The local implementation includes the working core and optional AI engine. The original HTML PRD/TRD/HLD/LLD remain the design baseline; this repository and batch tracker record actual implementation progress and limitations.


## Rules and reference evidence

The standardizer distinguishes a reference candidate used for reconciliation from a literal reference retained under the written rules. An explicit wrong financial year is not silently repaired in bonus output. Short SAP vendor references use their invoice's financial year when a template requires a year. Per-field lineage records retained/rejected reference evidence and evaluated/matched flag rules.

The saved plan has the source-rules/master/plan/prompt hashes and provider/model identity. Determinism is guaranteed for application of a validated plan, not for an uncached external model response. Semantic July comparison supplements schema checks: schema validity alone does not establish correct business meaning.
