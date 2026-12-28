# M-RIA | Micro-Regulatory Impact Assessment

[中文](README.md) | English

M-RIA is a research framework for evaluating proposed rules and institutional changes in small organizations. Its current research module, the Initiation Rationality Review Model (IRRM), studies whether a proposed investigation or institutional intervention warrants further research. It covers initiation criteria, indicator measurement, interval computation, configuration governance and review procedures.

## Research status

IRRM v0.4 remains a candidate, not a formally released or empirically validated model. M1–M4 passed acceptance within their respective scopes; M5-P, PREP-02 and RP-006 v0.2 passed synthetic tests. The status snapshot dated 2026-11-27 records zero real cases and zero independent human reviewers; M5-E is deferred. The candidate weights, threshold of 70 and scoring rubrics require empirical calibration and independent validation. Consult the [review status](governance/review-status.md) and original decisions for authoritative records.

The planned study separates calibration and independent validation cohorts, locks parameters before unblinding validation results, and requires organizational permission, blinded-review training and independent custody before real-case trials may begin. Synthetic test success is not evidence of empirical effectiveness.

## Quick start

Use Python 3.10 or later. The frozen reference tools use the standard library.

```sh
git clone https://github.com/qingranawa/M-RIA.git
cd M-RIA
python -m engineering status
python -m engineering engine --out ../mria-synthetic-demo
```

On systems where the Python 3 executable is named python3, substitute python3 for python. The output directory must not already exist. The demonstration uses synthetic fixtures only; it produces candidate calculations and a replayable archive, not an authorized institutional decision. See the [quick-start guide](docs/quickstart.md) for output interpretation.

## Candidate baselines

| Stage | Subject | Baseline |
| --- | --- | --- |
| M1 | G1 decision rules | [RP-001 Rev.3](research/IRRM/proposals/RP-001/Rev.3) |
| M2 | Indicator constructs | [RP-002 v0.2](research/IRRM/proposals/RP-002/v0.2) |
| M3 | SQS measurement standards | [RP-003 v0.2](research/IRRM/proposals/RP-003/v0.2) |
| M4 | Reference engine and configuration governance | [RP-004 v0.3](research/IRRM/proposals/RP-004/v0.3) |
| M5-P | Trial protocol and tools | [RP-005 v0.4](research/IRRM/proposals/RP-005/v0.4) |
| M5-E preparation | Screening, recruitment and preflight | [PREP-02](research/PREP-02/) |
| M5–M6 joint plan | Initiation, parameter locking, independent validation and release review | [RP-006 v0.2](research/IRRM/proposals/RP-006/v0.2) |

Historical baseline: [M-RIA v0.1 / IRRM v0.3](research/IRRM/standards/definitions/M-RIA_Framework_v0.1_IRRM_v0.3.md).

## Repository navigation

See the [repository index](INDEX.md), [research navigation](research/README.md), [usable result inventory](results/README.md), [application ecosystem](MAE/README.md) and [governance](governance/README.md). Shared engineering, archives, public documentation and GitHub settings are in their named top-level directories. Frozen source files remain at their historical locations.

## Documentation and development

- [Model and variables](docs/model.md)
- [Architecture and execution](docs/architecture.md)
- [Research governance](governance/README.md)
- [Research data management](docs/data-management.md)
- [GJ-1 evidence index](docs/gj1.md)
- [Strategic directions](docs/strategy/README.md)
- [Contribution guide](CONTRIBUTING.md)
- [Changelog](CHANGELOG.md)

Most detailed research documents are currently in Chinese. Frozen specifications and archives remain the reference for reproduction; updates require a new version and applicable review. Real cases, reviewer identities, access records and blinded data are held separately by authorized custodians, not submitted to the repository.

Long-term research includes multi-project initiation studies, a general calculator and agent skills based on validated methods. These are plans, not claims of released functionality.

## Citation and community

Use [CITATION.cff](CITATION.cff) and identify the exact commit or frozen proposal cited. See [CONTRIBUTING.md](CONTRIBUTING.md), [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) and [SECURITY.md](SECURITY.md). Do not include personal or confidential research data in public issues.

## Licensing

Software, reference engines, tests, build scripts and software configuration are licensed under [Apache-2.0](LICENSE). Original research reports, model specifications, measurement manuals, research proposals, figures and project documentation are licensed under [CC BY-SA 4.0](LICENSE-CC-BY-SA-4.0). These are licenses by material type, not alternative licenses for the same material. Third-party materials remain subject to their original terms. No trademark rights are granted. The licenses do not substitute for research authorization, consent or data-access permissions.
