# P1b 候选技术规范：JIRRM 少数重大异议保护算子与组合信度套件

> **科学边界声明**：本文档与配套实现属于 **候选理论/方法学与计算研究（理论证明 / 计算验证 / 模拟验证 / 构造案例验证）**，不修改任何冻结基线，不构成正式科学验收，亦不消耗或虚构 JR02 旧 16 AI 小时池余额。

## 1. 候选联合聚合算子

1. **现行等权均值基线（`equal_weight`）**：$M$ 位评审员区间 $[\underline{x}_m, \overline{x}_m]$ 的算术平均。当 $M$ 增大时，单名吹哨评审的严重风险低分会被多数高分线性稀释（$M=7$ 时误通过率接近 $90\%$）。
2. **少数警报否决规则（`minority_alert_veto`）**：若任一评审员满足 $\underline{x}_m < 50$、显式 `dissent_flag=True` 或区间宽度 $\ge 40$，强制阻断静默通过（`approved=False`），保留吹哨人标识与原始异议理由供人工复核。
3. **不确定性惩罚 Choquet 区间算子（`choquet_uncertainty_penalized`）**：采用精确有理凸容量 $\mu(A) = (|A|/M)^2$ 对排序后的下界与上界做悲观 Choquet 积分，并在下界叠加区间宽度惩罚 $\lambda \cdot \overline{w}$（$\lambda = 1/4$），在不丢失区间表达的前提下显著压低尾部风险的误通过率。

## 2. 组合信度报告四元组与共模尾界

- 针对极差 $\Delta$ 盲区与高流行率悖论，改用 `(Krippendorff's α [interval & ordinal], Gwet's AC1, std, ρ_U)` 组合报告。
- 针对跨 AI 模型评审的非独立性，内置 `correlated_reviewer_tail_bound(n, k, p, rho)`，同时输出 i.i.d. 二项尾概率、Beta-Binomial 共模相关尾概率及 R-IRRM-001 A1 尖锐可交换上界 $\min(1, np/k)$。

## 3. 可复现输出

运行 `python3 -B -m research.candidates.p1_p2_scientific_methods_20270102.p1b_jirrm_dissent.jirrm_dissent_operators`（固定种子 `SEED = 20270102`）生成 `outputs/p1b_jirrm_summary.json`、`outputs/p1b_dissent_benchmark.csv`、`outputs/p1b_correlated_tail_bounds.csv`。
