# RICM-1 首批研究交付、计量及复核登记

## 1. 范围与交付

本批依据 [R-RICM-001 v0.1](../proposals/R-RICM-001/v0.1/proposal.md)、[启动条件及资源锁](../../reviews/ricm-1-activation-readiness-2026-12-24.md)及[2026-12-24 实际启动登记](../../reviews/ricm-1-start-record-2026-12-24.md)。派发输入为签名提交 [4629513](https://github.com/qingranawa/M-RIA/commit/4629513f1adb53bc8565f57e92317713d95bca2d)，集成基线为已验收的 RICM/dev [2774e95](https://github.com/qingranawa/M-RIA/commit/2774e95c5722e319444c0b5c873c836544137fd9)。任务、权限及预算由原启动收据和首批分配锁绑定，分配绑定摘要为 `79ed419501e3b45f02d3487136f7dbd622e97da816778723c075c56f01d922f5`。

| 任务编号 | 首批实际交付 |
| --- | --- |
| RICM1-THEORY-001 | [六维构念字典、比较单位、方向/子集后果记录、证据状态与24项候选定性锚点](constructs-and-measurement.md) |
| RICM1-MATH-001 | [候选比较形式化、限定公理证明、序数与集合约束、联合实现及聚合反例](mathematical-formalization.md) |
| RICM1-LITERATURE-001 | [公开原始来源定位、理论与统计依据、许可及外推限制](literature-evidence.md) |
| RICM1-VALIDATION-001 | [测量/聚合分轨、家族及组件分区、参考与盲态、比较指标和统计计划](validation-design.md) |
| RICM1-ADVERSARIAL-001 | [逆向审查情景、固定分母变体及可证伪关系](adversarial-cases.md) |
| RICM1-ENGINEERING-001 | [非执行性接口合同](engineering-contract.md)、[形状定义及夹具重放证据](engineering-fixtures/replay-evidence.json) |

## 2. 独立技术复核

实际复核者角色 `RICM1-independent-tech-review-01`，于 2026-12-24T14:22:24Z 接受职责，负责人于14:35:03Z确认任命，14:40:56Z完成角色冲突披露。职责限于独立 AI 技术复核：未参与六路受审文稿编写、实施或研究执行，共享平台、可能同源模型和部分讨论上下文；自身参与的启动与计量方案另行回避，不代替独立真人科学审议。

复核报告于 2026-12-24T15:11:33Z 完成，独立复核者对以下精确字节给出工程集成建议：六路原P1均经修订和定向复查关闭，无未闭合P0/P1。报告原件保留，SHA-256：`9c36d5a3eed09aa23ab6f587bfbbaac25d88e0f6c9a8e54c031010a307cbf830`。

| 最终审阅对象 | SHA-256 |
| --- | --- |
| [constructs-and-measurement.md](constructs-and-measurement.md) | `c5df7ee74b0c0446609bd401e2fecf03a64cc7a2b26d878dec0ce3a78a4d39dc` |
| [literature-evidence.md](literature-evidence.md) | `89084ba87918755ee6b1e14a18d0b73d4c6f48511840b0faffb88ff5ac6e5368` |
| [mathematical-formalization.md](mathematical-formalization.md) | `c5bb786333210f6b9a82f576492941abaf02f1a40258fb69b60db9da869aed1f` |
| [adversarial-cases.md](adversarial-cases.md) | `50eadbc4f5ae13f4745899185dc431f2994b8ede53d81aa9c4c69cfe6f570582` |
| [validation-design.md](validation-design.md) | `d16ba5ec0227838958afa532d86c581f75fafa4ec5775fd87e733743b1125195` |
| [engineering-contract.md](engineering-contract.md) | `2b7a25cc1034b4b2c1341c990334cdcd4788ebf26e0bbc07d3421d9d6359d7cf` |
| [engineering-fixtures/check_fixture.py](engineering-fixtures/check_fixture.py) | `7c337c76133251a38556b9d171602b6b118e79f66baecd02f184b55524ebb909` |
| [engineering-fixtures/envelope.schema.json](engineering-fixtures/envelope.schema.json) | `0fcd95015735b1a6c85afb933d949a535d0652e811a2f733bbf75bfd3f75981f` |
| [engineering-fixtures/input.fixture.json](engineering-fixtures/input.fixture.json) | `84558eacb803514b3a6ad86db78a0f488ce3e16055df066a324265e7047f393a` |
| [engineering-fixtures/receipt.fixture.json](engineering-fixtures/receipt.fixture.json) | `3ac24be04b5c907b3c93acfbd922eb065a1be666f945a5e07e431c7b1f2e9435` |
| [engineering-fixtures/replay-evidence.json](engineering-fixtures/replay-evidence.json) | `3211b6c0abf16b4e968fbabcf648ed67ca0e531188448759352d10d218a96d8f` |

重点复核：父后果与方向性子集、去重及未知交集；零值需要检出能力和覆盖证据；正向证实与未排除集合分离；相邻锚点仍为候选；数学比较键和约束适用条件；固定分母与组件独立分区；参考盲态；工程封套四态子集严禁将 BOUNDED 或 OUT_OF_SCOPE 强制转换。非阻断的术语统一意见保留于原报告，未擅改已审原件。

## 3. 已核活动登记

六路线各上限2,400 AI秒，协调与整合合计上限3,600 AI秒，执行缓冲3,600 AI秒、独立复核预留7,200 AI秒；总上限28,800 AI秒，人时另上限43,200秒，外采预算0元。以真实工作窗口保守上界计量，而非CPU秒数或精确模型活跃秒数。明确可核验等待按被记录时长排除；并行角色分别累计，同一角色不重复，首批前置登记和其他项目不计入本账。

本表为截至 2026-12-24T15:11:59Z 的已核与已回报可核验窗口汇总，含协调者转录的真实报告，不作为全量结算或最终余额。原始收据原件由授权保管人保存；文献和验证以及主协调者所报告的活动另保存来源明确的转录记录，不冒充独立计量器或原始签名。原收据中数学/对抗简称及修订后缀对应正式任务编号，不另立重复任务。

| 任务编号 | 本批已登记秒数 | 上限秒数 |
| --- | ---: | ---: |
| RICM1-THEORY-001 | 561 | 2,400 |
| RICM1-MATH-001 | 84 | 2,400 |
| RICM1-LITERATURE-001 | 521 | 2,400 |
| RICM1-VALIDATION-001 | 908 | 2,400 |
| RICM1-ADVERSARIAL-001 | 60 | 2,400 |
| RICM1-ENGINEERING-001 | 734 | 2,400 |
| RICM1-COORDINATION | 373 | 3,600 |
| RICM1-REVIEW-01 | 426 | 7,200 |

六路执行小计 **2,868 秒**，独立技术复核 **426 秒**，已登记协调及整合 **373 秒**（主协调者实报206秒、集成协调者已核167秒）；上述窗口已登记合计 **3,667 秒**。该数不含尚未完成对账的其他协调活动或本登记截点后工作；不能据此确认全量余额。真人活动无经核验的完整计量资料，不补填为零。当前交付未使用真实案例数据，不记录不存在的实验、真人评审或外采消费。

| 任务 | UTC 活动窗口（2026-12-24） | 计入秒数 | 收据 SHA-256 |
| --- | --- | ---: | --- |
| RICM1-ADVERSARIAL-001 | 14:53:06–14:53:46 | 40 | `0c56c3cbe11dd182667c7b89016d43cb9ad71f59be6956f55ebf209b59de8bf0` |
| RICM1-ADVERSARIAL-001 | 15:02:17–15:02:37 | 20 | `c55aa7b091c82533507923b84a765a2c86a1b88f693972cd7be984a595e36830` |
| RICM1-COORDINATION | 14:50:46–14:51:47 | 61 | `0a5c88c4a04628384afdd2bf2930311e2216bbfb75689c44b6a988cabc630841` |
| RICM1-COORDINATION | 14:53:46–14:54:40 | 49 | `0a5c88c4a04628384afdd2bf2930311e2216bbfb75689c44b6a988cabc630841` |
| RICM1-COORDINATION | 15:02:37–15:04:18 | 96 | `0a5c88c4a04628384afdd2bf2930311e2216bbfb75689c44b6a988cabc630841` |
| RICM1-COORDINATION | 15:08:00–15:08:57 | 57 | `cf9f535266405287b2af4283bca1263c4283a36509c6086487e64bef72d263e3` |
| RICM1-COORDINATION | 15:09:40–15:10:20 | 40 | `cf9f535266405287b2af4283bca1263c4283a36509c6086487e64bef72d263e3` |
| RICM1-COORDINATION | 15:10:49–15:11:59 | 70 | `cf9f535266405287b2af4283bca1263c4283a36509c6086487e64bef72d263e3` |
| RICM1-ENGINEERING-001 | 14:51:46–14:58:05 | 379 | `f38f12a3753f459912b94fdc811ee68d1d93ecea90b4a07854ce504afc22344b` |
| RICM1-ENGINEERING-001 | 14:59:19–15:00:50 | 91 | `f38f12a3753f459912b94fdc811ee68d1d93ecea90b4a07854ce504afc22344b` |
| RICM1-ENGINEERING-001 | 15:02:38–15:07:02 | 264 | `c6e2a784d09dc308a7b515acc778db2ba8a2065ad9883f8c27b53a35fc699f31` |
| RICM1-LITERATURE-001 | 14:51:25–14:59:36 | 491 | `a9687c72f1473c83226966f3d1f14bdfff34728254af17cfe433faf0c540f50d` |
| RICM1-LITERATURE-001 | 15:04:11–15:04:41 | 30 | `a9687c72f1473c83226966f3d1f14bdfff34728254af17cfe433faf0c540f50d` |
| RICM1-MATH-001 | 14:51:47–14:52:54 | 67 | `0c56c3cbe11dd182667c7b89016d43cb9ad71f59be6956f55ebf209b59de8bf0` |
| RICM1-MATH-001 | 15:01:53–15:02:10 | 17 | `c55aa7b091c82533507923b84a765a2c86a1b88f693972cd7be984a595e36830` |
| RICM1-REVIEW-01 | 15:00:05–15:02:34 | 143 | `bf396f33a96f39b490737a531233ce76fc30ad5e36fe7a8402d22c517a8c369e` |
| RICM1-REVIEW-01 | 15:02:34–15:04:18 | 104 | `717977e6e40f5cbda36fd32c8da4e6fe3958ceefd71bdd9b10e7d4414d1a0d36` |
| RICM1-REVIEW-01 | 15:05:52–15:06:54 | 62 | `7c81032f94646c84354cc614a10a2888c053182d51b682e64ef424a2d2b3b1aa` |
| RICM1-REVIEW-01 | 15:07:35–15:08:23 | 48 | `058280e9fea5cdca5adf33c6b805a2909c60d01cdd6b9f0527c260c0a0140a14` |
| RICM1-REVIEW-01 | 15:10:24–15:11:33 | 69 | `9c36d5a3eed09aa23ab6f587bfbbaac25d88e0f6c9a8e54c031010a307cbf830` |
| RICM1-THEORY-001 | 14:51:09–14:57:06 | 357 | `190c5a096d1b81e7be3b6b871a2a44dd7399c6f13bae82694643261d2d0363e7` |
| RICM1-THEORY-001 | 15:01:53–15:05:17 | 204 | `9dfcbd0dd32dd932e6f1baec27dfe5f4966891be4fdf9ca75160e6527da6c9b8` |
| RICM1-VALIDATION-001 | 14:51:40–15:04:13 | 705 | `181ab82b4bc22553ae9d85fd09e10b50edff6f74594e4f742db550223d87b1c1` |
| RICM1-VALIDATION-001 | 15:06:36–15:10:04 | 203 | `181ab82b4bc22553ae9d85fd09e10b50edff6f74594e4f742db550223d87b1c1` |

工程初批明确中断等待不计；验证两段分别扣除可证等待48秒、5秒；独立复核首段扣6秒；主协调者后两段各扣5秒。其余所列秒数为对应可核验活动窗的保守上界。同一收据覆盖多个分段时摘要相同，计入秒数仅取该行所列分段。

本次私有汇总检查点 SHA-256：`699c95cdb6a667887bfd50443ba388ae7cc9090b3e2c872960485d07689619e6`。后续活动另行如实登记，不覆盖本检查点。

## 4. 工程重放与后续审议

集成时三项独立进程重放已核工程夹具的形状与引用检验31/31、固定CORE回声5/5、固定验证桥接4/4；标准JSON Schema全量符合性未验证。与[工程复跑证据](engineering-fixtures/replay-evidence.json)记载的相应 stdout 摘要一致，未调度研究实验或科学评分。

本批提供理论、数学、比较协议和非执行性接口证据，不判定构念现实有效或测量可靠，不选择正式聚合函数、权重、阈值，不执行构造研究或真实评分。下一步通过独立审议确定适格的定义、相邻锚点与测量规程，确定比较方法和研究统计设计、实际来源与许可、参考独立性以及下一阶段资源。第一阶段正式科学验收、RICM-2启动、真实数据收集以及任何执行权限仍按原研究程序另行审议。
