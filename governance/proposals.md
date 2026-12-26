# 研究提案登记册

历史 IRRM 编号保留，不为 RP-001 至 RP-006 虚构新的流水号。具体版本、范围和裁定见[审议状态](../reviews/STATUS.md)及各原始目录。

| 原编号 | 系列 | 原始入口 | 当前状态与已裁定范围 |
|---|---|---|---|
| RP-001 Rev.3 | IRRM | [原材料](../proposals/RP-001/Rev.3/) | G1 决策规范与抽象逻辑 |
| RP-002 v0.2 | IRRM | [原材料](../proposals/RP-002/v0.2/) | 候选构念与四臂试评 |
| RP-003 v0.2 | IRRM | [原材料](../proposals/RP-003/v0.2/) | 候选测量及构造用例 |
| RP-004 v0.3 | IRRM | [原材料](../proposals/RP-004/v0.3/) | 候选引擎及构造用例 |
| RP-005 v0.4 | IRRM | [原材料](../proposals/RP-005/v0.4/) | M5-P 协议与工具构造复验 |
| RP-006 v0.2 | IRRM | [原材料](../proposals/RP-006/v0.2/) | 联合方案及工具构造复验 |
| RP-007 v0.3 | JR / R-JR01-001 | [原始包与勘误包归档](../proposals/RP-007/v0.3/)；[独立理论复核报告](../modules/IRRM/research/M5E-JR01/JR01独立理论复核与限定范围验收建议.md)；[正式裁定](../modules/IRRM/extensions/JIRRM/reviews/JR01-JR02-2026-12-06-正式裁定.md) | JR01 理论与概念限定范围验收通过；M5-E/GJ-1/实证均未验收 |

历史文件摘要、阶段、范围及迁移快照 SHA 见[冻结登记](../engineering/baseline_registry.json)；原始 ZIP 和摘要见[归档](../archives/)。历史迁移基线为 `b0a6226df168b782d35c174708a57e9255de2c92`，不推定其为每项研究的独立裁定提交。

所有历史版本的原始路径、摘要、阶段、登记状态和原包见[逐项历史索引](../research/IRRM/docs/references/history.md)。RP-001 至 RP-006 的登记仅表示 IRRM 历史分类，不分配新的 R-IRRM 流水号。R-JR01-001 已登记为 RP-007 的映射，不得再次分配。新分配编号须先核对本登记册和已批准提案，JR01 至 JR06 分开管理流水号。

## 新提案登记

新提案按系列归入 `modules/{系列}/research/proposals/{提案编号}/{版本}/`；JR 按阶段归入 `modules/IRRM/extensions/JIRRM/research/proposals/{JR阶段}/{提案编号}/{版本}/`。每个登记版本须含实际文件，版本目录与机器登记保持一致。待归档表示尚未取得版本和文件；研究中、候选、研究验收通过及正式发布须登记实际版本。研究验收须关联审议依据，正式发布须另有独立正式成果登记及发布裁定。

新增提案逐项加入下表，系列列使用研发系列代号，版本列列出所有版本，状态使用待归档、候选、研究中、研究验收通过或正式发布。机器登记与本表须同步。历史映射占用的编号不得另行分配。

| 编号 | 系列 | 版本 | 状态 | 当前附加状态 |
|---|---|---|---|---|
| R-JR02-001 | JR | v0.1 | 研究中 | PR #14 于 2026-12-06 07:16:16 UTC 合并；纯理论第一阶段曾于 07:17:33 UTC 启动（历史登记：[`faaf4a0db2e30c007dccfc5a78748543cfd1e58d`](https://github.com/qingranawa/M-RIA/commit/faaf4a0db2e30c007dccfc5a78748543cfd1e58d)）；续跑待资源核对，尚未验收 |
| R-RICM-001 | RICM | v0.1、v0.2 | 研究中 | [独立专项立项提案](../modules/RICM/research/proposals/R-RICM-001/v0.1/proposal.md)；[有条件批准登记](../modules/RICM/reviews/ricm-1-conditional-approval-2026-12-24.md)，[启动条件与资源锁定登记](../modules/RICM/reviews/ricm-1-activation-readiness-2026-12-24.md)，[实际启动登记](../modules/RICM/reviews/ricm-1-start-record-2026-12-24.md)（2026-12-24T14:48:47Z），尚无研究验收；[v0.2 资源覆盖与零人工工作窗](../modules/RICM/research/proposals/R-RICM-001/v0.2/proposal.md)仅待审，现行 v0.1、授权范围及资源锁不变 |

## 前瞻候选版本登记

依据 RES-001.01 的前瞻修订范围，下表登记候选版本的拟归档目标，不改变上表既有研究状态、条件批准、历史版本和原始路径。唯一机器权威为同目录 [治理登记](governance_registry.json) 的 `prospective_proposals`，按提案编号与版本联合识别，记录精确候选正文 SHA-256。

| 提案与版本 | 目标研发分支 | 拟归档目录 | 阶段状态 |
|---|---|---|---|
| `R-IRRM-001 v0.2` | IRRM/dev | `research/IRRM/proposals/R-IRRM-001/v0.2/` | 候选，未启动 |
| `R-JR02-001 v0.3` | JIRRM/dev | `research/JIRRM/proposals/R-JR02-001/v0.3/` | 候选，未启动 |
| `R-RICM-001 v0.3` | RICM/dev | `research/RICM/proposals/R-RICM-001/v0.3/` | 候选，未启动 |

前序版本原路径分别保留于各模块历史研发目录；未汇入主线的历史版本仍通过原研发分支追溯。主线登记候选拟归档路径时，目标研发分支尚未具备对应文件或签名提交属于待归档状态，不能据此认为候选已实施。归档后由对应研发分支核验实际正文摘要、唯一权威路径及历史版本兼容；同一编号及版本不能同时占用多个维护位置。正式生效、实际开工及科学阶段裁定另按已生效治理规范和独立证据执行，本表不作启动或验收裁定。
