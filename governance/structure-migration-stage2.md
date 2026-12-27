# 第二阶段目录架构改革实施记录

## 1. 基线与目标

- 审查基线：`7ea838df9e59918dd9223bcfff769af8d5b1cf28`，实际跟踪文件 1,481 项。
- 目标：research、results、MAE、governance、engineering、archives、docs、.github；保留根级标准文件与必要技术配置。
- [全量逐文件对照表](structure-migration-stage2.csv) 按实际 Git 文件树登记来源、对象、模式、冻结状态、处理方式、目标及理由。研究证据的额外 SHA-256 证明见[研究迁移登记](../research/migration-stage2.json)；第一阶段的原始[迁移登记](structure-migration.json)作为历史记录保留。
- 科学研究授权、模型定义、审议结论、MAE 启动条件与既有发行标签保持不变。

## 2. 实施范围

按源文件逐项统计：实际迁移 881 项（研究 877、历史治理档案 3、工程配置 1）；删除旧导航 61 项；冻结原件原位 331 项；另有 2 项固定摘要历史原件原位保留。两处原物理路径转为固定证据的最小导航，其原权威正文已迁入 research/JIRRM。治理审议状态与工程治理的兼容入口保留。其余文件保持既有正式归属或适配引用、执行路径。

五个研发模块各自归入 research，工程配置实际转至 engineering/ci，历史治理例外进入 archives/governance。全局审议状态的唯一正文是 [review-status.md](review-status.md)。成果以 [results](../results/README.md) 的实际资产与登记为入口，原件和依赖按登记追溯。

### 历史保留例外

- proposals/ 仅保留 291 项冻结原件，standards/ 仅保留 1 项冻结原件。它们不是新研发入口。
- modules/IRRM/research/M5E-JR01/ 的两份 JR01 固定摘要原文和阅读版保留原位、原字节及模式，历史摘要和相对链接不改；该目录另一个兼容转介及 modules/IRRM/extensions/JIRRM/reviews/ 的兼容转介仅为这些固定原件的链接目标，权威正文归入 research/JIRRM。
- reviews/STATUS.md 为同类固定证据的最小历史转介，不维护第二份审议正文。
- engineering/GOVERNANCE.md 保留已有历史及校验依赖；唯一治理正文是 [quality-gates.md](quality-gates.md)。
- ci/ 根目录消失，验收矩阵迁为 [engineering/ci/acceptance-matrix.json](../engineering/ci/acceptance-matrix.json)。

完整冻结原件及每条历史路径依据均见逐文件登记。各研发模块及公共索引使用新路径；不在旧根中新增非冻结研发材料。

## 3. 质量与验收程序

第二阶段精确接纳使用单独的门禁政策变更，固定来源及完整文件树差异摘要；执行完整验收，不改变既有门禁、签名和分支保护要求。冻结登记册及 331 项原始 Git 对象、模式、路径、字节逐一核对。Ubuntu 与 Windows 全量回归、适用 MQG、文档引用和双轨发行构造、解包、运行结果以对应 PR 实际检查证据为准。

LQC 保持既有七日非阻断试运行工具及工作流不变。迁移后的新增研究路径不自动纳入旧工具的固定路径过滤，补充检查与原始观察统计分开记录；观察周期结束后再评估规则范围更新，不将二者混称等价。

不触发正式发行，历史发行及冻结规范保持原状。
