# 研究提案登记册

历史 IRRM 编号保留，不为 RP-001 至 RP-006 虚构新的流水号。具体版本、范围和裁定见[审议状态](review-status.md)及各原始目录。

| 原编号 | 系列 | 原始入口 | 当前状态与已裁定范围 |
|---|---|---|---|
| RP-001 Rev.3 | IRRM | [原材料](../research/IRRM/proposals/RP-001/Rev.3) | G1 决策规范与抽象逻辑 |
| RP-002 v0.2 | IRRM | [原材料](../research/IRRM/proposals/RP-002/v0.2) | 候选构念与四臂试评 |
| RP-003 v0.2 | IRRM | [原材料](../research/IRRM/proposals/RP-003/v0.2) | 候选测量及构造用例 |
| RP-004 v0.3 | IRRM | [原材料](../research/IRRM/proposals/RP-004/v0.3) | 候选引擎及构造用例 |
| RP-005 v0.4 | IRRM | [原材料](../research/IRRM/proposals/RP-005/v0.4) | M5-P 协议与工具构造复验 |
| RP-006 v0.2 | IRRM | [原材料](../research/IRRM/proposals/RP-006/v0.2) | 联合方案及工具构造复验 |
| RP-007 v0.3 | JR / R-JR01-001 | [原始包与勘误包归档](../research/JIRRM/proposals/RP-007/v0.3)；[独立理论复核报告](../research/JIRRM/reviews/technical/JR01独立理论复核与限定范围验收建议.md)；[正式裁定](../research/JIRRM/reviews/scientific/JR01-JR02-2026-12-06-正式裁定.md) | JR01 理论与概念限定范围验收通过；M5-E/GJ-1/实证均未验收 |

历史文件摘要、阶段、范围及迁移快照 SHA 见[冻结登记](../engineering/baseline_registry.json)；原始 ZIP 和摘要见[归档](../archives/)。历史迁移基线为 `b0a6226df168b782d35c174708a57e9255de2c92`，不推定其为每项研究的独立裁定提交。

所有历史版本的原始路径、摘要、阶段、登记状态和原包见[逐项历史索引](../research/IRRM/docs/references/history.md)。RP-001 至 RP-006 的登记仅表示 IRRM 历史分类，不分配新的 R-IRRM 流水号。R-JR01-001 已登记为 RP-007 的映射，不得再次分配。新分配编号须先核对本登记册和已批准提案，JR01 至 JR06 分开管理流水号。

## 新提案登记

新提案按系列归入 `modules/{系列}/research/proposals/{提案编号}/{版本}/`；JR 按阶段归入 `modules/IRRM/extensions/JIRRM/research/proposals/{JR阶段}/{提案编号}/{版本}/`。每个登记版本须含实际文件，版本目录与机器登记保持一致。待归档表示尚未取得版本和文件；研究中、候选、研究验收通过及正式发布须登记实际版本。研究验收须关联审议依据，正式发布须另有独立正式成果登记及发布裁定。

新增提案逐项加入下表，系列列使用研发系列代号，版本列列出所有版本，状态使用待归档、候选、研究中、研究验收通过或正式发布。机器登记与本表须同步。历史映射占用的编号不得另行分配。

| 编号 | 系列 | 版本 | 状态 | 当前附加状态 |
|---|---|---|---|---|
| R-JR02-001 | JR | v0.1 | 研究中 | PR #14 于 2026-12-06 07:16:16 UTC 合并；纯理论第一阶段曾于 07:17:33 UTC 启动（历史登记：[`faaf4a0db2e30c007dccfc5a78748543cfd1e58d`](https://github.com/qingranawa/M-RIA/commit/faaf4a0db2e30c007dccfc5a78748543cfd1e58d)）；续跑待资源核对，尚未验收 |
| R-RICM-001 | RICM | v0.1、v0.2 | 研究中 | [独立专项立项提案](../research/RICM/proposals/R-RICM-001/v0.1/proposal.md)；[有条件批准登记](../research/RICM/reviews/initiation/ricm-1-conditional-approval-2026-12-24.md)，[启动条件与资源锁定登记](../research/RICM/reviews/initiation/ricm-1-activation-readiness-2026-12-24.md)，[实际启动登记](../research/RICM/reviews/initiation/ricm-1-start-record-2026-12-24.md)（2026-12-24T14:48:47Z），尚无研究验收；[v0.2 资源覆盖与零人工工作窗](../research/RICM/proposals/R-RICM-001/v0.2/proposal.md)仅待审，现行 v0.1、授权范围及资源锁不变 |

## 前瞻候选版本登记

依据 RES-001.01 的前瞻修订范围，下表登记候选版本的拟归档目标，不改变上表既有研究状态、条件批准、历史版本和原始路径。唯一机器权威为同目录 [治理登记](governance_registry.json) 的 `prospective_proposals`，按提案编号与版本联合识别，记录精确候选正文 SHA-256。

| 提案与版本 | 目标研发分支 | 拟归档目录 | 阶段状态 |
|---|---|---|---|
| `R-IRRM-001 v0.2` | IRRM/dev | `research/IRRM/proposals/R-IRRM-001/v0.2/` | 候选，未启动 |
| `R-JR02-001 v0.3` | JIRRM/dev | `research/JIRRM/proposals/R-JR02-001/v0.3/` | 候选，未启动 |
| `R-RICM-001 v0.3` | RICM/dev | `research/RICM/proposals/R-RICM-001/v0.3/` | 候选，未启动 |
| `R-IRRM-001 v0.3` | IRRM/dev | `research/IRRM/proposals/R-IRRM-001/v0.3/` | 候选，未启动 |
| `R-JR02-001 v0.4` | JIRRM/dev | `research/JIRRM/proposals/R-JR02-001/v0.4/` | 候选，未启动 |
| `R-JR02-001 v0.5` | JIRRM/dev | `research/JIRRM/proposals/R-JR02-001/v0.5/` | 候选，未启动 |
| `R-RICM-001 v0.4` | RICM/dev | `research/RICM/proposals/R-RICM-001/v0.4/` | 候选，未启动 |
| `R-IRRM-001 v0.4` | IRRM/dev | `research/IRRM/proposals/R-IRRM-001/v0.4/` | 候选，未启动 |
| `R-JR02-001 v0.6` | JIRRM/dev | `research/JIRRM/proposals/R-JR02-001/v0.6/` | 候选，未启动 |
| `R-RICM-001 v0.5` | RICM/dev | `research/RICM/proposals/R-RICM-001/v0.5/` | 候选，未启动 |

前序版本原路径分别保留于各模块历史研发目录；未汇入主线的历史版本仍通过原研发分支追溯。主线登记候选拟归档路径时，目标研发分支尚未具备对应文件或签名提交属于待归档状态，不能据此认为候选已实施。归档后由对应研发分支核验实际正文摘要、唯一权威路径及历史版本兼容；同一编号及版本不能同时占用多个维护位置。正式生效、实际开工及科学阶段裁定另按已生效治理规范和独立证据执行，本表不作启动或验收裁定。


## 新版前瞻候选审议证据

本次登记保留原三项候选、历史路径和科学状态。真实签名原件通过独立来源分支保存，新候选仅登记送审，实际启用仍依照相应协议、资源锁及阶段门禁。

- IRRM R-IRRM-001 v0.3：真实 OpenPGP 签名源 [975971b81c1ef690e1f2a598dba40e47a34fc589](https://github.com/qingranawa/M-RIA/commit/975971b81c1ef690e1f2a598dba40e47a34fc589)。正文 SHA-256 711cd6d8421a8655491c62824135332bc6969a32e5b9ad3e6837165e9f9a4f44。独立科学范围审议同意限定候选采用；审议起止可信 UTC 与 AI 等效用量未核实。A0 固定12断言、A1数学复核尾概率1650及逆界210，A2另行准入且仅同版本截止日正式文书提取；共同模板及平台判簇须核实，少于20或无法考证仅作可行性研究。5400秒预算上限及旧M05-E/GJ1–3/P01/IRI/G1状态不变。
- JR02 R-JR02-001 v0.4、v0.5：真实 OpenPGP 签名源 [244196aee69701e3f75f4ea862d65e0c9f7f63c0](https://github.com/qingranawa/M-RIA/commit/244196aee69701e3f75f4ea862d65e0c9f7f63c0) 同时保存原v0.3正文及四预检附件、v0.4预算修订四件、v0.5综合修订五件，14文件按原摘要核验。v0.3原正文 SHA-256 cc3e99e0a1ebed12dac19898e1d218c4de0ebcb696d4d1e942fbd907c14a8930 保持；v0.4预算候选 SHA-256 339821785ce785ed53e3840b240f293ed4b8095802f9225bfb7acd65ec9ec2c0，独立审议实际UTC 2026-12-26 14:06:29–14:07:46，仅限定预算修订送审；v0.5综合候选 SHA-256 2c5fa69332930b659c7c1598247bb5d30bd94687b83cf692fbe5bab4a6d52713，独立审议实际UTC 2026-12-26 14:13:22–14:14:01，65项固定输入及原件映射、原普通/优化模式结构测试均复核通过，四项协议缺口已补齐，建议作为后续拟采用送审版本；AI等效用量未核实。旧批实际资源及余额未知，新增批次7200秒六席预算分离；旧异常正式登记、实际互斥评审、固定来源、可信计量及硬停止为后续实际准入条件。
- RICM R-RICM-001 v0.4：真实 OpenPGP 签名源 [6361c2fe6a8bfa692206fb7d5f4e3237ac7df4c0](https://github.com/qingranawa/M-RIA/commit/6361c2fe6a8bfa692206fb7d5f4e3237ac7df4c0)。正文 SHA-256 4783ba214ada4f36d925c356ae9fb805cc787992d0656e1c0554a7781b565de5。独立科学范围审议实际UTC 2026-12-26 14:05:44–14:07:23，99秒可见时间包络非AI等效，实际AI耗用未知；审议原件 SHA-256 8337aebb73101b0b3e5ef3cc4b1c7fb205a92380b5bfbaa7647cbee5ca28fc43。原v0.3 A–F实质范围不变、25项指定Git输入长度与摘要复核、六席3600秒上限不变；历史异常登记与其他真实准入条件分别处理。


### 2026-12-28 第三阶段迁移后准入补正候选

本次仅登记经独立工程范围复核的三个迁移兼容候选，不批准科学启动、真实评分、预算使用、历史资源结算或正式科学验收；既有七条候选记录及历史研究决议原值保留。实际独立源码审阅分支均为单一 OpenPGP 签名提交，GitHub Verified valid，Author/Committer 均为清然（qingranawa）。模块归档前 `candidate_commit` 保持 null；三个签名源证据如下，每一文件均为普通 100644 新增 Git blob。

- R-IRRM-001 v0.4：签名源 [`2a8fccc12af9916c759ee114571e86eae2fe93a3`](https://github.com/qingranawa/M-RIA/commit/2a8fccc12af9916c759ee114571e86eae2fe93a3)，正文 SHA-256 `fc773e219c5d7e677153079547275c300b74a51aca287b364b8ccfa72a00e608`。12项普通及优化模式工程测试均通过；精确现行治理摘要与原五件候选原件及计划绑定，拒旧授权、篡改、A2或真实评分。5400秒上限与原 M05-E 状态不动。 新增文件 Git blob：`admission.py` `47a1341e87d83c5af0c154ce2808ad1c219bd82a`；`proposal.md` `fa423facd6673fa3098eacdaf7701e2c817437ff`；`test_admission.py` `6fb3915ec72b04e673eb85f8b62fcd53a0167574`；`workplan.json` `8dfa45ba01f8ac2d3233fdf61fec30bbc4eadf62`。
- R-JR02-001 v0.6：签名源 [`09692ab77ec1357b750f216f96dc5de95e7b132c`](https://github.com/qingranawa/M-RIA/commit/09692ab77ec1357b750f216f96dc5de95e7b132c)，正文 SHA-256 `f35ec74478f5bcdc814195d794a27720fa38c73b396beb7cda180e8ed9dc4471`。65项实际历史/当前双对象复核普通与优化模式通过，双对象测试6项及候选入口7项两种模式通过；新入口不授实际派发。7200秒上限、历史旧池未知及 JR02 原验收状态不动。 新增文件 Git blob：`check_candidate.py` `c1c39b2a750468a05c887e059243ef0b1630e3e6`；`dual-object-lock.json` `d68fbb5f4129b111a809214d2f79bd3c26f79f2f`；`proposal.md` `0b070b464dbf5704770937a08c5771ab91719a95`；`test_candidate.py` `792598c5391ab4b4e66a16608291eea8da6da772`；`test_dual_objects.py` `7ecb087f6e89e00be6e71c697824b254e61d16dc`；`verify_dual_objects.py` `3955ea3623f9e598a7b1308bcf17efec163cbab9`。
- R-RICM-001 v0.5：签名源 [`fd67317858921487e32230ebf04536f62ed0df16`](https://github.com/qingranawa/M-RIA/commit/fd67317858921487e32230ebf04536f62ed0df16)，正文 SHA-256 `311c2d4e5fd9c703a463e84607a1da70498e633bdf4be03e30484ce66f8128ac`。25项实际历史/当前双对象复核普通与优化模式通过，双对象测试6项及7正例、36负例和2新版锁负例两种模式通过；新入口保留9项待核准入，不授实际派发。3600秒上限、原 RICM-1 与 RICM-2 状态不变。 新增文件 Git blob：`check_activation.py` `69c12800c3382ac2fddc126f59d1a1a3cfa7a64b`；`dual-object-lock.json` `94ebebfbd6f7d180c297fc34dc94b742560c4bc7`；`prelaunch-candidate.json` `2838d3fc2859d66b7e5652dc48cf6c5ab417f4e4`；`proposal.md` `d4ae208c65b5541ac24809fd01a5a1ca2138473b`；`test_dual_objects.py` `7ecb087f6e89e00be6e71c697824b254e61d16dc`；`verify_dual_objects.py` `afbf38d17810cf356a9b844d7f17096454e0b353`。
