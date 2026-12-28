# PR #21 限范围主线集成例外

状态：已由仓库负责人批准，仅适用于开放的 PR #21。批准人：qingranawa。批准时间：2026-12-21 16:24:27 +08:00。批准时 PR head：`e0f009f0ef0891012467d094e63e250b9ec01d56`；原目标为 `ci/research-documentation`，批准目标为 `main`。登记编号：`PR-21-MAIN-20261221`。

本例外只允许 PR #21 的 `ci/research-schema-v2` → `main` 集成，且变更路径必须逐项属于以下清单：

- `.github/workflows/docs.yml`
- `.github/workflows/research.yml`
- `ci/acceptance-matrix.json`
- `docs/ci/checks.md`
- `docs/ci/terms-v1.json`
- `docs/ci/version-policy.json`
- `docs/governance/branch-inventory.md`
- `docs/governance/pr-21-ci-exception.md`
- `engineering/governance_registry.json`
- `research/indexes/README.md`
- `research/indexes/migration-register.json`
- `research/schema/README.md`
- `research/schema/migration-register.json`
- `research/schema/v1/research-record.schema.json`
- `research/validation/README.md`
- `research/validation/adapters.py`
- `research/validation/check_index.py`
- `research/validation/docs_check.py`
- `research/validation/quality.py`
- `research/validation/spec-coverage-v1.json`
- `research/validation/test_adapters.py`
- `research/validation/test_check_index.py`
- `research/validation/test_docs_check.py`
- `research/validation/test_quality.py`

本批准只裁定该 PR 的分支集成路径和上述文件范围，不代表独立代码审查、研究验收或模型发布认定。PR #21 关闭后例外失效。
