# 治理检查

`python -m engineering governance` 核验系列状态及维护模块、提案和历史映射、版本目录、正式成果登记、依赖、Markdown 路径及标题锚点。`python -m unittest engineering.governance_test` 运行正常与负向用例。历史完整性另由 `baseline_anchor.py` 和 `baseline_check.py` 独立检查。

机器登记见 [governance_registry.json](governance_registry.json)。系列状态使用 `reserve`、`existing`、`approved` 或 `governance`；已存在模块须指向历史依据，新启动须在所属模块 reviews 登记结构化 `decision`，包含 id、status=approved、path、actor、date、scope。新提案按[提案管理](proposals.md)登记全部版本、路径、系列及状态，并同步 Markdown 表。

`formal_results` 与提案登记分离。每项包含 `id`、`module`、`module_version`、`path`、`proposal`、`proposal_version`、`source_review`、`scope`、`baseline`、`dependencies`、`decision` 和 `files`。基线和依赖含 `commit`、`path`、`version`、`proposal`、`scope`；来源审议含 `status=accepted`、`proposal`、`version`、`path`、`actor`、`date`、`scope`，按来源版本独立登记，后续提案版本变化不覆盖原依据；裁定含 `id`、`status`、`actor`、`date`、`scope`、`path`；文件清单逐项含 `path`、`sha256`。全部 formal 文件须登记并核对摘要。当前真实登记为空，隔离测试不构成发布。

CI 从 PR 事件取得编号、状态、目标和实际变更路径，核验三级分支归属及既有异常路径的范围和失效条件。常规 `ci/<任务> → main` 要求有编号的开放 PR，且完整变更清单非空、属于 `CI_MAIN_WORKFLOWS` 的已登记路径；MQG 规范路径迁移核对来源与实际合并树每个变更的最终对象，并逐一核验候选独有提交的每条父边。MQG 同组迁移可连带修正一个经过旧新对象锁定的活动链接，不接受未登记工作流、任意文档、治理代码、研究索引或引擎。路径核验不判定 YAML 内容的权限和安全影响。适用规则见[分支管理](branch-management.md)；正常路径无需例外登记；历史登记不构成批准，不自动批准新 PR。普通工程合并由负责人依据 PR 实际验证决定，不设置独立行政审批门禁。机器检查不证明科学性、授权或裁定真实性，不替代强制科学审议；外部链接内容不由此验证。

当前发布集成分支的公共同步只认本仓库 GitHub 开放 PR 的 `main → release/v0.0.1`。检查核对事件中的仓库标识、源和目标引用以及非空变更；本机手填分支名、fork 中的同名分支或其他发布目标不能通过该路径。这不构成正式发布或科学验收。

## 文档门禁运行

影子日志应记录 PR 编号、head、base、试合并提交、变更路径、已验签提交数与冻结原件数。核对本次提交身份后解释分类：`documentation` 为严格治理文档候选，`full` 保留完整验收，`blocked` 表示证据或文档检查失败。影子结果只供审查。遇到启动失败，先查实际工作流事件与运行注释；公开仓保留默认事件安全限制。

核实 main 生效规则中的 MQG/EQC 必需状态 `MQG / EQC / Trusted Documentation Gate`、`MQG / EQC / Regression (ubuntu-latest)` 和 `MQG / EQC / Regression (windows-latest)` 均指定 GitHub Actions 来源并要求严格最新基线。研究验证分支 `research-validation/dev` 在此基础上还要求 MQG/SQC、MQG/DQC 和 MQG/RVC 的规范聚合状态。旧名见迁移表。检查作业的实际步骤：合格文档 PR 仍须完成两平台提交树与冻结原件核验，其他 PR 须完成原有完整回归、研究及文档检查。

证据缺失、PR 提交变化、规则漂移或门禁异常时恢复完整验收。停用时先关闭 `MRIA_DOCUMENTATION_FAST_PATH`，确认待合并 PR 已按当前基线重新获得完整验收，再调整相关必需状态或严格策略。

## M-RIA 质量门禁体系 MQG

MQG（M-RIA Quality Gate）是 M-RIA 统一质量门禁体系，统一定义和管理所有 QC（Quality Check，质量检查）。QC 是具体质量检查单元，包括 EQC、SQC、DQC、GDC、RVC、LQC 等。一个实际工作流对应一个唯一英文简称；其中的矩阵、作业、内部检查号和聚合状态不是新工作流，也不因命名而拆分。登记英文全称、中文名称、职责、触发范围、阻断等级、维护责任与状态。

工作流显示名使用 `MQG / <简称>`，文件为 `mqg-<小写简称>.yml`，治理引用为 `MQG/<简称>`。作业显示名以 `MQG / <简称> / <作业>` 标明来源；复用工作流的上下游作业用各自前缀，矩阵状态保留维度标识。无必要不改 Job ID、依赖和工件口径。CI 平台实际检查名称与工作流显示名分别验证。

| 治理名称 | 英文全称／中文名称 | 规范工作流；旧文件 | 职责及触发范围 | 门禁与维护者 | 状态 |
| --- | --- | --- | --- | --- | --- |
| MQG/EQC | Engineering Quality Check／工程质量检查 | `mqg-eqc.yml`；`acceptance.yml` | PR、既有分支推送及手动验收；Ubuntu/Windows 构造、治理、冻结、统计和模型回归，可信基线判定文档验收方式 | 两平台构造与可信文档作业为 main、research-validation/dev 必需；ENG 维护工作流，CORE 维护可信治理策略 | 已部署 |
| MQG/SQC | Scientific Quality Check／科学质量检查 | `mqg-sqc.yml`；`research.yml` | PR、现有开发及发行匹配分支推送、手动执行；运行 RCI-01–10 与研究聚合检查 | 研究聚合为 research-validation/dev 必需；ENG 维护，研究模块维护已有 RCI 判据 | 已部署 |
| MQG/DQC | Documentation Quality Check／文档质量检查 | `mqg-dqc.yml`；`docs.yml` | PR、现有开发及发行匹配分支推送、计划及手动执行；DCI-01–10 与外链诊断 | 文档聚合为 research-validation/dev 必需；外链诊断保持建议；ENG 维护，CORE 管理文档规范 | 已部署 |
| MQG/GDC | Governance Documentation Check／治理文档检查 | `mqg-gdc.yml`；`governance-documentation.yml` | main PR 影子核验和 SQC、DQC 的可信复用；判定可用的文档验收方式 | 影子不作合并授权，不替换 EQC 中的必需可信作业；CORE 维护策略，ENG 维护集成 | 已部署 |
| MQG/RVC | Research Validation Check／研究验证检查 | `mqg-rvc.yml`；`research-validation.yml` | 设施专属开发分支与适用发行 PR、设施路径推送；双平台工程夹具、分区和工件复验 | 设施聚合状态为 research-validation/dev 必需；研究验证设施维护者与 ENG | 已部署在设施分支 |
| MQG/LQC | Language Quality Check／语言质量检查 | `mqg-lqc.yml` | main 公共文档变更及有限手动观察，仅读增量 Git 文档对象并记录聚合计数、覆盖异常与耗时；不调用外部模型 | 非阻断、不设为必需；ENG 维护，CORE 维护试点边界 | 已部署：第一阶段非阻断观察 |

LQC 第一阶段于 2026-12-25 经 [#144](https://github.com/qingranawa/M-RIA/pull/144) 合入主线 985acc4，固定可信实施版本 5bb4c7d（规则 v0.1.1）。[首次 PR](https://github.com/qingranawa/M-RIA/actions/runs/51696516348) 和[首次主线推送](https://github.com/qingranawa/M-RIA/actions/runs/51697792536) 均成功记录无适用文档，而非文风通过。[有限回看](https://github.com/qingranawa/M-RIA/actions/runs/51697831659) 观察同一主线提交的 3 份公开变更文档，读取 33,751 字节，无跳过、无新增或历史匹配；扫描墙钟 32 毫秒、Python CPU 11 毫秒，作业墙钟 5 秒，外部模型请求为 0。三个作业合计墙钟 16 秒，实际平台计费不由该数推断。有效权限只含 Contents 与 Metadata 的读取。真人标注为 0，尚无可核真值误报率、漏报率或精确率；编辑建议及保护性反例继续按新留出样本和独立复核验证。初始观察不足以扩大规则或启用阻断。

目录改革期间继续以原固定 v0.1.1 范围进行七日非阻断观察。迁至 `governance/`、`research/<模块>/`、`results/`、`MAE/` 的正文尚未进入该固定观测范围；旧路径兼容入口的命中不得计为新正文覆盖。观察记录区分迁移前后范围；不混入新增路径适配试验，七日结束后单独复核范围扩展的覆盖、结果一致性及人工标注。

新增、实质修改或废弃检查应说明职责、适用分支、触发、权限、责任与退出条件，按现有治理路径独立评审、测试及记录；修改科学判据须另按研究程序。规划中只记录批准范围；研究中不接入生产；已部署须有对应运行证据；已废弃保留最后版本、替代关系及生效日，简称不分配给不同职责。

| 必需来源 | 旧 context | 规范 context |
| --- | --- | --- |
| MQG/EQC | `regression (ubuntu-latest)` | `MQG / EQC / Regression (ubuntu-latest)` |
| MQG/EQC | `regression (windows-latest)` | `MQG / EQC / Regression (windows-latest)` |
| MQG/EQC | `M-RIA Documentation Gate` | `MQG / EQC / Trusted Documentation Gate` |
| MQG/SQC | `Research Quality Gate` | `MQG / SQC / Required Research Result` |
| MQG/DQC | `Documentation Quality Gate` | `MQG / DQC / Required Documentation Result` |
| MQG/RVC | `Research Validation Gate` | `MQG / RVC / Required Fixture Results` |

迁移时保留旧必需状态，规范状态先与旧状态并行发布，但不得重复运行重型检查。临时兼容作业必须依赖同一运行的实际原作业；仅在所有相关依赖成功时成功，失败、取消、超时和适用范围内的跳过均不能通过。无关发行 PR 的原有跳过范围保持不变。

逐保护目标核对实际 PR 头、目标基线、试合并树、全部旧新检查结果与 GitHub Actions 来源。只在新状态出现在精确验收的 PR 上且已确认真实依赖时，才切换该目标的必需状态；同一个规则集原子替换对应 context，保持严格基线、来源 App、PR 审议和其他规则。清理旧名之前先读回保护，再在具有两套可发布状态的基线上核验原有路径、签名和文档轻量策略。规则切换只改变标签，不降低门禁级别。

若需回滚，先通过当前必需规则恢复兼容版，再以实际证据恢复旧必需名；不得先把保护指向不存在的状态。仅在规则读回与新一轮正常 PR 证据吻合后清理临时兼容。活动链接随真实工作流更新；既有发行、运行记录和冻结材料按历史原名保留。详细分支规则见 [分支与集成](branch-management.md)。

### MGB 分支专属门禁

MGB（M-RIA Gate for Branches）是 MQG 下辖的分支门禁适配体系。独有 MGB（Branch-Specific MGB）指某一分支在该体系下的门禁适配，仅为描述性术语，不设额外管理层级。

MQG 统一定义和管理 QC；MGB 负责分支适配，各独有 MGB 隶属于 MGB，根据自身职责从 MQG 中选取、复用和适配所需 QC。QC 与 MGB 分别表示检查单元和分支适配体系，不得混用。

各独有 MGB 采用 `<分支简称>-MGB` 命名：

| 分支／研发系列 | 独有 MGB |
| --- | --- |
| CORE | CORE-MGB |
| ENG | ENG-MGB |
| IRRM | IRRM-MGB |
| JIRRM | JIRRM-MGB |
| RICM | RICM-MGB |
| governance/integration | GOV-MGB |

MQG 的基本治理原则为 **统一定义、分支适配、按需执行**。各独有 MGB 可依分支职责确定 QC 的适用范围、触发条件及强制要求，复用既有检查能力，避免重复建设和运行无关 CI。具体调整依现行 MQG 登记与治理程序实施；JIRRM 的研发分支归属遵循[现行分支管理](branch-management.md)。

本次登记仅明确术语、体系关系和治理原则，不新增或调整工作流、文件名、检查名称、检查内容、触发机制、分支保护及强制状态。


## 自动化科学审议与语言质量验证

依 [RES-001.01](research-validation.md#6-res-00101-全面-ai-自主科研与自动化审议决议)，MQG 自动化审议核验计划与协议版本、数据及许可证据类别、来源摘要、预算锁及实际窗口、隔离角色分配、独立初稿、复算与反例、分歧和决定记录是否完整、相互一致。机器检查不能直接证明真实许可、现实效度、推断正确或科学验收。新检查以正常、篡改、缺件、角色重叠、共享结论、合成冒充实证、超额计量、协议未生效和未解决反例等负向夹具验收。既有冻结原件、适用科学门禁、必需状态、可信来源及严格基线不减。

LQC 可在隔离候选环境独立建立可核基准、盲评和保护性反例，并报告独立 AI 标注比较结果、评审配置、样本关联、分歧与复算统计；只在具有真实独立参照标签及预登记评估设计时报告其对应的准确率，不将 AI 一致率称为真实人工准确率。在线七日观察及 v0.1.1 非阻断安排保持不变，拟扩大范围和启用任何新强制门禁须另行独立验收，不借本决议直接变更 CI 触发、保护或状态名称。
