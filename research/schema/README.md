# M-RIA research index schema

Version 1.0.0 is an opt-in additive index (`v1/research-record.schema.json`). It describes machine-checkable references and status without replacing frozen study protocols or source records. The Python checker uses the same contract and standard library only.

Required top-level fields: schema version, study id, stage and status. Detailed collections are optional to support planned studies and legacy stages. For information states, use explicit `unknown`, `not_obtained` or `not_applicable` status entries; do not encode these as fabricated values. A missing collection means “not migrated / not represented”, never zero or verified absent.

## Compatibility and migration

M1–M4 protocol/archive formats and M5 v0.4 synthetic fixtures remain authoritative in their original locations and are replayed by `engineering/regression.py`. PREP-01/PREP-02 CSV and Markdown remain source material. No historical index is generated from them in CI. New structured indexes may cite those files using relative source paths and stable IDs. Migrate prospectively, one record at a time, retaining source files and recording unavailable fields in `missing_fields`.

The index checker verifies shape-critical rules, source paths, identifiers and references, four arm labels, declared population labels and simple preregistered constraints. It does not establish source authenticity, scientific validity, successful independent human review, or whether a conclusion is warranted. Legacy documents without an index are explicitly outside these checks.
