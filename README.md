# M-RIA | 微型规制影响评估

中文 | [English](README.en.md)

Micro-Regulatory Impact Assessment (M-RIA) is a research framework for evaluating proposed rules and institutional changes in small organizations. Its current research module is the Initiation Rationality Review Model (IRRM).

M-RIA 面向微型组织的制度制定与调整，研究规制影响评估的方法。当前主要研究模块为立项合理性审查模型 IRRM，涵盖立项条件、指标测量、区间计算、配置管理及审查程序。

全体系由科学模型（IRRM、JIRRM、RICM）、核心工程（CORE、ENG）和应用生态（MAE）组成；模型定义及研究、核心计算和用户应用各有独立职责。现行 [总体架构](docs/architecture.md) 说明各层关系。

仓库总入口为 [INDEX.md](INDEX.md)。现有 [文档总索引](docs/README.md) 提供文档阅读导航。

## 快速入门

使用 Python 3.10 或更高版本运行既有参考引擎的构造示例，无需安装第三方依赖。见[快速入门与结果说明](docs/quickstart.md)。引用本仓库请使用 [CITATION.cff](CITATION.cff)。

## 研发状态

IRRM v0.4 仍处于候选阶段，尚未正式发布。M1–M4 已通过各自范围的验收。M5-P、PREP-02 和 RP-006 v0.2 已通过构造测试。M5-E 暂缓启动，真实案件和独立人类评审员均为 0。模型实证验证尚未完成。

## 基线与研发提案

| 编号 | 内容 | 通过的候选基线 |
|---|---|---|
| M1 | G1 决策规范 | [RP-001 Rev.3](research/IRRM/proposals/RP-001/Rev.3) |
| M2 | 指标构念重构 | [RP-002 v0.2](research/IRRM/proposals/RP-002/v0.2) |
| M3 | SQS 变量测量标准 | [RP-003 v0.2](research/IRRM/proposals/RP-003/v0.2) |
| M4 | 参考计算引擎与配置治理 | [RP-004 v0.3](research/IRRM/proposals/RP-004/v0.3) |
| M5-P | 试评协议与工具 | [RP-005 v0.4](research/IRRM/proposals/RP-005/v0.4) |
| M5-E 准备 | 初筛、招募与预检 | [PREP-02](research/PREP-02/) |
| M5–M6 联合方案 | 启动、参数锁定、独立验证及发布审议 | [RP-006 v0.2](research/IRRM/proposals/RP-006/v0.2) |

历史基线：[M-RIA v0.1 / IRRM v0.3](research/IRRM/standards/definitions/M-RIA_Framework_v0.1_IRRM_v0.3.md)。

五项 IRI、七项对照公式及其权重、70 分阈值和评分量表均为候选设计。实证研究分别设置校准队列和独立验证队列，在验证结果解盲前锁定参数。真实试评须取得组织许可，完成盲评培训并落实独立保管要求，通过 GJ-1 后方可启动。

## 长期研究

计划开展多项目联合立项研究，并将经过验证的方法应用于通用计算器和 Agent Skill。当前战略研究方向中仅 SR-01 开展专项研究。

- [长期战略规划](docs/strategy.md)
- [战略研究方向](docs/research-directions.md)

## 仓库目录

| 目录 | 职责 |
| --- | --- |
| [research/](research/README.md) | 五个研发模块的研究、工程研发和验证材料 |
| [results/](results/README.md) | 实际交付资产、版本登记与使用说明 |
| [MAE/](MAE/README.md) | 应用生态规划与登记；产品研发待 1.0.x 后启动 |
| [governance/](governance/README.md) | 公共制度、决议、研究与质量门禁登记 |
| [engineering/](engineering/) | 公共运行、测试、构建及工程支撑 |
| [archives/](archives/) | 原始档案与完整性证明 |
| [docs/](docs/README.md) | 全局说明、架构、战略和阅读导航 |
| [.github/](.github/) | 协作配置与实际 MQG 工作流 |

冻结历史提案、框架标准与研究准备原件保留原路径。它们不是新增研发材料的存放位置。逐项保护及保留依据见 [冻结登记册](engineering/baseline_registry.json)；实际迁移和清理见 [第一阶段结构改革登记](governance/structure-migration.json)与[第二阶段全量路径审计](governance/structure-migration-stage2.csv)。

## 研发文档

- [架构与运行指南](docs/architecture.md)
- [模型与变量](docs/model.md)
- [研发治理与路线图](governance/README.md)
- [研究数据管理](docs/data-management.md)
- [GJ-1 准入与证据索引](docs/gj1.md)
- [审议状态](governance/review-status.md)
- [参与研发](CONTRIBUTING.md)
- [变更记录](CHANGELOG.md)

冻结文件通过新版本修订，原始研究材料保持不变。真实案件、评审员身份、权限记录及未解盲数据由授权人员独立保管，不提交至仓库。

模块索引与治理改革入口：[IRRM](research/IRRM/README.md)、[JIRRM](research/JIRRM/README.md)、[RICM](research/RICM/README.md)、[研发系列登记册](governance/series.md)和[提案登记册](governance/proposals.md)。目录分类不构成研究启动或模型发布。

[全体系战略入口](docs/strategy/README.md)和[工程模块索引](research/ENG/README.md)汇集既有战略和工程资料。

## 许可证 / Licensing

M-RIA 采用分域许可（split licensing），并非同一材料可任选两种许可证。

- 软件源代码、参考计算引擎、测试程序、构建与自动化脚本及软件配置（包括研究目录中的程序文件）：[Apache License 2.0](LICENSE)（SPDX: Apache-2.0）。
- 原创研究报告、模型规范、测量手册、研究提案、研究图表及项目文档（含 README、贡献指南）：[Creative Commons Attribution-ShareAlike 4.0 International](LICENSE-CC-BY-SA-4.0)（SPDX: CC-BY-SA-4.0）。

上述许可仅适用于项目权利人有权授权的内容。第三方材料及其原有版权、许可声明不变；归档中的混合材料按各自性质和原有许可分别处理。项目名称和标志的商标权不随上述许可授予。许可不替代真实研究所需的知情同意、数据访问权限或研究授权。

Software, including reference engines, tests, build scripts and software configuration, is licensed under Apache-2.0. Original research documents, model specifications, measurement manuals, proposals, figures and project documentation are licensed under CC BY-SA 4.0. Third-party materials remain subject to their original terms. No trademark rights are granted. These licenses do not substitute for research authorization, consent or data-access permissions.
