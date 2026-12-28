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

### 首次引导验收及切换登记（2026-12-26）

- 治理依据：RES-001.01 的实际生效合并提交 800ce07326e8bf82bb3ef11357e092719ac17147；[PR #186](https://github.com/qingranawa/M-RIA/pull/186) 已绑定机器治理锚，主线合并提交 0697514d4ec5bcd80655dced06e7b9dd62076d4c。
- 独立分支：JIRRM/dev 由历史唯一基点 239778e524734f366f2e7380f212b308e3a82677 创建，分支保护先行生效。[规则集 30560587](https://github.com/qingranawa/M-RIA/rules/30560587) 精确匹配该分支，禁止删除、非快进和绕过，要求签名及正常合并 PR、解决审查讨论、严格最新基线及 GitHub Actions 五项必需检查（App 15368）：MQG/EQC 的 Ubuntu、Windows Regression 与 Trusted Documentation Gate，MQG/SQC 的 Required Research Result，MQG/DQC 的 Required Documentation Result。
- 一次性引导：[PR #188](https://github.com/qingranawa/M-RIA/pull/188) 源 58e14b1b53c85560e7df9b065f6594b4998fdea0 的双父为历史锚与实际公共主线 0697514d4ec5bcd80655dced06e7b9dd62076d4c；2026-12-26 21:54:47（UTC+8）正常合并至 JIRRM/dev@610536d8578036145b2a926a2188e5eca8797b2b。源及合并均为 GitHub Verified OpenPGP；源新增区间 91 个提交签名全部 Verified。实际合并树 3af43a858069b118db9bccfbceccc59620fae155；独立复核 174 路径，原历史对象与 331 项冻结原件保持完整。
- PR验收：[EQC 双平台与可信门禁](https://github.com/qingranawa/M-RIA/actions/runs/51956161306)、[SQC](https://github.com/qingranawa/M-RIA/actions/runs/51956161371)、[DQC](https://github.com/qingranawa/M-RIA/actions/runs/51956161388) 全部通过，五项实际必需检查均成功，审查讨论全部解决。JIRRM/dev 合并后验证：[EQC](https://github.com/qingranawa/M-RIA/actions/runs/51957372886)、[SQC](https://github.com/qingranawa/M-RIA/actions/runs/51957372922)、[DQC](https://github.com/qingranawa/M-RIA/actions/runs/51957372954) 均成功（Ubuntu、Windows 回归通过，push 事件的可信文档通道按配置跳过）。
- 切换执行：本签名登记及其后续机器绑定经独立复核、完整 MQG 并合入 main 后，将公共基线分别正常同步至 JIRRM/dev、IRRM/dev；两目标实际可达该登记提交并验收后，按新独立路由受理 JIRRM 后续工作，不再沿用旧 JR→IRRM/dev 路径。原 JR 历史、原研究证据、阶段记录、资源台账和既有版本维持原样；前瞻候选登记与研究准入仍独立管理。

## 2026-12-24 RICM-1 启动登记

RICM/dev 从已验收主线 `ae3254bfe8eb6e981f35eab3f4f346fc86ec0caa` 的签名批准登记提交 `e03b3ad5ce48d36ae7e93b1170c0c36ebeec640e` 建立。RICM-1 于 2026-12-24T14:48:47Z [实际启动](../research/RICM/reviews/initiation/ricm-1-start-record-2026-12-24.md)；后续 RICM 小分支向 RICM/dev 正常提交，不直接进入 main。
