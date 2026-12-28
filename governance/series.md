# 研发系列登记册

负责人未指定；各储备系列的具体依赖、模块基线和负责人在获准启动时登记。默认依赖 CORE 公共规范，具体版本及提交须逐项冻结。分支前缀为系列名；JR 使用 JR01–JR06，归属 IRRM/dev。系列与战略方向分开管理。

| 系列 | 范围与模块 | 状态 | 战略方向 |
|---|---|---|---|
| CORE | 总体框架及公共规范 | 治理维护 | 全体系 |
| IRRM | 立项合理性审查 | 研发中，v0.4 候选 | 现行研究 |
| JR | 联合立项，IRRM 扩展 JIRRM | SR-01 专项研究；JR02 第一阶段曾启动，续跑待资源对账，未验收 | SR-01 |
| RICM | 规制影响分级 | 历史概念与定性初步设计；新增专项研究储备 | 待确定 |
| G2 | 规制方案评价及审查 | 储备 | SR-02 |
| G3 | 规则试行及实施审查 | 储备 | 待确定 |
| POST | 实施后评估及退出 | 储备 | SR-03 |
| EVD | 证据管理及调查 | 储备 | 待确定 |
| PART | 利益相关方参与 | 储备 | 待确定 |
| CFG | 普适性及配置治理 | 储备；现有 IRRM 配置成果仍按原范围管理 | SR-04 |
| SEC | 反操纵与模型安全 | 储备 | SR-05 |
| AI | AI 辅助规制研究 | 储备 | SR-06 |
| ENG | 公共工程设施及审计 | 工程维护中 | 全体系 |
| DEV | 应用软件及工具开发 | 储备 | 待确定 |

IRRM 现行候选基线见[提案登记册](proposals.md)；CORE 历史基线见[历史规范](../research/IRRM/standards/definitions/M-RIA_Framework_v0.1_IRRM_v0.3.md)。RICM 历史概念与定性基线见[模块索引](../research/RICM/README.md)，无独立正式发布基线；其他储备系列尚无独立正式发布基线。JR 依赖 IRRM，具体版本和 SHA 待研究材料确认。

创建基线和现有分支见[分支登记](branch-inventory.md)。IRRM 的历史材料按[逐项索引](../research/IRRM/docs/references/history.md)核验。研究依赖在研究任务批准时登记具体规范版本、提案、提交 SHA 和适用范围；当前未取得的记录不得推定。SR-01 专项研究中，RP-007 v0.3 已通过 JR01 理论与概念限定范围验收。R-JR02-001 v0.1 启动条件已正式批准并锁定版本；[PR #14](https://github.com/qingranawa/M-RIA/pull/14) 于 2026-12-06 07:16:16 UTC 合入 `IRRM/dev`，第一阶段于同日 07:17:33 UTC 登记启动。当前续跑待资源对账，尚未正式验收，详见[启动裁定](../research/JIRRM/reviews/scientific/JR02启动条件修订正式裁定-2026-12-06.md)及[状态记录](review-status.md)。

可计算字段同时登记在[工程治理登记](governance_registry.json)，修改时同步本表及适用审议依据。自动核验边界见[治理检查说明](quality-gates.md)。
