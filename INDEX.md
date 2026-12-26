# M-RIA 仓库总索引

本页用于查找仓库各部分的实际入口、源码、研究原件和发行成果。[项目主页](README.md)负责项目介绍，[文档总索引](docs/README.md)负责文档阅读导航。查阅规范、研究结论和版本状态时，以对应原件及登记记录为准。

## 1. 常用入口

| 我想要 | 入口 |
| --- | --- |
| 运行现有模型示例 | [快速入门](docs/quickstart.md) → [统一工程入口](engineering/__main__.py) |
| 查找参考模型及计算程序 | [IRRM 模型与变量](docs/model.md) · [M4 冻结参考引擎](proposals/RP-004/v0.3/irrm_engine.py) |
| 查看研究进度、授权及下一阶段 | [研发系列登记册](governance/series.md) · [提案登记册](governance/proposals.md) · [审议状态](reviews/STATUS.md) |
| 开发、提交或审查代码 | [贡献指南](CONTRIBUTING.md) · [分支与集成](governance/branch-management.md) · [工程质量门禁](governance/quality-gates.md) |
| 获取发行版及引用信息 | [GitHub Releases](https://github.com/qingranawa/M-RIA/releases) · [变更记录](CHANGELOG.md) · [引用信息](CITATION.cff) |

## 2. 全仓目录与职责

| 实际目录 | 职责与主要入口 |
| --- | --- |
| [modules/](modules/) | 历史研究原件及旧路径兼容入口；现行模块导航见下表。 |
| [engineering/](engineering/) | 公共调用、模型注册与调度、计算适配、统计和证据回放、构造测试、治理验证工具、应用原型。 |
| [research/](research/) | 跨阶段研究准备、数据 Schema、研究索引与迁移登记、通用验证工具；公开夹具与原始证据按其权限范围分开管理。 |
| [proposals/](proposals/) | 历史研究提案、各版本规范、参考实现及验收原件；新模块研究提案也可能在所属模块目录。 |
| [standards/](standards/) | 历史框架标准和候选规范，保留原版本与原路径。 |
| [reviews/](reviews/) | 全仓审议状态与公共裁定记录；模块专项审议在相应模块下查找。 |
| [archives/](archives/) | 历史送审 ZIP 原始文件与 [SHA-256 清单](archives/SHA256SUMS.txt)，用于复验和历史追溯。 |
| [docs/](docs/) | 总体架构、运行指南、战略、数据管理、治理与发行审查文档。[文档阅读导航](docs/README.md)。 |
| [ci/](ci/) 与 [.github/workflows/](.github/workflows/) | 机器可读验收矩阵与实际 GitHub Actions 工作流；检查定义、触发范围及保护状态见 MQG 登记。 |
| [.github/](.github/) | 议题、PR 模板及仓库协作配置。 |

## 3. 模块地图

| 层级／模块 | 当前实际入口 |
| --- | --- |
| 科学模型 · IRRM | [模块索引](research/IRRM/README.md) · [研发资料](modules/IRRM/research/) · [审议](modules/IRRM/reviews/) · [GJ-1](docs/gj1.md) |
| 科学模型 · JIRRM | [模块索引](research/JIRRM/README.md) · [研究提案](modules/IRRM/extensions/JIRRM/research/proposals/) · [审议](modules/IRRM/extensions/JIRRM/reviews/) |
| 科学模型 · RICM | [模块索引](research/RICM/README.md) · [研发资料](modules/RICM/research/) · [审议](modules/RICM/reviews/) |
| 核心工程 · CORE | [模块索引](research/CORE/README.md) · [公共模型调用契约](research/CORE/docs/technical/core-model-contract.md) · [注册与调度说明](research/CORE/docs/technical/core-v003-dispatcher.md) · [实际代码](engineering/v003_registry.py) |
| 核心工程 · ENG | [模块索引](research/ENG/README.md) · [技术说明](research/ENG/docs/technical/README.md) · [源码与测试](engineering/) |
| 应用生态 · MAE | [管理入口](MAE/README.md) · [产品规划](governance/mae.md)；现有工程原型见下节；独立产品研发尚未启动。 |
| 科学验证基础设施 | [战略与治理](governance/research-validation.md) · [现有验证工具](research/validation/) · [设施开发分支](https://github.com/qingranawa/M-RIA/tree/research-validation/dev) |

## 4. 可运行成果和参考资产

以下为当前仓库另设 [results/](results/) 成果入口。以下为现有源码入口，使用时核对所选提交、适用范围及其测试证据。

| 资产 | 实际源码及说明 |
| --- | --- |
| IRRM 冻结参考引擎与试评工具 | [M4 引擎](proposals/RP-004/v0.3/irrm_engine.py) · [M4 验证程序](proposals/RP-004/v0.3/validate.py) · [M5 试评与验证目录](proposals/RP-005/v0.4/) · [联合研究工具](proposals/RP-006/v0.2/) |
| CORE 模型注册、调用契约和调度 | [调用契约](engineering/model_contract.py) · [注册实现](engineering/v003_registry.py) · [工程架构指南](docs/architecture.md) |
| ENG 构造运行及报告、SDK、CLI 原型 | [工程入口](engineering/__main__.py) · [离线工作台源码](engineering/v003_workbench.py) · [本机工作台说明](research/ENG/docs/technical/v0.0.3-offline-workbench.md) |
| 研究准备与构造验证工具 | [PREP-02](research/PREP-02/README.md) · [IRRM 统计审计](engineering/m5e_statistics_audit.py) · [JR02 资源核查](engineering/jr02_resource_reconciliation.py) · [RICM 准备工具](engineering/v003_ricm_readiness.py) |
| 自动质量检查与复现 | [MQG 登记](governance/quality-gates.md) · [验收矩阵](ci/acceptance-matrix.json) · [工作流](.github/workflows/) · [冻结登记册](engineering/baseline_registry.json) |
| 规范及研究依据 | [历史规范](standards/) · [研究提案](proposals/) · [审议记录](reviews/) · [机器治理登记册](governance/governance_registry.json) |

工程发行、候选模型、研究准备工具和正式科学成果分别登记。源代码可运行、构造验证通过或工程发行完成，并不等同于该科学模型已经正式发布；查证以[正式成果登记与审议](governance/review-management.md)为准。

## 5. 主线、开发分支与历史发行

本页相对链接指向当前查看的分支。查看已经集成的公共基线及工程发行，请使用 [main](https://github.com/qingranawa/M-RIA/tree/main)、[Tags](https://github.com/qingranawa/M-RIA/tags) 和[发行记录](https://github.com/qingranawa/M-RIA/releases)。最新未集成的研发及其 PR 请选择对应维护分支：

| 研发范围 | 分支 |
| --- | --- |
| CORE 公共架构 | [CORE/dev](https://github.com/qingranawa/M-RIA/tree/CORE/dev) |
| ENG 公共工程 | [ENG/dev](https://github.com/qingranawa/M-RIA/tree/ENG/dev) |
| IRRM 与 JIRRM（现行所属分支） | [IRRM/dev](https://github.com/qingranawa/M-RIA/tree/IRRM/dev) |
| RICM | [RICM/dev](https://github.com/qingranawa/M-RIA/tree/RICM/dev) |
| 公共治理 | [governance/integration](https://github.com/qingranawa/M-RIA/tree/governance/integration) |
| 科学验证设施 | [research-validation/dev](https://github.com/qingranawa/M-RIA/tree/research-validation/dev) |

既有历史原件不要随目录改革搬移、改写或重复登记。参阅[历史归档](archives/) · [冻结清单](engineering/baseline_registry.json) · [工程发行审查](docs/releases/) · [长期战略](docs/strategy/README.md)。

## 6. 三大核心与五大支撑目录

| 目录 | 职责 |
| --- | --- |
| [research/](research/) | 五个模块的研究及工程研发；历史材料通过登记引用。 |
| [results/](results/) | 实际成果与版本化交付。 |
| [MAE/](MAE/) | 应用生态治理、产品与接口规划；尚未开展产品研发。 |
| [governance/](governance/) | 公共制度、决议及登记。 |
| [engineering/](engineering/) | 公共工程代码、运行、测试与构建。 |
| [archives/](archives/) | 历史原件及归档。 |
| [docs/](docs/) | 项目说明和文档总索引。 |
| [.github/](.github/) | 平台配置与实际工作流。 |

历史材料继续原路径保管，`modules/` 中的旧活动导航已改为兼容入口。
