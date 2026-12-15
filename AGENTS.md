# Project working agreement

The user requires readable, human-oriented code and SOLID principles.

- Give each module one clear responsibility. Prefer explicit names, immutable domain values and small functions.
- Keep business rules independent of SQLite, CLI, files, browser rendering and model providers.
- Introduce narrow Protocol interfaces at genuine external boundaries; avoid a class/interface for every function.
- Inject adapters into application services. Keep orchestration at the composition root.
- Use integer paise for money, explicit date formats, source-scoped string identities and recorded matching evidence.
- Test economic behavior and failure boundaries: repeat imports, ambiguity, grouped settlements, allocation conservation, month-end cutoffs and publication recovery.
- Runtime code must not read answer keys. Original transaction inputs and private state stay outside Git. Never commit secrets. The user authorized a GitHub handover including curated submission exports and design documents; publish only the reviewed submission files, not arbitrary local outputs or caches.
- Update docs/BATCHES.md as acceptance gates pass. Record deviations from the design docs rather than quietly changing contracts.
- Run `PYTHONPATH=src python3.12 -m unittest discover -s tests -v` and the supplied validation command before calling a batch complete.
