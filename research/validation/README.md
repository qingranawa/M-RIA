# Research and documentation checks

Run all deterministic checks locally:

```sh
python -m unittest engineering.governance_test research.validation.test_check_index research.validation.test_adapters research.validation.test_docs_check research.validation.test_quality
python -m engineering integrity
python -m engineering governance
python -m engineering regression all --out research-ci
python -m research.validation.quality research --out research-ci
python -m research.validation.quality docs --out docs-ci --base IRRM/dev
```

`engineering/ci/acceptance-matrix.json` is the stable 20-row map: every row names implementation, tests, CI location, machine scope and manual boundary. Both quality commands emit one JSON report containing all ten IDs for that gate plus `acceptance-matrix-report.json`, which combines the static map with current per-check results and clearly marks the other workflow's checks as not run here. `ERROR` blocks, `WARNING` and `NOTICE` remain visible. Indexed reports may use `{{stat:name}}`; DCI-07 checks the reference and DCI-10 includes the rendered value in the deterministic Markdown bundle. PR jobs attach the report, source regression artifacts, deterministic Markdown bundle, and graph file. A scheduled DCI-05 external URL probe classifies permanent, access-limited and temporary failures; it never blocks PRs.

The v1 research index is validated by the stdlib JSON Schema subset interpreter and semantic checks in `check_index.py`. The PREP-01/PREP-02 adapter reads the original CSV and produces an explicitly non-eligible draft index with `unknown` admission and missing-field records. It does not infer permissions, evidence links, scores or eligibility. A missing index means legacy records have not been migrated, not that the underlying values are zero or verified absent.

Automated checks cover deterministic structure, hashes, declared references, score ranges, case/arm denominators, population labels, blind and allocation fields, exact simple statistics, replay and document bundle consistency. Humans still determine evidence authenticity, construct validity, whether the statistical method is justified, reviewer independence in fact, and authorization sufficiency. A green check does not establish any of those findings.
