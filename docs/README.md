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

- [M1：RP-001 Rev.3](../proposals/RP-001/Rev.3/) · [M2：RP-002 v0.2](../proposals/RP-002/v0.2/) · [M3：RP-003 v0.2](../proposals/RP-003/v0.2/) · [M4：RP-004 v0.3](../proposals/RP-004/v0.3/)。
- [M5-P：RP-005 v0.4](../proposals/RP-005/v0.4/) · [PREP-02 实证准备](../research/PREP-02/README.md) · [M5–M6：RP-006 v0.2](../proposals/RP-006/v0.2/README.md)。
- [GJ-1 准入与证据索引](gj1.md)：真实研究启动条件、证据位置及准入事项。
- [Round 2](../research/IRRM/stages/M5/M5-Round2/README.md) · [Round 2.1](../research/IRRM/stages/M5/M5-Round2/Round2.1/README.md) · [Round 3](../research/IRRM/stages/M5/M5-Round3/README.md) · [Round 4](../research/IRRM/stages/M5/M5-Round4/README.md)。
- [历史框架标准](../standards/M-RIA_Framework_v0.1_IRRM_v0.3.md) · [研究提案原件目录](../proposals/) · [历史归档及摘要](../archives/SHA256SUMS.txt)。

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

新增、迁移或废弃公共文档时同步更新本索引中的入口；研究进度以对应模块和审议登记为准。
