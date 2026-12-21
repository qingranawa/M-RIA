# M-RIA research index schema

Version 1.0.0 is an opt-in additive index (`v1/research-record.schema.json`). It describes machine-checkable references and status without replacing frozen study protocols or source records. The Python checker uses the same contract and standard library only.

Required top-level fields: schema version, study id, stage and status. Optional but typed collections cover metadata, sources, evidence, cases, metrics, four-arm experiment records, analysis plan, statistics, research/formal results, conclusions, acceptance and document references. Their semantics are enforced by `check_index.py`; malformed types, enums, undeclared properties and unknown links fail. The optional `extensions` object permits namespaced additive fields without changing core v1 semantics. For information states, use explicit `unknown`, `not_obtained` or `not_applicable` status entries; do not encode these as fabricated values. A missing collection means “not migrated / not represented”, never zero or verified absent.

## Compatibility and migration

M1–M4 protocol/archive formats and M5 v0.4 synthetic fixtures remain authoritative in their original locations and are replayed by `engineering/regression.py`. PREP-01/PREP-02 CSV and Markdown remain source material. No historical index is generated from them in CI. New structured indexes may cite those files using relative source paths and stable IDs. Migrate prospectively, one record at a time, retaining source files and recording unavailable fields in `missing_fields`.

The index checker validates the checked-in JSON Schema subset plus source file hashes, unique IDs, references, eligibility/configuration gates, four-arm allocation and denominator consistency, reviewer/blinding fields, population isolation, locked-plan constraints, exact count/sum/mean replays, result/report name uniqueness, stage acceptance preconditions and document hashes. It does not establish source authenticity, scientific validity, successful independent human review, or whether a conclusion is warranted. Legacy documents without an index are explicitly outside these checks.
