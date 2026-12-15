# Zenalyst Mini MIS

A local, explainable reconciliation pipeline for SAP invoices, Tally bank-book vouchers and bank statement movements. The core application uses Python 3.12 and SQLite with no third-party runtime dependencies.

[Detailed HTML run guide](docs/how-to-run.html) · [Reviewer guide](docs/REVIEWER_GUIDE.md) · [Implementation batches](docs/BATCHES.md) · [Visual batch board](docs/batches.html) · [Code quality and design decisions](docs/QUALITY.md)

Private repository: [Himanshusinghtomar/zenalyst-mini-mis](https://github.com/Himanshusinghtomar/zenalyst-mini-mis). [GitHub Actions](https://github.com/Himanshusinghtomar/zenalyst-mini-mis/actions) checks formatting, lint, tests and outgoing credentials. Reviewers need repository access to clone or download it.

## Run the core

Install Python 3.12 or newer. From this checkout:

```sh
./run --input /path/to/Zenalyst_MIS_Assignment_Data --output ./outputs/core
```

The launcher works independently of the current directory and handles paths with spaces. `MIS_PYTHON` can select another compatible interpreter. It never downloads packages or reads the answer-key folder.

The input folder must contain exactly the named source files (additional unrelated files are ignored):

- `sap_invoices.csv`
- `tally_vouchers.csv`
- `bank_statement.csv`
- `opening_balances.json`

Outputs are `matches.csv`, `exceptions.csv`, `mis_summary.json`, `dashboard.html` and a provenance manifest. Open `outputs/core/dashboard.html` in a browser: it is self-contained and works offline. The month selector changes every MIS card, vendor list and exception view together. The trace table is explicitly labelled as a run-wide link list and has its own search.

Optional core diagnostics:

```sh
./run --input /path/to/data --output ./outputs/july --month 2026-07
./run --input /path/to/data --output ./outputs/import-check --ingest-only --verbose
```

`--month` changes the projection, not the history loaded. `--ingest-only` persists data but deliberately does not advertise a completed report.

## What is implemented

Batches B01–B06 implement parsing, import, party/reference resolution, conservative reconciliation, per-edge cash allocations, exceptions, month-end MIS, exact exports and coherent publication. All available July–September months run through the same pipeline.

July validation currently finds all 591 expected links, the exact five exceptions and exact MIS values including ordered top vendors. This measures supplied July data only. August/September have no supplied answer key; October is withheld. No hidden-month score is claimed.

B07 now compiles natural-language rules through an OpenAI-compatible model adapter, validates a restricted JSON plan, applies it locally and stores field lineage. The supplied sample rules were compiled live with NVIDIA; all 874 July standard rows match all 7,866 fields exactly. Changed-category/threshold/reference tests also run offline. FreeAI is configurable but has not been live-tested.

B08 includes run guides, a concise design note, CI, credential checks and curated submission outputs. Docker execution and the candidate's recording remain unverified/manual items.

## Design and financial conventions

- Money is integer paise internally; Decimal handles parsing, TDS rounding and numeric JSON literals. Money is never computed using binary floating point.
- SAP posting/due dates use `DD.MM.YYYY`; bank dates use `DD/MM/YYYY`; Tally accepts `D-Mon-YY` and ISO dates. Two-digit Tally years map explicitly to 2000–2099.
- Tally Debit means money in; bank Credit means money in. All source movements are positive with a separate direction.
- IDs remain strings and include their source namespace. Reimporting unchanged data reuses identities and raw revisions. Changed content under an existing ID fails atomically; inspect corrections in a new state directory until an explicit revision workflow is implemented.
- SAP parties are canonical. Source text is retained; aliases, truncation and reference extraction are separate, run-scoped decisions. Bare reference numbers are retained only if uniquely attributable to that party's SAP invoices.
- TDS rates are inferred from reference-supported complete cash examples, not hard-coded invoice IDs. The candidate rate set is an assignment heuristic, not tax guidance. Whole-rupee withholding uses ROUND_HALF_UP.
- Supported reference evidence goes before party/cash matching. A reference with an inconsistent complete-payment amount can be a typo; explicit partial payments require a defensible allocation.
- A duplicate economic voucher is different from a repeated import. Later duplicates do not settle invoices, and matching bank movements can corroborate legitimate repeated payments.
- SAP–Tally and Tally–bank allocations have separate capacities. Groups and split payments are supported. Ambiguous equal candidates stay in review even when a later matching pass runs.
- A uniquely evidenced small amount difference retains the bank trace and flags the Tally voucher. The two actual cash amounts remain distinct.
- Revenue/expenses/top vendors use SAP net posting amounts; cash flow uses actual bank movement. Outstanding retains the full invoice gross until accepted Tally cash covers its whole net-of-TDS target.
- A future-dated voucher cannot clear a bank line's earlier month-end status. An empty bank month carries the last known closing balance. Vendor ties use canonical name, then party ID.

The named search windows and bounded-subset limits live in `domain/policy.py`. Party-name evidence thresholds live in `normalize/resolver.py`. They are conservative implementation assumptions that need validation on new data.

## Persistence, publication and failure recovery

State defaults to `<output>/.state/mis.sqlite3`; `MIS_STATE_DIR` can relocate it. State and output are single-writer locked. Raw facts are immutable by revision, source row order belongs to each import, party/reference interpretation is run-scoped, and month snapshots store their own historical exceptions.

A run writes an immutable `generations/<run_id>/` bundle. After checks succeed, one `current` symlink switches to that generation. Fixed output filenames are managed symlinks. The publisher refuses to replace unrelated user files, detects changed published bytes and retains earlier generations. A crash after pointer commit can be reconciled from the manifest on the next run. Readers opening several files during an active publication should pin a manifest generation; the evaluator reads after the command completes.

This publication/locking implementation targets POSIX systems (macOS/Linux). Use Docker on Windows. In a core-only generation an optional bonus symlink can be dangling; it never resolves to stale bonus data.

Exit codes: 0 success; 2 invalid input/arguments; 3 state, locking or storage failure; 4 optional rule-engine failure; 5 a financial/output invariant failure. Review exceptions are valid output and do not fail the command.

## Tests and quality checks

Standard-library tests need no installation:

```sh
PYTHONPATH=src python3.12 -m unittest discover -s tests -v
```

To include the supplied-data import and clean CLI/replay tests, set `MIS_TEST_DATA` to the original data folder. Those tests copy only the four source files into a temporary input folder; the production process cannot access a July key there.

For lint and formatting, install the optional development environment:

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
make check PYTHON=python
```

Ruff is pinned as a development-only dependency. The full local suite currently passes 51 tests, including source-data checks when enabled. Tests cover invalid inputs, exact money/date conversion, replay/conflict rollback, name ambiguity, invalid references, grouped/split allocations, genuine amount differences, duplicate-vs-instalment behavior, historical cutoffs, XSS-safe embedded data and coherent publication. The supplied-data end-to-end gate compares the July key and repeat-run export hashes.

Developer-only comparison (never imported by the application workflow):

```sh
PYTHONPATH=src python3.12 -m mini_mis.validate \
  --input /path/to/data \
  --output ./outputs/core \
  --reference /path/to/data/answer_key_july \
  --month 2026-07 \
  --report ./docs/evidence/july-validation.json
```

`scripts/check_dashboard.cjs` optionally checks the rendered report offline with Playwright. It verifies every month/card against JSON, the July exception filter and desktop/mobile overflow. Configure `PLAYWRIGHT_MODULE` and `CHROME_EXECUTABLE` if those tools are outside normal lookup paths. Browser screenshots stay under ignored `outputs/`.

## Docker packaging

The Dockerfile needs no Python package download. Docker is unavailable in the current authoring environment, so this path is provided but has not been executed:

```sh
docker build -t zenalyst-mini-mis .
mkdir -p outputs/docker
docker run --rm --user "$(id -u):$(id -g)" \
  -v /absolute/path/to/data:/data:ro \
  -v "$PWD/outputs/docker:/output" \
  zenalyst-mini-mis --input /data --output /output
```

## AI rules engine

Copy `.env.example` to `.env`, set a provider-issued key locally and pass the file explicitly:

```sh
./run --env-file .env --input /path/to/data --output ./outputs/bonus \
  --rules /path/to/bonus/rules_sample.md --verbose
```

NVIDIA defaults to `https://integrate.api.nvidia.com/v1` and `nvidia/nemotron-3.5-super-vl-120b-a12b`. `MIS_MODEL_API_KEY` holds the secret; `NVIDIA_API_KEY` is also accepted. The FreeAI alternative uses provider `freeai`, base URL `https://www.freeai.com/api/v1` and model `auto/coding:free`, with a separate FreeAI key. A custom HTTPS host requires provider `compatible`.

A new compilation sends only the written rules, supported schema and SAP party IDs/names/types to the selected provider. Invoice amounts, vouchers and bank rows stay local. It never sends a screenshot or prints model reasoning. `.env` and model caches stay out of Git.

A compiled plan is cached by rules/master/provider/model/prompt/schema identity. Applying the same plan is local and repeatable. The output includes `standard_records.csv` and an inspectable `compiled_rules.json`; field lineage is in SQLite. Missing keys, unsupported or contradictory rules and stale plans fail explicitly without replacing the previous generation.

To apply a previously reviewed plan without provider access:

```sh
./run --input /path/to/data --output ./outputs/offline \
  --rules /path/to/bonus/rules_sample.md \
  --rules-plan ./outputs/bonus/compiled_rules.json
```

Developer-only bonus comparison:

```sh
PYTHONPATH=src python3.12 -m mini_mis.validate_rules \
  --actual ./outputs/bonus/standard_records.csv \
  --expected /path/to/bonus/expected_july_standard_records.csv \
  --month 2026-07 --report ./docs/evidence/bonus-july-validation.json
```

See [the HTML run guide](docs/how-to-run.html) for setup, data placement, outputs, cache/review behavior, provider configuration and troubleshooting.

## Remaining scope and limitations

Matching uses bounded group search and evidence heuristics. Oversized or tied cases remain unresolved instead of being guessed. A full operator review workflow and in-place source corrections are not implemented. Accepted decisions are persisted with evidence; the current implementation does not persist every rejected candidate. Normalization is re-run per snapshot, so extending the input may provide new evidence; reproducibility means the same complete inputs, engine and settings yield the same exports, not that historical interpretation can never improve.

SQLite is the single-client local baseline. The supplied design documents explain the PostgreSQL/tenant/worker evolution for 50 clients; that future scale has not been benchmarked. Repository publication is an explicitly authorized handover step. The application does not send hiring emails or submit the assignment. The private GitHub repository is published under the user’s authorization; the initial implementation passed GitHub Actions.


## Review package

- [Run guide](docs/how-to-run.html), [reviewer guide](docs/REVIEWER_GUIDE.md) and [quality decisions](docs/QUALITY.md).
- [Design baseline](docs/design/index.html): detailed PRD, TRD, HLD and LLD.
- [Submission exports](submission/README.md): curated files for review, separate from local state.
- [July core evidence](docs/evidence/july-validation.json) and [July bonus evidence](docs/evidence/bonus-july-validation.json).

Keep this assignment repository private for the intended reviewers. Original transaction inputs are supplied separately; credentials, local caches/databases and the credential screenshot are excluded. GitHub displays HTML source; clone/download and open the HTML files locally to view the formatted guides.
