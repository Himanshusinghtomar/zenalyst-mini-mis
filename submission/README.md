# Curated submission exports

These files were generated from the supplied fictional construction-company data for private hiring review. They are derived outputs, not runtime transaction inputs.

- `core/`: July–September combined core CSV/JSON, self-contained dashboard and manifest.
- `bonus/`: all-source standard records and the actual inspected NVIDIA-compiled sample plan.
- `2026-07/`, `2026-08/`, `2026-09/`: the exact core scorer files plus standard rows projected for each month.

The July comparison finds 591/591 expected links, five/five exception identities/types, exact MIS values and all 874 standard records across 7,866 fields. August/September outputs are structurally checked but have no supplied answer keys. October is withheld.

Applying the saved sample plan offline produces byte-identical matches, exceptions, MIS and standard records to the provider-backed sample run. This plan is bound to the supplied rules text and SAP master; a changed rules file/master requires a newly compiled matching plan.

Original input CSVs, `.env`, the credential screenshot, databases and model caches are excluded. See `../docs/how-to-run.html` and `../docs/REVIEWER_GUIDE.md` for reproduction steps. The application never reads this submission folder unless the operator explicitly selects its compiled plan with `--rules-plan`.
