# P2b 候选预研方法学：微型组织事前—事后影响校准与因果检验工具包

> **治理与研究边界声明**：本方法学与工具包属于 **RICM-2 准入前置预研（理论证明 / 计算验证 / 模拟验证）**，**不启动 RICM-2、不选定正式 RICM 聚合函数、不修改冻结基线、不声称已完成真实实证验证**。

## 1. 微型组织小样本统计硬约束

1. **零投诉 $\neq$ `KNOWN(L0)`（检出率调整 Clopper-Pearson 上界）**：在检出/报告率 $q_{\text{det}} \in (0, 1]$ 下，观测到 $k=0$ 例投诉时的 $(1-\alpha)$ 精确上界为
   $$p_{\text{true, upper}} = \min\left(1, \frac{1 - \alpha^{1/N}}{q_{\text{det}}}\right)$$
   当 $N=50, q_{\text{det}}=0.25, \alpha=0.05$ 时，$p_{\text{true, upper}} = 23.26\%$（$N=20$ 时达 $55.64\%$）。因此工具包强制拦截“零投诉编码为 `KNOWN(L0)`”，要求输出 `BOUNDED` 或 `UNKNOWN`。
2. **精确小样本最小可检出效应（MDE）**：面向 $N \in \{20, 50, 100, 200, 500, 1000\}$、$p_0 \in \{5\%, 10\%\}$ 给出精确二项检验的 80% 功效 MDE 表，对无可行样本量解的场景直接输出 `INFEASIBLE`。

## 2. 事前 `BOUNDED` 预测与事后噪声观测的校准评分

通过 `comparison_id` 与 `baseline_version` 成对锁定事前区间预测 $[l, u]$ 与事后观测 $y$，采用严格适当区间评分规则 Winkler Score：
$$W_\alpha([l, u], y) = (u - l) + \frac{2}{\alpha}(l - y)_+ + \frac{2}{\alpha}(y - u)_+$$
配合经验覆盖率（Empirical Coverage）与平均宽度（Sharpness）进行双轨校准，防止过度自信窄区间与无信息全区间。

## 3. 可复现验证

运行 `python3 -B -m research.candidates.p1_p2_scientific_methods_20270102.p2b_micro_org_calibration.micro_org_calibration` 生成 `outputs/p2b_zero_reports_upper_bounds.csv`、`outputs/p2b_small_n_mde_table.csv` 与 `outputs/p2b_micro_org_calibration_summary.json`。
