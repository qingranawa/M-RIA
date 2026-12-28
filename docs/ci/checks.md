# MQG / SQC and MQG / DQC

The RCI-01–10 and DCI-01–10 identifiers below are unchanged evidence and schema keys; they are not workflow names.

`engineering/ci/acceptance-matrix.json` is the machine-readable, versioned acceptance map for all twenty checks. Each quality run creates a separate ten-check report and an `acceptance-matrix-report.json` that adds current statuses and marks the other workflow as not run. `ERROR` blocks, `WARNING` asks for review, and `NOTICE` states an explicitly unmigrated or externally dependent scope.

## Research checks

| ID | Machine boundary |
|---|---|
| RCI-01 | Immutable source-commit and registry hashes; governance authorization records |
| RCI-02 | Frozen rule-to-reference implementation map and seven-suite deterministic replay |
| RCI-03 | Candidate W5/W7, score ranges and frozen 70-point candidate line |
| RCI-04 | JSON Schema, duplicate IDs, sources, hashes, states and evidence links |
| RCI-05 | Admission, configuration readiness and calculation eligibility |
| RCI-06 | A/B/C/D arm set, duplicate assignments, scores, block state and denominator parity |
| RCI-07 | Constructed/AI/human labels, blind requirement and statistical exclusion |
| RCI-08 | Preregistration source/version/lock, methods, missing-data rules, strata, allowed arms, n, unique names and exact simple statistics |
| RCI-09 | Seven frozen replay suites and byte/hash reproducibility artifacts |
| RCI-10 | M5-E acceptance requires actual indexed candidate/reviewer/authorization records |

## Documentation checks

| ID | Machine boundary |
|---|---|
| DCI-01 | Changed Markdown whitespace, heading levels, fenced code and basic table columns |
| DCI-02 | Versioned canonical/deprecated terminology dictionary; uncertain items are warnings |
| DCI-03 | Governance numbering plus local Markdown target/anchor validation |
| DCI-04 | Explicit evidence citation IDs and available-state references for migrated indexes |
| DCI-05 | Local links block; encoded paths supported; external URL probing is weekly/advisory |
| DCI-06 | Schema/version policy plus immutable historical baseline checks |
| DCI-07 | Report numbers map to unique statistics; `{{stat:name}}` is rendered from structured values |
| DCI-08 | Type-specific required sections and indexed deliverable file/hash checks |
| DCI-09 | Machine-readable graph from sources, evidence, cases, experiment, statistics, results, conclusions and documents |
| DCI-10 | Deterministic ZIP with sorted Markdown/JSON sources, rendered report values and SHA-256 manifest |

The generated reports also list manual scope. CI does not establish evidence authenticity, theoretical validity, reviewer identity independence, interpretive sufficiency or authorization authority. The PREP CSV adapter preserves source values but does not turn missing cells into zero, derive case eligibility, or backfill historical evidence. Existing M1–M5 source documents and frozen parameters are unchanged.
