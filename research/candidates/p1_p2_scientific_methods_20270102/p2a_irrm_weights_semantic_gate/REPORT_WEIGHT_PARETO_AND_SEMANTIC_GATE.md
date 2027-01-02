# P2a 候选研究报告：IRRM 权重去集中化帕累托分析与 MQG/EQC 语义证据绑定门禁原型

> **科学边界声明**：本文档与配套代码属于 **候选理论/方法学与计算研究（计算验证 / 模拟验证 / 构造案例验证）**。所有候选权重向量均明确标记为 **未校准预登记候选方案（`uncalibrated_preregistration_candidate_only`）**，**绝不替换**已冻结的 M1–M4 权重；任何正式权重调整仍须通过人类/真实组织实证验证。

## 1. IRRM 权重去集中化帕累托研究（`irrm_weight_pareto.py`）

在保持冻结基线（`IRI5`：$HHI = 157/1024$、$N_{\text{eff}} = 6.522$、`P01` 方差占比 $63.69\%$；`IRI7`：$HHI = 167/1600$、$N_{\text{eff}} = 9.581$、`P01` 方差占比 $59.88\%$）完全只读不变的前提下，比较了 4 组精确有理去集中化候选权重（`cand_A` 上限截断、`cand_B` 组等权、`cand_C` 组规模平方根有理化、`cand_D` 指标全等权），在 $HHI$、$N_{\text{eff}}$、`P01` 方差占比、`PassT70` 的 Saltelli-Sobol 总效应平衡度及保序凹/凸重标定翻转率上的帕累托权衡。完整数据见 `outputs/p2a_weight_pareto.csv` 与 `outputs/p2a_weight_pareto_summary.json`。

## 2. MQG/EQC 语义证据绑定门禁原型（`semantic_evidence_gate.py`）

针对 M5 Round 4 中 19/19 错配证据通过结构校验的语义效度缺口，原型门禁实现 4 条确定性语义规则：
- **SEM-01**：指标—证据语义类别与 `fact_id` 绑定一致性校验；
- **SEM-02**：精确有理数值、单位与分母定义域一致性校验（如 `population > 0`、`exposure ∈ [0, 1]`、`duration >= 0`）；
- **SEM-03**：证据固定时间戳（`fixed_at`）、事实时间戳（`at`）、截断时间（`cutoff_at`）及基线版本对齐校验；
- **SEM-04**：跨指标共享证据/共享事实防重复计量显式标记校验。

直接在 `engineering/m5_round4.py` 生成的 19 个错配压力案例与 13 个合法基线上运行复核：**19/19 错配全部拦截（100.0%），13/13 合法基线零误拒（0.0%）**。原始审计结果见 `outputs/p2a_round4_19_mislinks.csv` 与 `outputs/p2a_round4_semantic_gate_audit.json`。
