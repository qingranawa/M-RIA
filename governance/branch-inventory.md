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

[PR #14](https://github.com/qingranawa/M-RIA/pull/14) 于 2026-12-06 07:16:16 UTC 合入 `IRRM/dev`。独立工作分支 `JR02/001-first-phase-research` 从合并后基线建立；纯理论第一阶段于 07:17:33 UTC 登记启动。仅确认历史启动事实；续跑待资源核对，尚未验收。以[主线存档的审议状态](https://github.com/qingranawa/M-RIA/blob/19c021602c8f249a9f0087533fb23d6a4272a416/reviews/STATUS.md)为据，不更改冻结基线或实证授权。


## 2026-12-26 JIRRM 独立分支迁移决定

依据 [JIRRM 分支迁移登记](branch-management.md#jirrm-独立研发分支迁移)及 RES-001.01，目标为 JIRRM/dev，保留 IRRM/dev `239778e524734f366f2e7380f212b308e3a82677` 上的既有历史（包括 #148、#163）及 JR02 原分支。新分支建立、同步后的实际 SHA、签名、受影响依赖及 MQG 记录在完成后独立补登；本次制度登记不虚构已经创建的分支或实际测试。

## 2026-12-24 RICM-1 启动登记

RICM/dev 从已验收主线 `ae3254bfe8eb6e981f35eab3f4f346fc86ec0caa` 的签名批准登记提交 `e03b3ad5ce48d36ae7e93b1170c0c36ebeec640e` 建立。RICM-1 于 2026-12-24T14:48:47Z [实际启动](../modules/RICM/reviews/ricm-1-start-record-2026-12-24.md)；后续 RICM 小分支向 RICM/dev 正常提交，不直接进入 main。
