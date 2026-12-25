# 治理检查

`python -m engineering governance` 核验系列状态及维护模块、提案和历史映射、版本目录、正式成果登记、依赖、Markdown 路径及标题锚点。`python -m unittest engineering.governance_test` 运行正常与负向用例。历史完整性另由 `baseline_anchor.py` 和 `baseline_check.py` 独立检查。

机器登记见 [governance_registry.json](governance_registry.json)。系列状态使用 `reserve`、`existing`、`approved` 或 `governance`；已存在模块须指向历史依据，新启动须在所属模块 reviews 登记结构化 `decision`，包含 id、status=approved、path、actor、date、scope。新提案按[提案管理](../docs/governance/proposals.md)登记全部版本、路径、系列及状态，并同步 Markdown 表。

`formal_results` 与提案登记分离。每项包含 `id`、`module`、`module_version`、`path`、`proposal`、`proposal_version`、`source_review`、`scope`、`baseline`、`dependencies`、`decision` 和 `files`。基线和依赖含 `commit`、`path`、`version`、`proposal`、`scope`；来源审议含 `status=accepted`、`proposal`、`version`、`path`、`actor`、`date`、`scope`，按来源版本独立登记，后续提案版本变化不覆盖原依据；裁定含 `id`、`status`、`actor`、`date`、`scope`、`path`；文件清单逐项含 `path`、`sha256`。全部 formal 文件须登记并核对摘要。当前真实登记为空，隔离测试不构成发布。

CI 从 PR 事件取得编号、状态、目标和实际变更路径，核验三级分支归属及既有异常路径的范围和失效条件。常规 `ci/<任务> → main` 要求有编号的开放 PR，且完整变更清单非空、全部属于 `CI_MAIN_WORKFLOWS` 中明确列出的工作流路径；重命名同时核对两端。它不接受添加审批例外、改动清单外的工作流、治理代码、研究索引或引擎，也不判定 YAML 内容的权限和安全影响。适用规则见[分支管理](../docs/governance/branch-management.md)；正常路径无需例外登记；历史登记不构成批准，不自动批准新 PR。普通工程合并由负责人依据 PR 实际验证决定，不设置独立行政审批门禁。机器检查不证明科学性、授权或裁定真实性，不替代强制科学审议；外部链接内容不由此验证。

当前发布集成分支的公共同步只认本仓库 GitHub 开放 PR 的 `main → release/v0.0.1`。检查核对事件中的仓库标识、源和目标引用以及非空变更；本机手填分支名、fork 中的同名分支或其他发布目标不能通过该路径。这不构成正式发布或科学验收。

## 文档门禁运行

影子日志应记录 PR 编号、head、base、试合并提交、变更路径、已验签提交数与冻结原件数。核对本次提交身份后解释分类：`documentation` 为严格治理文档候选，`full` 保留完整验收，`blocked` 表示证据或文档检查失败。影子结果只供审查。遇到启动失败，先查实际工作流事件与运行注释；公开仓保留默认事件安全限制。

核实主线必需状态 `MQG / EQC / Trusted Documentation Gate`、`MQG / EQC / Regression (ubuntu-latest)`、`MQG / EQC / Regression (windows-latest)` 均来自 GitHub Actions 且要求严格最新基线。旧完整组名仅用于兼容历史流程，不将新旧状态混成一组，不在本分支启用主线治理文档的快速路径。检查作业的实际步骤：合格文档 PR 仍须完成两平台提交树与冻结原件核验，其他 PR 须完成原有完整回归、研究及文档检查。

证据缺失、PR 提交变化、规则漂移或门禁异常时恢复完整验收。停用时先关闭 `MRIA_DOCUMENTATION_FAST_PATH`，确认待合并 PR 已按当前基线重新获得完整验收，再调整相关必需状态或严格策略。

## 本分支 MQG 标识

本分支工作流按主线 MQG 规范命名；只改变显示名、入口文件及其精确调用引用，不改变运行条件、权限、作业 ID、检查内容或工件。GitHub 历史记录和冻结版本保留原名。

| 工作流 | 现行文件 | 旧文件（历史索引） |
| --- | --- | --- |
| MQG/EQC | `mqg-eqc.yml` | `acceptance.yml` |
| MQG/SQC | `mqg-sqc.yml` | `research.yml` |
| MQG/DQC | `mqg-dqc.yml` | `docs.yml` |
| MQG/GDC | `mqg-gdc.yml` | `governance-documentation.yml` |

RCI-01–10、DCI-01–10 仍是既有报告、证据及规则索引。研究与文档聚合展示 MQG 名称；外链诊断继续只作建议。本分支不配置单独的必需状态集合；主线和独立研究验证分支的既有严格规则保持原样。LQC 的主线七天非阻断试点不随此次命名迁移扩展。
