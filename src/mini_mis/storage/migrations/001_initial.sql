-- Initial application schema: immutable source revisions and run-scoped decisions.
-- Integer paise throughout. Per-client/account SQLite database in MVP.
PRAGMA foreign_keys = ON;
CREATE TABLE run (
  run_id TEXT PRIMARY KEY, input_hash TEXT NOT NULL, config_hash TEXT NOT NULL,
  engine_version TEXT NOT NULL, normalization_version TEXT NOT NULL,
  alias_version TEXT NOT NULL, rule_hash TEXT,
  state TEXT NOT NULL CHECK(state IN ('staging','validated','ready','published','failed')),
  started_at TEXT NOT NULL, finished_at TEXT, error_code TEXT
);
CREATE TABLE import_batch (
  batch_id INTEGER PRIMARY KEY, run_id TEXT NOT NULL REFERENCES run,
  source TEXT NOT NULL CHECK(source IN ('sap','tally','bank')),
  filename TEXT NOT NULL, file_hash TEXT NOT NULL, row_count INTEGER NOT NULL,
  UNIQUE(run_id,source)
);
CREATE TABLE opening_balance (
  run_id TEXT PRIMARY KEY REFERENCES run, as_of TEXT NOT NULL,
  book_paise INTEGER NOT NULL, bank_paise INTEGER NOT NULL,
  source_hash TEXT NOT NULL
);
CREATE TABLE source_record (
  record_pk INTEGER PRIMARY KEY,
  source TEXT NOT NULL CHECK(source IN ('sap','tally','bank')),
  source_id TEXT NOT NULL,
  UNIQUE(source,source_id), UNIQUE(record_pk,source)
);
CREATE TABLE raw_revision (
  revision_pk INTEGER PRIMARY KEY, record_pk INTEGER NOT NULL REFERENCES source_record,
  content_hash TEXT NOT NULL, payload_json TEXT NOT NULL,
  first_batch_id INTEGER NOT NULL REFERENCES import_batch,
  source_row_no INTEGER NOT NULL, UNIQUE(record_pk,content_hash),
  UNIQUE(record_pk,revision_pk)
);
CREATE TABLE run_record (
  run_id TEXT NOT NULL REFERENCES run, record_pk INTEGER NOT NULL,
  revision_pk INTEGER NOT NULL, source_row_no INTEGER NOT NULL,
  PRIMARY KEY(run_id,record_pk),
  FOREIGN KEY(record_pk,revision_pk) REFERENCES raw_revision(record_pk,revision_pk)
);
CREATE TABLE party (
  party_id TEXT PRIMARY KEY, canonical_name TEXT NOT NULL,
  party_type TEXT NOT NULL CHECK(party_type IN ('customer','vendor'))
);
CREATE TABLE party_alias (
  alias_norm TEXT NOT NULL, party_id TEXT NOT NULL REFERENCES party,
  alias_version TEXT NOT NULL, evidence_json TEXT NOT NULL,
  PRIMARY KEY(alias_version,alias_norm,party_id)
);
CREATE TABLE party_snapshot (
  run_id TEXT NOT NULL REFERENCES run, party_id TEXT NOT NULL REFERENCES party,
  canonical_name TEXT NOT NULL,
  party_type TEXT NOT NULL CHECK(party_type IN ('customer','vendor')),
  PRIMARY KEY(run_id,party_id)
);
CREATE TABLE txn (
  revision_pk INTEGER PRIMARY KEY REFERENCES raw_revision,
  source TEXT NOT NULL CHECK(source IN ('sap','tally','bank')),
  txn_date TEXT NOT NULL, direction TEXT NOT NULL CHECK(direction IN ('in','out')),
  amount_paise INTEGER NOT NULL CHECK(amount_paise > 0),
  party_text TEXT NOT NULL,
  narration TEXT NOT NULL, reference_raw TEXT,
  UNIQUE(revision_pk,source)
);
CREATE TABLE resolved_txn (
  run_id TEXT NOT NULL, record_pk INTEGER NOT NULL, party_id TEXT,
  reference_norm TEXT, normalization_version TEXT NOT NULL,
  evidence_json TEXT NOT NULL, PRIMARY KEY(run_id,record_pk),
  FOREIGN KEY(run_id,record_pk) REFERENCES run_record,
  FOREIGN KEY(run_id,party_id) REFERENCES party_snapshot
);
CREATE TABLE invoice (
  revision_pk INTEGER PRIMARY KEY,
  source TEXT NOT NULL DEFAULT 'sap' CHECK(source='sap'),
  document_type TEXT NOT NULL CHECK(document_type IN ('Sales','Purchase')),
  net_paise INTEGER NOT NULL, gst_paise INTEGER NOT NULL,
  gross_paise INTEGER NOT NULL CHECK(gross_paise > 0), due_date TEXT NOT NULL,
  FOREIGN KEY(revision_pk,source) REFERENCES txn(revision_pk,source)
);
CREATE TABLE voucher (
  revision_pk INTEGER PRIMARY KEY,
  source TEXT NOT NULL DEFAULT 'tally' CHECK(source='tally'),
  voucher_type TEXT NOT NULL CHECK(voucher_type IN ('Receipt','Payment','Journal')),
  FOREIGN KEY(revision_pk,source) REFERENCES txn(revision_pk,source)
);
CREATE TABLE bank_line (
  revision_pk INTEGER PRIMARY KEY,
  source TEXT NOT NULL DEFAULT 'bank' CHECK(source='bank'),
  value_date TEXT NOT NULL, balance_paise INTEGER NOT NULL,
  bank_reference TEXT NOT NULL,
  FOREIGN KEY(revision_pk,source) REFERENCES txn(revision_pk,source)
);
CREATE TABLE candidate (
  run_id TEXT NOT NULL REFERENCES run, candidate_id TEXT NOT NULL,
  kind TEXT NOT NULL CHECK(kind IN ('sap_tally','tally_bank')),
  participants_json TEXT NOT NULL, score_millionths INTEGER NOT NULL,
  rule_id TEXT NOT NULL, decision TEXT NOT NULL
    CHECK(decision IN ('accepted','review','rejected')),
  evidence_json TEXT NOT NULL, PRIMARY KEY(run_id,candidate_id)
);
CREATE TABLE match_group (
  run_id TEXT NOT NULL REFERENCES run, group_id TEXT NOT NULL,
  PRIMARY KEY(run_id,group_id)
);
CREATE TABLE match_edge (
  run_id TEXT NOT NULL, group_id TEXT NOT NULL, edge_id TEXT NOT NULL,
  left_pk INTEGER NOT NULL, left_source TEXT NOT NULL,
  right_pk INTEGER NOT NULL, right_source TEXT NOT NULL,
  match_type TEXT NOT NULL CHECK(match_type IN ('exact','fuzzy','review')),
  confidence_millionths INTEGER NOT NULL CHECK(confidence_millionths BETWEEN 0 AND 1000000),
  left_cash_paise INTEGER NOT NULL CHECK(left_cash_paise >= 0),
  right_cash_paise INTEGER NOT NULL CHECK(right_cash_paise >= 0),
  rule_id TEXT NOT NULL, reason TEXT NOT NULL, evidence_json TEXT NOT NULL,
  PRIMARY KEY(run_id,edge_id), UNIQUE(run_id,left_pk,right_pk),
  FOREIGN KEY(run_id,group_id) REFERENCES match_group,
  FOREIGN KEY(run_id,left_pk) REFERENCES run_record,
  FOREIGN KEY(run_id,right_pk) REFERENCES run_record,
  FOREIGN KEY(left_pk,left_source) REFERENCES source_record(record_pk,source),
  FOREIGN KEY(right_pk,right_source) REFERENCES source_record(record_pk,source),
  CHECK((left_source='sap' AND right_source='tally') OR
    (left_source='tally' AND right_source='bank')),
  CHECK(match_type != 'review' OR (left_cash_paise=0 AND right_cash_paise=0))
);
CREATE TABLE invoice_settlement_policy (
  run_id TEXT NOT NULL REFERENCES run, invoice_pk INTEGER NOT NULL,
  expected_cash_paise INTEGER CHECK(expected_cash_paise > 0),
  tds_rate_text TEXT, evidence_json TEXT NOT NULL,
  status TEXT NOT NULL CHECK(status IN ('resolved','review')),
  PRIMARY KEY(run_id,invoice_pk),
  FOREIGN KEY(run_id,invoice_pk) REFERENCES run_record,
  CHECK(status!='resolved' OR expected_cash_paise IS NOT NULL)
);
CREATE TABLE exception (
  run_id TEXT NOT NULL REFERENCES run, record_pk INTEGER NOT NULL,
  exception_type TEXT NOT NULL CHECK(exception_type IN
    ('unmatched','duplicate','amount_mismatch','needs_review')),
  note TEXT NOT NULL, related_record_pk INTEGER REFERENCES source_record,
  evidence_json TEXT NOT NULL, PRIMARY KEY(run_id,record_pk),
  FOREIGN KEY(run_id,record_pk) REFERENCES run_record
);
CREATE TABLE monthly_snapshot (
  run_id TEXT NOT NULL REFERENCES run, month TEXT NOT NULL,
  summary_json TEXT NOT NULL, exceptions_json TEXT NOT NULL,
  checksum TEXT NOT NULL,
  PRIMARY KEY(run_id,month)
);
CREATE TABLE rule_plan (
  rule_hash TEXT PRIMARY KEY, compiler_version TEXT NOT NULL,
  model_id TEXT NOT NULL, prompt_hash TEXT NOT NULL,
  dsl_json TEXT NOT NULL, diagnostics_json TEXT NOT NULL,
  status TEXT NOT NULL CHECK(status IN ('valid','rejected'))
);
CREATE TABLE standard_record (
  run_id TEXT NOT NULL, record_pk INTEGER NOT NULL,
  rule_hash TEXT NOT NULL REFERENCES rule_plan, txn_date TEXT NOT NULL,
  party_id TEXT, direction TEXT NOT NULL CHECK(direction IN ('in','out')),
  amount_paise INTEGER NOT NULL CHECK(amount_paise > 0), category TEXT NOT NULL,
  reference TEXT NOT NULL, flags TEXT NOT NULL, lineage_json TEXT NOT NULL,
  PRIMARY KEY(run_id,record_pk), FOREIGN KEY(run_id,record_pk) REFERENCES run_record
);
CREATE INDEX ix_txn_candidate ON txn(source,direction,txn_date,amount_paise);
CREATE INDEX ix_resolved_party ON resolved_txn(run_id,party_id,record_pk);
CREATE INDEX ix_resolved_reference ON resolved_txn(run_id,reference_norm,party_id);
CREATE INDEX ix_run_revision ON run_record(run_id,revision_pk);
CREATE INDEX ix_edge_right ON match_edge(run_id,right_pk,match_type);
CREATE INDEX ix_exception_type ON exception(run_id,exception_type);
CREATE INDEX ix_snapshot_month ON monthly_snapshot(month,run_id);
