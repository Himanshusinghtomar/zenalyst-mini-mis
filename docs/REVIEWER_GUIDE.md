# Reviewer guide

Start with [the detailed HTML run guide](how-to-run.html). GitHub displays HTML as source; clone/download the repository and open this file locally for the formatted guide.

Private repository: [Himanshusinghtomar/zenalyst-mini-mis](https://github.com/Himanshusinghtomar/zenalyst-mini-mis). Its [initial CI run](https://github.com/Himanshusinghtomar/zenalyst-mini-mis/actions/runs/49588879406) passed; original-data comparisons are recorded locally because confidential inputs are supplied separately.

Suggested review order:

1. Run the core command against the separately supplied data folder.
2. Open the generated dashboard and change the reporting month.
3. Inspect the exact CSV/JSON exports and the immutable generation manifest.
4. Run the developer July comparison with the supplied reference folder.
5. For the bonus, select a provider in a local `.env` file and run with `--rules`; inspect `compiled_rules.json` before reusing it offline with `--rules-plan`.
6. Read [the concise design note](DESIGN_NOTE.md), [SOLID/code-quality decisions](QUALITY.md), and [batch history](BATCHES.md).
7. For deeper detail, read the design baseline [PRD](design/prd.html), [TRD](design/trd.html), [HLD](design/hld.html), and [LLD](design/lld.html).

The current publication package excludes credentials, local state/caches and original transaction CSVs. Those source files are provided by the assignment owner separately. A local `.env` is never part of Git.

Core validation is measured on the supplied July key; October remains hidden. The bonus was compiled live with NVIDIA and matches all 874 July rows across 7,866 fields. It also has deterministic executor, cache, lineage and changed-rule tests. FreeAI remains configurable but unverified live. See `evidence/bonus-july-validation.json` for measured results.


![HTML run-guide preview](previews/how-to-run.png)
