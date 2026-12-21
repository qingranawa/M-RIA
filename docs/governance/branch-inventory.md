# 分支归属与迁移记录

核对基线：2026-11-30，main 为 `d93a84873b0b404760439ebeefefe08d593ec0ce`。

| 分支 | 归属与处理 |
|---|---|
| CORE/dev、IRRM/dev、ENG/dev | 从上述 main 创建的长期集成分支；不包含本次待审治理变更 |
| CORE/001-governance-and-layout | 一次性治理迁移 PR，目标 main |
| engineering/eng-002-final-conformance-audit | 既有 ENG 候选，[PR #3](https://github.com/qingranawa/M-RIA/pull/3) 保持原目标和状态；依适用制度核验后由负责人决定 |
| engineering/eng-001-corrections、engineering/eng-001-repository-integration | 既有工程分支，保留不迁移 |
| docs/long-term-research-strategy、docs/remove-writing-preferences | 既有文档分支，保留不迁移 |

既有分支若需改归属，须先核对提交和 PR 差异、保护的历史材料及受影响依赖，再由项目负责人决定迁移方案。本次不改目标、关闭、删除或覆盖。治理改革按现行流程合入后，再将公共治理基线同步至维护中的模块分支，复核依赖。JR 小模块从 IRRM/dev 建立并向其提交 PR。

2026-11-30 远程 main 传统保护接口显示关闭，详细保护接口返回 403；rulesets 接口提示订阅限制。不得推定保护已启用，权限和保护由仓库管理员核实。
| ci/research-documentation | PR #20 Research/Documentation CI; 狭窄例外待独立审议，关闭 PR 后失效 |
| ci/research-schema-v2 | PR #21 M-RIA research index schema; 负责人批准的限范围 main 例外，关闭 PR 后失效 |

## 2026-12-06 JR01/JR02 裁定后的分支记录

正式签发记录、R-JR02-001 v0.1 提案和状态索引更新置于 `JR01/005-formal-ruling-jr02`，以 `IRRM/dev` 为基线并通过 PR #14 提交。清然于 2026-12-06 正式批准启动条件修订、锁定 v0.1 内容，并授权 PR #14 合并后立即启动。合并后从最新 `IRRM/dev` 建立独立 JR02 工作分支 `JR02/001-first-phase-research`；第一阶段限纯理论研究，不改变冻结基线或实证授权。
