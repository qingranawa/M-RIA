# M-RIA | 微型规制影响评估

Micro-Regulatory Impact Assessment (M-RIA) is a research framework for evaluating proposed rules and institutional changes in small organizations. Its current research module is the Initiation Rationality Review Model (IRRM).

M-RIA 是面向微型组织的规制影响评估研究框架。IRRM 用于研究立项合理性审查，结合实质门槛、结构化测量、精确区间计算、配置治理与程序约束。

> **研发状态：IRRM v0.4 候选草案，尚未正式发布。** M1–M4 已通过各自范围的验收，M5-P 与 PREP-02、RP-006 v0.2 已通过构造复验。M5-E 暂缓；真实案件和独立人类评审员均为 0。构造回归不能替代实证验证。

## 基线与研发提案

| 编号 | 内容 | 通过的候选基线 |
|---|---|---|
| M1 | G1 决策规范 | [RP-001 Rev.3](proposals/RP-001/Rev.3/) |
| M2 | 指标构念重构 | [RP-002 v0.2](proposals/RP-002/v0.2/) |
| M3 | SQS 变量测量标准 | [RP-003 v0.2](proposals/RP-003/v0.2/) |
| M4 | 参考计算引擎与配置治理 | [RP-004 v0.3](proposals/RP-004/v0.3/) |
| M5-P | 试评协议与工具 | [RP-005 v0.4](proposals/RP-005/v0.4/) |
| M5-E 准备 | 初筛、招募、预检 | [PREP-02](research/PREP-02/) |
| M5–M6 联合方案 | 启动、参数锁定、独立验证及发布审议 | [RP-006 v0.2](proposals/RP-006/v0.2/) |

原始历史基线：[M-RIA v0.1 / IRRM v0.3](standards/M-RIA_Framework_v0.1_IRRM_v0.3.md)。

## 仓库组织

- `standards/`：历史标准与候选规范索引。
- `proposals/`：按编号和版本保存原始提案、实现及验收材料。
- `research/`：实证准备、研究工具及空白模板。
- `reviews/`：审议状态和遗留事项。
- `archives/`：原始送审 ZIP 归档及 SHA-256 清单。

## 当前研究边界

五项 IRI、七项对照公式、权重、70 分阈值和评分量表均属候选参数。实证研究采用校准和独立验证双队列，先锁定参数再解盲。真实试评须取得组织许可、完成盲评培训、落实独立保管并通过 GJ-1 启动审议。参见[审议状态](reviews/STATUS.md)。

## 资料完整性与隐私

冻结文件不得原地改写；后续修订另建版本。原始案件、评审员身份、真实权限记录及未解盲数据应独立保管，不进入本仓库。仓库初始化未擅自选择软件许可证或宣告正式发布。


## 工程研发与审议

工程说明及运行方式见 [架构与运行指南](docs/architecture.md)，候选模型及变量见 [模型索引](docs/model.md)，研发和规范变更见 [治理与路线图](docs/governance.md)，研究材料处理见 [数据管理](docs/data-management.md)。这些文档用于解释，不覆盖冻结规范。[GJ-1 准入与证据索引](docs/gj1.md) 记录尚待落实的条件；工程验收不等于真实研究获准。

贡献与独立审查参见 [CONTRIBUTING](CONTRIBUTING.md)；研发变更参见 [CHANGELOG](CHANGELOG.md)。

