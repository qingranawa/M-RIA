# 研发与模块治理

[系列登记册](series.md)和[提案登记册](proposals.md)分别管理研发内容与研究任务。战略方向仍以[原登记](../docs/research-directions.md)为准，分类不构成启动批准。各模块遵守公共治理及对应版本的有效准入条件；新旧研究协议分开登记。

模块按需使用 `docs/governance`、`docs/technical`、`docs/issues`、`docs/archives`、`docs/roadmap`、`formal`、`research`、`reviews` 和 `extensions`。正式发布批准前，候选成果保留在 research 或原历史路径，不填入 formal。问题登记关联实际提案、测试、审议及适用 Issue。历史材料原路径、字节和模式保持不变。

研究依赖记录模块、规范版本、提案编号、提交 SHA 和适用范围。冻结依赖不得静默更新；公共治理制度由项目负责人决定并通过 CORE 分支维护；公共科学规范变更继续按研究程序审议，跨模块变更核验所有受影响模块。工程设施由 engineering 维护。

M00–M07 是实际规制研究流程；IRRM-M1–IRRM-M6 是研发里程碑；JR01–JR06 是联合研究阶段；G1–G3 是规制审查关口；GJ-1–GJ-3 是 IRRM 实证与发布审议关口。历史文件编号不变。

模块版本、范围、责任主体和依赖由模块维护；未指定的负责人应标为待定，不由目录创建推定。模块文档不得降低公共验收条件。reviews 保存科学研究所需的实际自审、技术审查、独立复审及正式裁定；工程变更记录可直接使用 PR，不重复归档行政审批。缺失的研究记录标为待完成，不补造记录。档案索引关联原始提案、测试和裁定，不另造权威副本。

[M-RIA 应用生态（MAE）](mae.md) 管理应用生态总体规划、产品登记、独立仓库索引和版本关系。目标根级 `MAE/` 按实际批准建立，使用 `results/` 中固定版本的交付成果；产品源码由其独立仓库维护，现有原型原位保留，1.0.x 后再启动产品研发。

系列状态和模块维护范围在机器登记的 `series_controls` 中记录。既有模块使用实际历史依据；新启动模块由项目负责人决定，使用一次结构化登记记录批准状态、责任主体、日期、范围及依据；不另设独立行政审批。科学研究启动条件仍适用。储备系列不因分类而要求模块目录。模块索引须位于所属模块目录。JIRRM 新研究材料进入 `research/JIRRM/`，历史 JR 系列原编号、扩展目录原件及证据关系仍保留。独立研发分支依 [JIRRM 分支迁移登记](branch-management.md#jirrm-独立研发分支迁移)完成实际规则与治理基线验证后启用。

正式成果与研究提案分别登记。正式成果保存在所属模块的 `formal/`，`formal_results` 登记成果编号、模块版本、来源提案及版本、研究基线和依赖、发布范围、结构化裁定以及逐文件 SHA-256。测试记录仅可放在隔离测试环境，不能写入真实发布登记。机器校验不能证明裁定的真实性或授权。

## 统一术语与编号规范

本节统一新增记录和后续正式修订的术语、命名和编号。既有研究原件、裁定、发行版本和路径保持原样；历史引用按原始出处保留。规范生效不改变研究性质、既有审议结果或版本状态。

### 术语表

| 术语 | 定义与使用范围 |
| --- | --- |
| MQG（M-RIA Quality Gate） | M-RIA 统一质量门禁体系，统一定义和管理所有 QC |
| QC（Quality Check） | 具体质量检查单元，如 LQC、DQC、EQC；不等于分支门禁体系 |
| MGB（M-RIA Gate for Branches） | MQG 下辖的分支门禁适配体系；各独有 MGB 按职责选取、复用和适配 QC |
| 独有 MGB（Branch-Specific MGB） | 某一分支的门禁适配；描述性术语，不另设缩写或管理层级 |
| 科学模型版本 | 指定科学模型的正式登记版本，与 M-RIA 软件发行版本、研究阶段及提案版本独立 |
| 科学研究系列 | 按研究性质和归属管理的研究系列；与研究阶段编号分别登记 |
| 研究阶段编号 | 研究阶段及其子阶段的位置标识，不代表版本或迭代次数 |
| 治理文件编号 | 治理文件的编号与修订迭代标识 |
| 治理决议编号 | 治理决议的文号与修订迭代标识 |

MQG、QC、MGB 的详细职责、六个独有 MGB 的正式名称及「统一定义、分支适配、按需执行」原则见[质量门禁治理规范](quality-gates.md#mgb-分支专属门禁)。

### 科学模型版本

科学模型版本统一使用 `<模型名称>-vX.X.X` 格式，例如 `IRRM-v1.0.0`、`JIRRM-v0.1.0`、`RICM-v0.1.0`。三个版本分量分别使用数字，完整名称与版本同时记录。示例只用于说明格式，不分配版本号或认定正式发行。

科学模型版本独立于 M-RIA 软件发行版本、提案版本、研究阶段和工程原型版本。正式登记应注明模型名称、完整版本标识、候选或正式状态、来源规范、固定提交和实际审议依据。历史名称缺少版本分量时保留原称，不推定缺失分量或自动转换为正式模型版本。

### 研究阶段编号

研究阶段统一采用 `R-XXX.XXX` 格式。R 为 Research；分隔点前的三位数字代表研究阶段编号，分隔点后的三位数字代表该阶段下的研究子阶段编号。两部分均固定三位，不足三位在左侧补零。例如 `R-001.123` 表示第一研究阶段的第一百二十三个研究子阶段。

研究子阶段编号不代表版本号或迭代次数。研究阶段与所属科学模型、研究系列及具体研究描述文档关联登记；同一研究范围内不得重复分配编号。编号不自动赋予立项、启动或验收资格。旧研究阶段、轮次、任务及提案编号不自动折算为新编号。

### 科学研究系列

M1–M6 为 M-RIA 科学研究主系列，保留现有定义、编号与研究地位；既有 IRRM-M1–IRRM-M6 里程碑及其原件不变。

其他科学研究的性质、归属、命名及编号应依据具体研究描述文档和有效审议登记判断，不得擅自将其他研究纳入 M1–M6。科学研究系列编号与研究阶段编号分别管理，不得混用。现有 [研发系列登记册](series.md) 与 [提案登记册](proposals.md) 保持各自职责；战略方向、研究流程、工程任务、审查关口与科学主系列不得相互替代。

### 治理文件编号

统一采用 `GOV-XXX.XX`。GOV 为 Governance；前三位数字是文件编号，后两位是该文件的迭代次数，均按固定宽度补零。首次正式登记使用迭代 01；同一文件修订保留原文件编号，递增迭代次数。例如 `GOV-001.01`、`GOV-001.02`。

治理文件首次分配编号及每次正式修订须在文件编号登记中记录文件标题、路径、完整编号、日期、责任主体、批准依据及对应提交；修订追加记录并关联上一迭代，不删除原记录，不将编号转配其他文件。

### 治理决议编号

统一采用 `RES-XXX.XX`。RES 为 Resolution；前三位数字是决议文号，后两位是同一决议的迭代次数，均按固定宽度补零。首次正式登记使用迭代 01；同一决议修订保留原决议文号，递增迭代次数。例如 `RES-001.01`、`RES-001.02`。

GOV 与 RES 分别建立独立编号序列，不互相占用编号或混用。决议登记记录决议标题、完整文号、日期、作出决定的责任主体、适用范围、正式原件路径及对应提交；修订追加记录并关联上一迭代。编号不替代批准行为，研究正式裁定仍遵循既有审议程序。

### 编号登记

由项目负责人在正式批准时核对登记表及现有历史记录，确认编号唯一、对象归属和原始依据；相同系列或对象不得因文件改名、修订或复审获得重复的新编号。编号、版本与实际生效状态分别记录。未获批准的编号示例、提案和候选文件不视为已正式分配。

研究阶段登记与具体研究描述文档及现有研究提案登记配合使用。后续首次登记或新增子阶段时，记录以下字段：

| 研究范围（模型／系列） | 研究阶段编号 | 阶段或子阶段名称 | 研究描述与提案依据 | 责任主体与实际状态 | 固定提交 |
| --- | --- | --- | --- | --- | --- |

治理文件编号登记：

| GOV 完整编号 | 文件标题及原件路径 | 日期与责任主体 | 批准及提交依据 | 上一迭代 |
| --- | --- | --- | --- | --- |
| GOV-001.01 | [科学验证战略与基础设施治理](research-validation.md) | 2026-12-26，清然 | RES-001.01；本治理 PR 签名提交及实际 main 合并 SHA | 无，首次正式编号 |

治理决议编号登记：

| RES 完整文号 | 决议标题及原件路径 | 日期与责任主体 | 批准范围及提交依据 | 上一迭代 |
| --- | --- | --- | --- | --- |
| RES-001.01 | [全面 AI 自主科研与自动化审议决议](research-validation.md#6-res-00101-全面-ai-自主科研与自动化审议决议) | 2026-12-26，清然 | 2026-12-26 15:08 UTC+8 负责人改革指令；以本治理 PR 实际签名合并 SHA 固定，先核验后生效 | 无，首次登记 |

上述为分离登记的正式入口。GOV-001.01、RES-001.01 为本次首次分配，原件保留在现有准入的权威文件，待独立批准目标决议目录后另行精确迁移。不为既有历史文件、研究阶段或裁定补造编号；其余例示号码不占用正式序列。

### 历史命名兼容清单

本次核查以 main `28e0905` 及活跃研发分支 CORE/dev `31d6d45`、ENG/dev `d44db0e`、IRRM/dev `7195869`、RICM/dev `a4626b5`、research-validation/dev `9108358` 的公开仓库内容为依据。现有 Markdown、JSON 及登记文件中未发现已采用新格式的正式研究阶段、GOV 或 RES 编号；下列兼容处理按命名类别归纳，不改变任何历史文件。各研究的实际状态以所属研究分支及原始审议为准。

| 现有名称或编号 | 原始依据或典型位置 | 兼容处理 |
| --- | --- | --- |
| IRRM v0.1、v0.2、v0.3、v0.4；历史文件 M-RIA_Framework_v0.1_IRRM_v0.3.md | [历史框架规范](../research/IRRM/standards/definitions/M-RIA_Framework_v0.1_IRRM_v0.3.md)、[IRRM 模块索引](../research/IRRM/README.md)；候选 v0.4 仍按原状态管理 | 旧模型版本未使用新三段式，不修改历史名称和冻结文件；后续正式登记使用新格式，不自行补齐版本数字 |
| IRRM v0.0.2 构造候选重放预检、未来 IRRM v1.0 或 v1.0.0 目标 | [构造候选预检](../research/IRRM/validation/reproducibility/v002-构造候选重放预检.md)、[M6 交接](../research/IRRM/validation/independent/M6-独立验证复盘与审议交接.md) | 前者是工程候选标识，后者是未来目标，均不认定为已发布的模型版本；后续新登记采用模型版本格式 |
| JIRRM、RICM 的独立版本位置 | [JIRRM 索引](../research/JIRRM/README.md)、[RICM 索引](../research/RICM/README.md) | 现有模型名称和研究提案版本保持原样；新格式示例不分配模型版本 |
| M-RIA 软件发行 v0.0.2、v0.0.3、v0.0.4；历史 release/v0.0.1 | [发行审查索引](../docs/README.md#7-工程发行与历史资料)、[历史发布集成规则](branch-management.md)、[GitHub Releases](https://github.com/qingranawa/M-RIA/releases) | 工程标签、分支名称和软件发行版本独立管理，不转换为科学模型版本或重写版本历史 |
| M1–M6、IRRM-M1–IRRM-M6；M5-P、M5-E、M05-E、M5-Round2、Round2.1、M5-Round3、M5-Round4、M6 | [IRRM 研究索引](../research/IRRM/docs/overview/research.md)、[审议状态](review-status.md)、[GJ-1 准入](../docs/gj1.md) | 保留主系列与历史阶段、轮次及准备任务的原名；不根据数字自动分配 R 编号或重划研究阶段 |
| JR01–JR06、JR02 第一阶段；RICM-1 | [JR02 立项原件](https://github.com/qingranawa/M-RIA/blob/71958697ca2264a5b3761d287369629d9d4378c3/modules/IRRM/extensions/JIRRM/research/proposals/JR02/R-JR02-001/v0.1/proposal.md)、[RICM-1 原研究记录](https://github.com/qingranawa/M-RIA/tree/a4626b54090dc1a20d3aaf46f063b6da120f7f69/modules/RICM/research/RICM-1) | 按各自研究描述管理独立范围及原始编号，不并入 M1–M6；后续 R 编号须依据具体研究描述正式登记 |
| RP-001～RP-007、Rev.1～Rev.3、提案 v0.1～v0.4；R-JR01-001、R-JR02-001、R-IRRM-001、R-RICM-001 | [提案管理](proposal-management.md)、[现行提案登记](proposals.md)、[IRRM/dev 提案登记](https://github.com/qingranawa/M-RIA/blob/71958697ca2264a5b3761d287369629d9d4378c3/docs/governance/proposals.md)、[RICM/dev 提案登记](https://github.com/qingranawa/M-RIA/blob/a4626b54090dc1a20d3aaf46f063b6da120f7f69/docs/governance/proposals.md) | 这些是提案标识与提案修订版本，不属于新研究阶段编号；保留现行登记机制和历史版本 |
| CORE、ENG、JR、RICM、G2、G3、POST、EVD、PART、CFG、SEC、AI、DEV；SR-01～SR-06、M00–M07、G1–G3、GJ-1–GJ-3、PREP-02、ENG-001、ENG-002 | [系列登记](series.md)、[战略研究方向](../docs/research-directions.md)、[工程审计](../docs/audit-eng-001.md)、[PREP-02](../research/PREP-02/README.md) | 既有研究系列、储备系列、战略方向、研究流程、关口、准备和工程任务编号仍按各自含义管理；不替换成 R 编号，不自动归入主系列 |
| 现存未编号的治理文件，包括治理总则、分支管理、分支登记、研发治理、提案管理、系列与提案登记、审议与发布、MAE、科学验证战略及 PR 例外记录 | [正式治理总则](README.md)、[现行治理文档目录](README.md)、[工程治理](quality-gates.md) | 保留原有标题、路径和历史文件，不批量重命名；未来正式分配 GOV 编号时链接原件，后续修订递增 |
| JR01/JR02 正式裁定、JR02 启动条件修订裁定、RICM-1 有条件批准及历史 PR 限范围合并记录 | [JR 裁定原件](../research/JIRRM/reviews/scientific/JR01-JR02-2026-12-06-正式裁定.md)、[JR02 启动条件裁定](../research/JIRRM/reviews/scientific/JR02启动条件修订正式裁定-2026-12-06.md)、[RICM-1 批准](../research/RICM/reviews/initiation/ricm-1-conditional-approval-2026-12-24.md)、[PR #13 原记录](../research/JIRRM/reviews/technical/PR-13-2026-12-06-限定范围合并记录.md) | 历史决议及裁定保留其日期、名称、证明和审议地位；后续需要 RES 文号时先确认原件并正式登记，不伪造历史文号与迭代 |

所有兼容映射用于检索和后续命名，不改写既有证据链。现行科学研究协议、冻结原件以及已发行版本不受本节影响。

## 仓库结构盘点与迁移映射

以下盘点为 2026-12-25 的设计基线。2026-12-26 已获准实施其 63 条权威路径迁移；实际旧新路径、兼容入口与冻结保护记录见 [迁移登记](structure-migration.json)。表中的「候选」「拟迁」及待批准文字描述设计时点，当前落位以登记及实际文件为准。

### 三个核心目录与五个支撑目录

仓库采用三个核心目录和五个支撑目录。第三阶段经独立治理准入实施，四个旧根目录不再保留；原始冻结资产依据[冻结资产路径映射](frozen-assets-stage3.json)及[逐项迁移登记](structure-migration-stage3.json)保存原始字节、Git 对象、模式及原路径出处。下文历史盘点和原路径保留例外是当时的快照，不代表当前结构。

| 类别 | 目标目录 | 职责 |
| --- | --- | --- |
| 核心 | `research/` | 统一研发目录，分别管理 `IRRM/`、`JIRRM/`、`RICM/`、`CORE/`、`ENG/` 的研究与研发资料 |
| 核心 | `results/` | 统一成果交付，分别提供 `models/`、`workflows/`、`frameworks/`、`engines/`、`standards/`、`docs/` 的非空、实际可用版本化成果 |
| 核心 | `MAE/` | M-RIA 应用生态统一管理入口：总体规划、产品登记、版本关系、独立仓库索引、成果引用与路线图；不重复保存独立产品仓库源码，本轮不启动产品研发 |
| 支撑 | `governance/` | 全局制度、约束、治理决议、术语编号规范及各类治理登记册，包括 MQG、QC、MGB 正文及治理机器登记册 |
| 支撑 | `engineering/` | 公共工程设施、模型运行及适配、公共测试、构建、验证器和工具；保留实际 Python 导入及命令入口 |
| 支撑 | `archives/` | 历史原始档案、归档摘要及完整性证据 |
| 支撑 | `docs/` | 项目说明、总体架构、长期战略、研发指南、文档总索引与解释性文档；引用治理制度而不重复维护其正文 |
| 支撑 | `.github/` | 平台配置与实际执行的 GitHub Actions 工作流，按 MQG 与 MGB 既定治理规范运行 |

`research/IRRM/`、`research/JIRRM/`、`research/RICM/` 分别管理各自科学研究；`research/CORE/` 与 `research/ENG/` 管理各自核心技术研发，区分其与公共工程实现的职责。JIRRM 独立目录并不改变既有 JR 系列的科学关系、研究阶段和历史证据；新分支及正式成果路径须经既有治理程序登记。

科学及工程模块的详细二、三级目录、具体文件职责和相互引用规则见本页[研究模块内部结构与材料归属](#研究模块内部结构与材料归属)。新研究不以旧模块目录为默认存放位置，历史冻结、锁定原件及现行运行依赖仍按实际路径引用。

全局正式治理决议的目标归档目录为 `governance/resolutions/`，按照正式 RES 编号与迭代规则登记新决议；历史裁定、审议及一次性例外保留原件、原路径、原编号和原批准依据，不迁造为新 RES 文件。新目录须先取得独立路径准入。

`results/` 的六类交付具体准入、首批候选及实际来源见分级审议与发布规范。其与权威研究资料、实际执行代码和科学正式成果登记分离，按照已批准的范围由固定源码与依赖构建版本化使用包，不以复制文件后另行维护、目录内只有索引或者归类为正式模型替代实际交付。GitHub Actions 的实际 CI 工作流仍在 `.github/workflows/`，业务、试评、研究与决策工作流在适用验收条件满足时作为实际 `results/workflows/` 交付内容。

`MAE/` 按原有规划管理 Portal、Calc、Studio、Skill、Connect、Docs、CLI 七项产品，产品展示名称仍为 M-RIA Portal 等，GitHub 独立仓库命名前缀为 MRIA。权威产品规划继续由公共治理维护，已有工作台、计算器、SDK、CLI 和 Agent Skill 原型留在其当前工程位置并登记对应关系；不创建空产品目录，不开发、部署或发布产品。原定在 M-RIA 进入 1.0.x 后再启动实际产品研发的安排不变。

根级 README、总索引、许可证、引用、贡献、安全、变更日志和必要平台配置继续保留。新版根 README 与 INDEX 候选已独立验证共 112 处相对链接；README SHA-256 `41862255fd5668766c40d69eb15d29477a032b298d15644bb41b43510a865ad5`、INDEX SHA-256 `9ce2827c4703a2912f9fa6cbf0e54c19c3291b7d44cfe31ae373418e10834ae0`。历史 `modules/`、`proposals/`、`reviews/`、`standards/`、`research/` 现有 PREP-01/02、indexes、schema、validation 等旧入口及 `ci/` 兼容路径，不因整体结构调整而被强制删除。根 README 修订与根总索引新增均不在现行治理白名单，须独立精确准入；本轮保留实际候选附件。

### 盘点基线与完整性

以固定 Git 提交树为依据统计已跟踪文件路径，不包含未跟踪本机数据、GitHub Actions 外部工件、被忽略目录及 ZIP 解包后的内部成员。相同路径在多个分支出现只计入并集一次；分支专有、缺失及内容差异按主线比较，不作为研究验收或立即同步的依据。

| 固定基线 | 提交 | 文件数 | 相对 main 缺失／新增／同路径对象变化 |
| --- | --- | ---: | --- |
| main | `28e090518cf76fe20af707f9e139d9195949f08b` | 1392 | 0／0／0 |
| governance/integration（PR #169 取证时候选） | `41802ef50cb56c17f510aa3103b41c49673ea954` | 1392 | 0／0／6 |
| CORE/dev | `31d6d45b3e36015f0c821e32da442191bc4e07c1` | 1389 | 3／0／14 |
| ENG/dev | `d44db0e46c693b4ca3ab260679c63fcbcc9f5629` | 1380 | 26／14／29 |
| IRRM/dev | `71958697ca2264a5b3761d287369629d9d4378c3` | 1455 | 10／73／31 |
| RICM/dev | `a4626b54090dc1a20d3aaf46f063b6da120f7f69` | 1415 | 5／28／30 |
| research-validation/dev | `910835800d2dd4b6015a264cf2450f834355c4c2` | 1401 | 5／14／17 |

七树并集共 1521 条不同文件路径。主线不存在新布局的 `research/{IRRM,JIRRM,RICM,CORE,ENG}/`、顶层 `governance/`、`results/` 或 `MAE/`；这些仍是目标结构。各固定树均有同一批 331 项冻结原件：`archives/` 14 项、`proposals/RP-001` 至 `RP-006` 291 项、`research/PREP-01` 与 `PREP-02` 25 项、`standards/` 1 项。逐路径与冻结源 `b0a6226df168b782d35c174708a57e9255de2c92` 比较 Git 对象、类型、模式，并按原始 blob 字节重新计算摘要，均一致；登记册本身 SHA-256 均为 `660aa3ec0d5369187a657cfaa1ea8d95a966ab3c22e9b5c317a4c68c921d9e50`。七树的科学正式成果机器登记均为空。

### 第二阶段目录实施原则

三大核心、五大支撑目录为常规研发与交付入口。上一阶段历史全量盘点保留为固定时间点记录，见 [第一阶段结构迁移登记](structure-migration.json)；第二阶段实际处理及例外见 [全量路径审计](structure-migration-stage2.csv)及[结构改革验收记录](structure-migration-stage2.md)。冻结原件及有固定来源证明的历史材料保留原路径；只在确有原始材料引用、证据完整性或技术依赖需要时保留兼容入口。普通非冻结权威文档按唯一管理位置迁移，重复入口在消费方完成适配后清理。原始历史 PR 例外记录迁入 [历史档案](../archives/governance/README.md)，批准的路径和范围保持原文。全仓审议状态权威正文为 [治理审议登记](review-status.md)，旧路径仅供固定历史研究材料访问。

### 第一阶段历史盘点：目标目录与文件族映射

下表按优先规则依次分类，冻结原件优先；其余各行互斥，数量覆盖七树完整并集。逻辑归属与物理迁移分别登记；已有权威文件只按规定条件迁移，不重复保存权威正文、治理登记或模型实现。

| 当前路径或文件族 | 主线／并集 | 目标及处理 |
| --- | ---: | --- |
| 331 项冻结原件 | 331／331 | 原路径、Git 对象、模式及摘要保留，按所属研发索引引用；不得因模型、成果或档案目录重排搬迁。 |
| 根级 README、变更日志、许可证、贡献、安全、引用及 Git 属性等 | 12／12 | 保留根级兼容入口。 |
| `.github/workflows/` 及其他 `.github/` 配置 | 10／11 | 保留实际执行位置、触发、名称和保护；成果清单可链接真实工作流运行证据。 |
| `proposals/RP-007/v0.3/`（不在 331 清单内） | 3／3 | JR01 原始提交、补正 ZIP 与 README 原位保留，由 `research/JIRRM/` 索引。 |
| `reviews/` 全仓历史审议和状态 | 2／2 | 历史路径及裁定保留，由公共治理与研发索引引用。 |
| `ci/acceptance-matrix.json` | 1／1 | MQG 机器检查当前路径原位保留，未来任何变动明确验证消费方。 |
| `docs/governance.md` 及 `docs/governance/` 非历史例外专文 | 10／10 | 有条件迁移至 `governance/README.md` 与对应相对子路径；包括公共治理制度、分支／系列／提案／审议规则及 MAE、验证规划等。 |
| `docs/governance/pr-*` 历史例外 | 3／3 | 原位保留已生效历史和消费状态，由治理索引引用，不恢复旧例外。 |
| `docs/core-model-contract.md`、`docs/core-v003-dispatcher.md` | 2／2 | 有条件迁移至 `research/CORE/docs/technical/`，保留历史版本及兼容入口；实际接口和调度实现仍在公共工程包。 |
| 其余 `docs/` | 22／23 | 保留全局说明、历史审计、战略、发行、CI 说明及模型公共指南。正式交付版本按批准范围派生使用手册。 |
| `engineering/GOVERNANCE.md`、`engineering/governance_registry.json` | 2／2 | 单独专案迁移候选，分别以 `governance/quality-gates.md`（候选文件名）和 `governance/governance_registry.json` 为归属；当前仍以旧权威路径与真实机器读入为准，不能在两处并行维护正文和数据。 |
| 其余 `engineering/` | 54／75 | 保持公共工程包、基线校验、专用适配、命令、构建、验证、LQC、测试及资产；所属研发索引引用，按实际授权构建成果包。冻结登记册与一般治理登记职责不同，固定摘要原位。 |
| `modules/IRRM/`（排除 JIRRM 扩展） | 887／918 | 22 份活动导航、派生历史档案索引及技术使用指南是有条件迁移候选，进入 `research/IRRM/` 模块入口及相应 `docs/` 语义子目录。旧历史索引归入 `docs/references/`，既有研究导航归入 `docs/overview/research.md`。其中 14 份档案索引是冻结原件的派生检索表，不是冻结原件；其原始证据及摘要关系不变。其余 896 条历史、现行研究、提案、运行及证据路径保持原位。 |
| `modules/IRRM/extensions/JIRRM/` | 14／52 | 目标独立 `research/JIRRM/`，8 份导航及说明有条件迁移；旧提案导航归入 `docs/references/proposals.md`，审议导航进入 `docs/references/reviews.md`，其余按语义目录匹配。44 项历史提案、裁定、计量、封存、盲评及复现原件原位保留。 |
| `modules/ENG/` | 11／20 | 11 份导航及工程使用指南有条件迁移至 `research/ENG/` 模块入口与对应文档语义目录。ENG/dev 的现行 LQC 研究、规则、样本及技术报告共 9 项，七天观察及固定执行范围不变，原位保留至另外审议。 |
| `modules/RICM/` | 12／40 | 8 份导航及说明有条件迁移至 `research/RICM/` 模块入口、总览与其他文档语义目录；其余 32 项原研究、批准、提案、阶段证据及构造原件保留原路径。 |
| `research/indexes/`、`research/schema/`、`research/validation/` | 16／16 | 既有兼容入口原位保留（2 索引、3 数据契约、11 验证实现和测试）；未来公共工程重构独立立项，保持实际导入和 CI 契约。 |
| 合计 | 1392／1521 | 61 条普通有条件迁移候选、2 条独立专项准入候选、1458 条原位保留；所有现在的位置与未来物理路径分别登记。 |

每条路径的实际来源 refs、冻结标记、逻辑归属或派生交付方向、未来物理位置、处理类型及迁移条件见独立全量路径对照表。本次内部目录细化对上一版 63 条条件候选中的 28 条修正目标：原模块治理导航使用 `docs/overview/governance.md`，档案检索及历史导航归入 `docs/references/` 并沿用原阶段名，审议和提案导航归入 `docs/references/reviews.md`、`docs/references/proposals.md`，旧研究导航进入 `docs/overview/research.md`；不建立原模块 `docs/governance/`、`docs/archives/` 等未批准的平行目录。其余候选目标不变。331 项冻结文件全部原位、1521 条来源及物理目标均唯一，完整 V3 逐路径映射随审查材料提供，SHA-256 为 `b013ffae314f229b17398be8cffa692becf2250f1d93382e420c23230f9b1a55`。本轮只制定并审核布局，没有实施物理迁移。

### 权威治理、引用及准入条件

1. `governance/` 集中制度、决议和各类治理登记册。MQG/QC/MGB 的全文未来由 `governance/quality-gates.md` 统一维护，原 `engineering/GOVERNANCE.md` 在兼容期提供单一权威正文的路径入口；机器登记由 `governance/governance_registry.json` 作为未来唯一数据来源，原路径的读取兼容不得形成两册同时写入。主线分别有 7 和 9 个文件字面引用这两个旧路径；`engineering/governance_check.py` 还把治理登记册实际读取和一次性精确对象审核绑定到旧路径，测试、CI 和历史登记同样有依赖。此两项必须先独立通过治理路径修改准入、消费方兼容、正负向验证与完整双平台审查；规则生效前继续使用两个旧权威文件，不做移动。冻结 `baseline_registry.json` 是历史原件完整性登记，其固定摘要保持不变。
2. 既有 `modules/` 是历史兼容路径，不是未来独立层级。JIRRM 现以 JR 系列登记，正式成果校验的 `check_formal` 及模块／提案检查仍绑定旧扩展路径，现行分支管理明确 JR 属于 IRRM/dev。主线有 13 个、IRRM/dev 有 18 个文件字面引用完整旧 JIRRM 路径，包含公开文档、治理机器登记、研究计划、证据清单和试验记录。各模块当前正式成果存放规则和科学审议要求必须先独立适配新的研究根目录及实际成果交付目录，兼容历史的 `modules/*/formal/` 入口，不迁造任何正式成果。新研究仅在对应目录和归属规则独立生效后使用；现有获批研究继续遵守原协议，不因结构改革停工或改写证据。
3. 主线有 33 个文件字面引用 `modules/IRRM/`，10 个引用 `modules/RICM/`，9 个引用 `modules/ENG/`，22 个引用 `docs/governance/`；`research/validation`、`ci/acceptance-matrix.json`、`proposals/RP-007`、`research/PREP-02` 分别有 8、7、13、17 个字面引用。相对链接、URL 编码、程序动态路径及依赖读取需逐路径进一步核对，上述计数为可复核下限。冻结测试工具、`python -m engineering`、`research.validation`、历史报告与归档路径均不能靠 Git 重命名即完成迁移。
4. 当前公共治理路径为 `CORE/dev → governance/integration → main`，轻量门禁只允许已列举的普通 Markdown 文件新增或修改；目录新建、移动、删除、治理检查程序、登记册和实际研究文件不获轻量准入。完整治理范围另外明确纳入分支管理、治理检查、测试和现有登记册路径。新 `governance/**`、`research/IRRM/**`、`research/JIRRM/**`、`research/RICM/**`、`research/CORE/**`、`research/ENG/**`、`results/**`、`MAE/**` 不因本设计自动得到实际写入或合并许可。本次仅使用 governance/integration 至 main 的已准许文档路径；未来首先通过合法旧路径改进治理规则并独立完整验收，不用候选规则批准自身，不扩大通配许可，不重用已消费历史例外。
5. 独立验证设施的已有路径许可为 `engineering/research_validation/`、`docs/research-validation-infrastructure.md` 及 MQG/RVC 规范定义；CI 直达 main 只允许已登记工作流和精确链接例外，均不用于夹带目录治理或研究迁移。所有 331 项冻结原件、非冻结但锁定的证据、既有锁定发行和 LQC 试运行计划不变。

### 未完成的物理迁移与后续执行条件

本轮在已准入的治理文档中登记目录结构与内部职责、逐路径映射和成果交付方案，同时完成新版根索引及 README 的实际候选和既有可运行工程实物候选。仓库物理迁移与新目标路径仍待独立准入。先独立生效路径与兼容规则，并完成正、负向检查；随后按公共治理制度及各研发范围分别建立实际非空目录，逐组实施迁移、引用校验、运行回归、精确试合并及签名验收。每组依据新旧对象、原许可、历史源提交、完整引用、真实 CI 和回滚方案验收。迁移只改变已经批准的文件位置或导航，不改变历史证据、研究结论、冻结参数、治理效力、工作流义务和实际权限。

| 待实施工作 | 条件与验收 |
| --- | --- |
| 根 README 与 INDEX | 通过独立、精确普通文件路径准入及对应正负用例，验证 112 处相对链接；不得放开根目录通配。 |
| 公共治理／登记集中 | 确认10份公共正文及两项专案治理文件的实际路径、一次性准入历史和唯一权威规则；分别批准兼容入口后执行完整验证；新正式 RES 文件按新目录登记，历史决议不迁。 |
| 取消旧模块层级 | 依既有研发归属及后续正式登记落实五个 `research/` 子目录，共51份活动导航和技术指南候选；旧路径按原件保护留为兼容，不将未迁、尚未存在的目标目录显示为已经完成。 |
| 公共工程及实际入口 | 保持共享应用调用、原有软件入口与测试；若后续重构，则逐组验证导入、命令、路径模式、原始工件、Ubuntu/Windows 及各适用门禁。 |
| 实际成果交付 | 在独立准入后从已验收固定源码构建六类非空成果包、清单、摘要、调用复现及统一索引。正式科学成果继续按真实批准单独登记，禁止以工程发行代替科学发布。 |
| MAE | 保留原产品规划、命名和原型出处；本轮不创建产品目录、研发分支、不开发或部署实际产品。 |
| 历史及运行安全 | 所有冻结、锁定证据保持原位；既有 GitHub Actions 实际工作流、强制状态及发行锁保持原状，必要的适配变更另行正式批准、测试并验证。现有 LQC 触发路径不覆盖全部未来 research 模块、governance、MAE 及 results，须在独立授权后检查精确触发和回归，不在本轮改观察工作流。 |

## 研究模块内部结构与材料归属

以下是目标目录与归属制度，不是空目录生成清单。每个模块按实际研究和研发需要建立非空路径；既有冻结、锁定及历史原件按本页迁移清单保留原路径。研究阶段不因改目录而重新分配编号。

### 科学研究模块

IRRM、JIRRM、RICM 的目标为 `research/<模块>/`，采用以下组织：

```text
research/<模块>/
├── README.md
├── registry.json
├── proposals/
├── stages/
├── standards/
├── experiments/
├── validation/
├── reviews/
└── docs/
```

`README.md` 提供该模块实际研究入口、职责、现行阶段和索引；`registry.json` 登记模块实际提案、研究阶段、规范、实验、验证、审议及成果引用，记录既有编号、版本、原件路径或固定提交、状态和依据。模块登记仅管理归属与引用，依全局治理登记、研究协议及实际裁定，不另立平行权威登记或新编号。正式科学成果按现有登记机制和后续获准路径管理。

### proposals/ 研究提案

```text
proposals/
├── README.md
└── <提案编号>/
    └── <版本>/
        ├── proposal.md
        ├── methodology.md
        ├── deliverables.md
        ├── resources.md
        └── review-brief.md
```

| 文件 | 职责 |
| --- | --- |
| README.md | 提案索引、版本状态与入口 |
| proposal.md | 研究问题、目标、范围及立项依据 |
| methodology.md | 研究方法及技术路线 |
| deliverables.md | 预期交付物及验收标准 |
| resources.md | 资源预算及使用约束 |
| review-brief.md | 立项审议材料，链接实际审议与裁定 |

简单提案可合并为一个文件，复杂提案再拆分。保留已有 RP 及其他已登记提案编号、修订版本和批准依据，不创设新提案编号体系。审议通过后的实际执行材料进入对应研究阶段，提案原件不搬入阶段目录重写。

### stages/ 研究阶段

```text
stages/
├── README.md
└── <研究系列>/
    └── R-XXX.XXX/
        ├── README.md
        ├── plan.md
        ├── theory/
        ├── mathematics/
        ├── literature/
        ├── evidence/
        ├── deliverables/
        └── report.md
```

| 文件或目录 | 职责 |
| --- | --- |
| README.md | 阶段索引、实际编号、所属研究系列及前后依赖 |
| plan.md | 阶段研究计划与预登记依据 |
| theory/ | 理论构建、概念与研究假设 |
| mathematics/ | 数学推导、公式、性质与反例分析 |
| literature/ | 文献研究、参考依据和来源 |
| evidence/ | 本阶段证据及相关材料索引，链接实验原始输出和独立验证记录 |
| deliverables/ | 阶段交付物，不自动认定为正式可用成果 |
| report.md | 阶段研究报告、证据、实际结果与研究限制 |

研究阶段与子阶段统一使用 `R-XXX.XXX`。M1–M6 保持科学研究主系列，其他系列依据研究描述文档确定。旧研究阶段仍按原编号引用；未正式分配 R 编号的历史资料不得反向编造阶段或迁移至假定编号目录。

### standards/ 模块研究规范

```text
standards/
├── README.md
├── definitions/
├── indicators/
├── measurement/
├── methodology/
└── protocols/
```

| 目录 | 职责 |
| --- | --- |
| definitions/ | 科学概念及变量定义 |
| indicators/ | 指标体系及指标构念 |
| measurement/ | 测量标准、评分量表及操作化规则 |
| methodology/ | 研究方法及模型构建规范 |
| protocols/ | 实验、试评及科学验证协议 |

该目录管理模块用于研究的科学规范及其修订；实际生效范围、版本和审议依据分别登记，冻结规范仅以新版本按既有程序修订。具备实际使用价值的系统化规范按成果准入进入 `results/standards/`，保持原权威研究来源。全局管理制度仍归入 `governance/`，不在模块标准中重复维护制度正文。

### experiments/ 实验研究

```text
experiments/
├── README.md
├── simulation/
├── empirical/
└── sensitivity/

<实验标识>/
├── README.md
├── design.md
├── config/
├── data/
├── scripts/
├── outputs/
└── report.md
```

`simulation/` 负责模拟研究、合成数据及情景推演；`empirical/` 负责真实案例与实证研究；`sensitivity/` 负责参数敏感性及变量影响实验。独立实验使用已登记的实际实验标识，不新增编号体系。README 记录实验与提案、阶段的联系；design.md 记录实验设计和预登记；config/ 保存实际配置；data/ 关联获准输入；scripts/ 保存执行程序；outputs/ 保存实际输出；report.md 记录分析及结论。设计、输入、程序、输出及结论能够逐件追溯，重复运行有对应记录。

模拟与真实数据分别标明。未经授权的真实研究数据不得提交仓库；须保留的受限数据通过授权保管及证据索引引用，不能放入公开目录。实验目录用于产生证据，不以构造实验替代真实研究。

### validation/ 科学验证

```text
validation/
├── README.md
├── mathematical/
├── robustness/
├── reproducibility/
├── adversarial/
├── comparative/
└── independent/
```

| 目录 | 职责 |
| --- | --- |
| mathematical/ | 数学正确性及模型性质验证 |
| robustness/ | 稳健性验证 |
| reproducibility/ | 可重复性及可复现性验证 |
| adversarial/ | 对抗性验证及极端情景测试 |
| comparative/ | 对照模型及比较验证 |
| independent/ | 独立复核及独立验证 |

实验目录负责产生研究证据，验证目录负责检验模型、方法及研究结论。验证记录引用具体实验输入、程序、输出、原件及版本，记录独立复验和失败；不重复存放相同实验数据或验证原件。验证范围和科学状态以实际方法、证据和审议为准。

### reviews/ 研究审议

```text
reviews/
├── README.md
├── initiation/
├── progress/
├── technical/
├── scientific/
└── acceptance/
```

| 目录 | 职责 |
| --- | --- |
| initiation/ | 立项审议 |
| progress/ | 研究阶段及进度审议 |
| technical/ | 技术复核 |
| scientific/ | 科学性审议 |
| acceptance/ | 阶段及成果验收 |

审议记录须关联实际研究材料、版本、责任主体、有权审议及范围。具有全局治理效力的正式 RES 决议目标归入 `governance/resolutions/`；模块 reviews 保留对应审议材料及决议原件引用，不重复维护决议正文。历史裁定及正式科学成果路径依现行有效制度保留；实际调整机器登记和校验须独立批准。

### docs/ 模块说明文档

```text
docs/
├── README.md
├── overview/
├── architecture/
├── technical/
├── issues/
├── roadmap/
└── references/
```

overview/ 存模块基本定义，architecture/ 存科学或技术架构，technical/ 存技术说明，issues/ 记录研究问题，roadmap/ 记录研发路线，references/ 组织参考资料及原件导航。不重复维护研究报告、科学规范、治理制度或成果使用手册；分别引用其权威来源及 `results/docs/` 的对应成果版本。

### CORE、ENG 工程研发模块

两模块按工程研发性质独立组织，不强制采用科学研究目录模板：

```text
research/<CORE或ENG>/
├── README.md
├── registry.json
├── proposals/
├── stages/
├── design/
├── specifications/
├── prototypes/
├── tests/
├── reviews/
└── docs/
```

design/ 保存架构及技术方案设计，specifications/ 保存接口、数据结构和技术规范，prototypes/ 保存研发原型及实验性实现，tests/ 保存模块专项测试与工程验证。README、registry、提案、阶段、审议和说明文档遵循对应研究管理原则。公共工程基础设施、执行入口、共享测试和构建支持归根目录 engineering/；正式可使用的工程成果经准入构建至 results/，不将原型目录误作已交付成果。

### 统一引用与实际归属

每项研究材料只设一个权威维护位置。研究提案关联实际获准阶段和版本；阶段计划关联其规范、实验、验证与审议；实验及验证记录指向真实证据和固定来源；阶段报告及验收记录指向相应交付物；系统化成果通过成果登记关联上述证据，记录独立工程和科学状态。简单研究可以合并文件，复杂任务按实际需要细分。未包含实际材料的目录、模板和层级不创建；冻结、历史编号、原始路径及既有证据不变。

### 五个模块的实际适配

下表为基于现存材料的内部目录归属与使用条件。目录名称和文件类别是迁移后的目标；历史原件仍引用实际现有路径及固定提交，不能从目录归属推定已完成研究或已获发布许可。

| 模块及目标子目录 | 按现有材料确定的归属与限制 |
| --- | --- |
| `research/IRRM/` 的 proposals、stages、standards、experiments、validation、reviews、docs | 提案映射原 RP-001～006 和 R-IRRM-001；阶段映射 M1–M6、M5 Round2–4、M5E-JR01 的实际 IRRM 资料（保留历史阶段名）。标准按定义、指标、测量、方法、试评协议关联原件；四臂构造及指标测量误差材料按真实模拟或敏感性分类。PREP-02、统计审计及 A0/A1 的构造与独立复现归验证关联；未满足实证准入前不建真实试评占位目录。现有裁定和路线、技术说明分别归 reviews、docs。 |
| `research/JIRRM/` 的 proposals、stages、standards、experiments、validation、reviews、docs | JR02 v0.1/v0.2 提案、JR01/JR02 历史阶段独立组织，RP-007 理论限定范围及已锁协议作为研究规范引用；新批构造输入、失败和补正按实际研究性质关联实验与阶段，独立双模式复演、安全边界和结构旗标负例归验证；实际裁定、启动及资源对账单独审议索引。没有独立正式模型发布，旧扩展路径及分支归属在专案生效前保留。 |
| `research/RICM/` 的 proposals、stages、standards、validation、reviews、docs；experiments 按实际内容 | R-RICM-001 v0.1/v0.2 提案、RICM-1 理论、构念、数学和文献归所属阶段；历史定性分级及获准规范按原范围引用。首批反例与 H 共同域补正保留理论及构造性质；验证设计、工程夹具和独立复核归 validation/reviews。尚无获准实证或正式评分，不能凭计划建立空 empirical 或已完成实验。 |
| `research/CORE/` 的 proposals、stages、design、specifications、prototypes、tests、reviews、docs | 公共架构任务及真实工程交付按提案和阶段登记；模型调用契约、依赖结构与调度分别归设计和技术规范；原型说明引用 `engineering/model_contract.py`、`engineering/v003_registry.py`，测试引用实际对应测试；技术审查与使用说明分别归 reviews、docs。现有公共实现仍由 engineering 权威维护，不复制代码，不把 CORE 自行改为科学研究模块。 |
| `research/ENG/` 的 proposals、stages、design、specifications、prototypes、tests、reviews、docs | ENG-001/002 审计及工程任务按实际登记；既有版本阶段交付关联设计、接口/证据规范；执行与工作台原型引用 `engineering/eng_v002.py`、`engineering/v003_platform.py`、`engineering/v003_workbench.py`，专项 tests 关联适用实际回归；技术审查、审计补正及操作说明归 reviews/docs。LQC 规则、样本及试运行记录在当前批准范围内原位保留，既不启动新研究也不提前改变门禁。 |

未来若建设模块机器登记，须核实体与系列、路径大小写、实际普通文件与唯一标识、各版本状态、阶段与提案关系、来源提交及文件摘要。兼容映射不能出现两处独立维护同一权威文件；拒绝越域、未登记或重复正式成果、路径逃逸及违反数据授权的内容。旧机器治理登记及正式成果验收路径仍有效；具体校验适配在独立完整门禁的迁移 PR 中实施。


## 目录实施记录

上述盘点、候选摘要与准入说明为 2026-12-25 设计基线。2026-12-26 项目负责人批准 #169 合并及实际目录迁移和必要工程适配；本次 63 项活动文件的权威物理位置与旧入口处置见[逐项实施清单](structure-migration.json)。历史 Markdown 入口仅作兼容转接，不维护第二份正文；冻结材料原路径原字节保留。治理登记采用唯一 JSON 权威路径，工程消费方按新路径读入。五模块新导航和资料登记指向旧原件；未迁材料继续在原位置，无重编号、无科学状态修改。根级索引、应用生态管理及成果交付按实际文件验收。
