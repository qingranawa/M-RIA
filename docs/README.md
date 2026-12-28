# M-RIA 文档总索引

这里是全仓库的阅读与研发导航入口。各项规范、研究资料和审议记录仍以链接指向的原件为准。

[返回项目主页](../README.md) · [快速入门](quickstart.md) · [审议状态](../governance/review-status.md) · [变更记录](../CHANGELOG.md)

## 1. 我应该先读什么？

| 目的 | 阅读顺序 |
|---|---|
| 了解 M-RIA | [长期战略规划](strategy.md) → [总体架构](architecture.md) → [研发系列登记册](../governance/series.md) |
| 运行模型或计算示例 | [快速入门](quickstart.md) → [IRRM 模型与变量](model.md) → [公共模型调用契约](../research/CORE/docs/technical/core-model-contract.md) |
| 查找当前研究及下一阶段 | [总体路线](strategy/roadmap.md) → [研究提案登记册](../governance/proposals.md) → [审议状态](../governance/review-status.md) |
| 提交 PR 或开展研发 | [研发治理](../governance/README.md) → [分支与集成](../governance/branch-management.md) → [MQG 质量门禁](../governance/quality-gates.md) |
| 进行科学验证 | [科学验证战略](../governance/research-validation.md) → [研究数据管理](data-management.md) → [验证工具](../research/validation/README.md) |

## 2. 总体架构和战略

- [工程架构与运行指南](architecture.md)：仓库结构、工程入口及运行方式。
- [长期战略规划](strategy.md)：全体系的长期目标、模型层与工程层、应用生态安排。
- [战略研究方向](research-directions.md)：研究方向及状态登记。
- [全体系战略入口](strategy/README.md)：
  [长期战略](strategy/long-term.md) · [研究方向](strategy/research-directions.md) · [总体路线](strategy/roadmap.md) · [研发优先级](strategy/priorities.md) · [战略调整记录](strategy/decisions.md)。
- [MAE 应用生态](../governance/mae.md)：Portal、Calc、Studio、Skill、Connect、Docs 与 CLI 的规划及依赖。

## 3. 科学模型与研究资料

| 模块 | 主要入口 | 研究与审议 |
|---|---|---|
| IRRM · 立项合理性审查模型 | [模块索引](../research/IRRM/README.md)、[模型与变量](model.md) | [研究索引](../research/IRRM/docs/overview/research.md)、[审议索引](../research/IRRM/docs/references/reviews.md) |
| JIRRM · 联合立项合理性模型 | [扩展模块索引](../research/JIRRM/README.md) | [研究提案](../research/JIRRM/docs/references/proposals.md)、[审议索引](../research/JIRRM/docs/references/reviews.md) |
| RICM · 规制影响分级模型 | [模块索引](../research/RICM/README.md) | [研究索引](../research/RICM/docs/overview/research.md)、[审议索引](../research/RICM/docs/references/reviews.md) |

### IRRM 研发阶段与规范

- [M1：RP-001 Rev.3](../research/IRRM/proposals/RP-001/Rev.3) · [M2：RP-002 v0.2](../research/IRRM/proposals/RP-002/v0.2) · [M3：RP-003 v0.2](../research/IRRM/proposals/RP-003/v0.2) · [M4：RP-004 v0.3](../research/IRRM/proposals/RP-004/v0.3)。
- [M5-P：RP-005 v0.4](../research/IRRM/proposals/RP-005/v0.4) · [PREP-02 实证准备](../research/PREP-02/README.md) · [M5–M6：RP-006 v0.2](../research/IRRM/proposals/RP-006/v0.2/README.md)。
- [GJ-1 准入与证据索引](gj1.md)：真实研究启动条件、证据位置及准入事项。
- [Round 2](../research/IRRM/stages/M5/M5-Round2/README.md) · [Round 2.1](../research/IRRM/stages/M5/M5-Round2/Round2.1/README.md) · [Round 3](../research/IRRM/stages/M5/M5-Round3/README.md) · [Round 4](../research/IRRM/stages/M5/M5-Round4/README.md)。
- [历史框架标准](../research/IRRM/standards/definitions/M-RIA_Framework_v0.1_IRRM_v0.3.md) · [研究提案原件目录](../research/IRRM/proposals) · [历史归档及摘要](../archives/SHA256SUMS.txt)。

## 4. 核心工程与应用

- [CORE 公共模型调用契约](../research/CORE/docs/technical/core-model-contract.md)：接口、输入输出及版本约定。
- [CORE v0.0.3 本机候选调度](../research/CORE/docs/technical/core-v003-dispatcher.md)：模型注册和调度入口。
- [ENG 模块索引](../research/ENG/README.md) · [ENG 技术入口](../research/ENG/docs/technical/README.md)。
- [工程源码与测试](../engineering/) · [工程审计 ENG-001](audit-eng-001.md) · [审计补正](audit-eng-001-corrections.md)。
- [MAE 产品规划](../governance/mae.md)：应用产品与核心工程的关系。

## 5. 研发治理

- [项目治理与规范变更](../governance/README.md)：负责人职责、工程与科学验收边界及路线。
- [M-RIA 项目基本定义与研发总纲](../governance/README.md#m-ria-项目基本定义与研发总纲)：项目性质、领域、三层体系、通用研究流程与材料格式。
- [统一术语、命名及编号登记](../governance/development.md#统一术语与编号规范)：模型版本、研究阶段、研究系列、GOV 与 RES 编号及历史兼容清单。
- [仓库目录职责与迁移映射](../governance/development.md#仓库结构盘点与迁移映射)：三大核心目录、五大支撑目录、全量历史兼容及待授权迁移。
- [研究模块内部结构与材料归属](../governance/development.md#研究模块内部结构与材料归属)：五模块详细目录、提案、阶段、标准、实验及验证材料的组织。
- [统一成果交付与登记](../governance/review-management.md#统一成果交付与登记)：成果类别、首批候选、准入及实际版本化交付。
- [研发与模块治理](../governance/development.md) · [分支与集成](../governance/branch-management.md) · [分支归属与迁移记录](../governance/branch-inventory.md)。
- [研发系列登记册](../governance/series.md) · [研究提案登记册](../governance/proposals.md) · [提案管理](../governance/proposal-management.md)。
- [分级审议与发布](../governance/review-management.md) · [全仓审议状态](../governance/review-status.md) · [贡献指南](../CONTRIBUTING.md)。
- 历史例外记录：[PR #15](../archives/governance/pr-15-open-source-readiness.md) · [PR #20](../archives/governance/pr-20-ci-exception.md) · [PR #21](../archives/governance/pr-21-ci-exception.md)。

## 6. 科学验证、证据与质量门禁

- [科学验证战略与基础设施治理](../governance/research-validation.md)：计算实验、AI 评审、资源计量与独立验证。
- [研究数据管理与隐私](data-management.md) · [研究索引与迁移登记](../research/indexes/README.md) · [研究数据 Schema](../research/schema/README.md) · [验证工具](../research/validation/README.md)。
- [MQG 质量门禁体系](../governance/quality-gates.md)：检查注册、适用范围及工程验收。
- [MQG、QC 与 MGB 术语及分支门禁登记](../governance/quality-gates.md#mgb-分支专属门禁)：MQG 统一定义 QC，MGB 负责分支适配，列明六个独有 MGB 和按需执行原则。
- [科学与文档检查明细](ci/checks.md) · [二十项检查机器登记](../engineering/ci/acceptance-matrix.json) · [术语字典](ci/terms-v1.json) · [版本策略](ci/version-policy.json)。
- [实际 GitHub Actions 工作流](../.github/workflows/)。

## 7. 工程发行与历史资料

- [v0.0.2 工程发布审查](releases/v0.0.2-engineering.md)。
- [v0.0.3 工程发布审查](releases/v0.0.3-engineering.md)。
- [v0.0.4 工程发行审查](releases/v0.0.4-engineering.md)。
- [GitHub Releases](https://github.com/qingranawa/M-RIA/releases) · [变更记录](../CHANGELOG.md) · [历史归档](../archives/)。
- [GitHub Release 双轨发行制度](../governance/review-management.md#github-release-发行制品规范)：完整源码、可用成果、独立模型包、版本清单与签名校验。

## 8. 如何查看正在研发的内容

本页链接以当前分支的文档树为准。正式归档与公共治理查看 [main](https://github.com/qingranawa/M-RIA/tree/main)，尚未集成的最新研发查看对应分支：

| 研发范围 | 分支 |
|---|---|
| 公共架构及治理 | [CORE/dev](https://github.com/qingranawa/M-RIA/tree/CORE/dev) |
| 公共工程 | [ENG/dev](https://github.com/qingranawa/M-RIA/tree/ENG/dev) |
| IRRM | [IRRM/dev](https://github.com/qingranawa/M-RIA/tree/IRRM/dev) |
| JIRRM | [JIRRM/dev](https://github.com/qingranawa/M-RIA/tree/JIRRM/dev) |
| RICM | [RICM/dev](https://github.com/qingranawa/M-RIA/tree/RICM/dev) |
| 科学验证设施 | [research-validation/dev](https://github.com/qingranawa/M-RIA/tree/research-validation/dev) |

### 已核验的在研状态入口（2026-12-27）

主线的原提案、模块说明与[审议状态](../governance/review-status.md)保存其登记、归档时的历史状态；尚未集成至主线的后续事实以各模块实际合并的审议与证据记录为准。以下是当前可核验的研发导航，不替代原记录，不产生新的科学批准或验收裁定。

| 模块 | 已生效或已归档的研发事实 | 尚待的科学条件 |
| --- | --- | --- |
| IRRM | [#170 指定 Windows 本机取证登记](https://github.com/qingranawa/M-RIA/pull/170)已合至 IRRM/dev，三项构造检查来源及原件完整性已独立核验。[#207 前瞻 v0.3 候选](https://github.com/qingranawa/M-RIA/pull/207)已归档。 | 原 GJ-1 正式签收、真实准入及 GJ-2/GJ-3/M6 未完成；前瞻候选尚未启动，独立 5,400 AI 等效秒上限实际待锁。 |
| JIRRM | [#190 独立分支切换锚](https://github.com/qingranawa/M-RIA/pull/190)已登记，并经 [#194 公共同步](https://github.com/qingranawa/M-RIA/pull/194)生效，保留历史 IRRM/dev 归属。历史资源池经 [#196 未结算封存决定](https://github.com/qingranawa/M-RIA/pull/196)登记；[#208 三版前瞻候选归档](https://github.com/qingranawa/M-RIA/pull/208)已合至 JIRRM/dev。 | 旧 16 小时池实际消耗及余额、v17 原件与第四轮独立复核仍未知或未恢复，不转入新池；旧阶段未验收。新 7,200 AI 等效秒上限待锁，前瞻候选未启动。 |
| RICM | 旧 RICM-1 经 [#116 启动登记](https://github.com/qingranawa/M-RIA/pull/116)与 [#120 首批研究工程集成](https://github.com/qingranawa/M-RIA/pull/120)，历史资源池经 [#189 未结算封存决定](https://github.com/qingranawa/M-RIA/pull/189)登记；[#209 前瞻 v0.4 候选](https://github.com/qingranawa/M-RIA/pull/209)已归档。 | 旧完整资源总额与余额、计量窗口和公开条目映射未核实；旧 RICM-1 尚未科学验收。新 3,600 AI 等效秒上限待锁，前瞻候选未启动，RICM-2 未获准入。 |

新批次分别适用 [RES-001.01](../governance/research-validation.md#6-res-00101-全面-ai-自主科研与自动化审议决议) 与 [#180](https://github.com/qingranawa/M-RIA/pull/180)、[#200](https://github.com/qingranawa/M-RIA/pull/200) 的候选登记。真实计量因子、全池绝对停止、原子预留及独立会话隔离和实际协议采用尚须核证；工程工具通过不构成科学启动。历史实际消费、旧余额及新批尚未得出可核验的实际耗用，不以预留或未启动状态记作零。本索引只指向已经合入的模块记录，不追溯改变科学裁定。

新增、迁移或废弃公共文档时同步更新本索引中的入口；研究进度以对应模块和审议登记为准。
