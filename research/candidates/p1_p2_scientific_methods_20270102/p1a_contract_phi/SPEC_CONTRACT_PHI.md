# P1a 候选技术规范：状态保持跨模型接口契约 $\Phi$（RICM $\to$ IRRM / JIRRM）

> **科学边界声明**：本文档与配套代码属于 **候选理论/方法学与计算研究（理论证明 / 计算验证 / 模拟验证 / 构造案例验证）**，不构成正式科学验收、参数冻结或版本发布；不修改任何已冻结的 M1–M4 基线，也不强行合并 IRRM、JIRRM 与 RICM 三个具有独立科学边界的模型。

## 1. 设计目标与模型职责边界

- **IRRM**：制度方案的规制合理性与硬门禁综合裁定（输出区间 $[\underline{\text{IRI}}, \overline{\text{IRI}}]$ 与 $G1 \in \{A, B, C, D, E\}$）。
- **JIRRM**：多主体联合审议、评审分歧与少数重大异议保留。
- **RICM**：事前/事后影响分级，采用六态分类 $\Sigma_{\text{RICM}} = \{\text{KNOWN}, \text{BOUNDED}, \text{UNKNOWN}, \text{CONFLICT}, \text{NA}, \text{OUT\_OF\_SCOPE}\}$。

朴素映射将 `BOUNDED` 退化为 `[0, 4]`、将 `CONFLICT` 退化为普通未知 `U` 而不触发矛盾门禁、将 `NA/OUT_OF_SCOPE` 填 0，导致带实质矛盾的高分方案被静默批准（`CE-XMOD-01`）以及不适用项被误判为极低分（`CE-XMOD-02`）。契约 $\Phi$ 通过显式状态保持映射消除上述失真。

## 2. 形式化映射定义 $\Phi$

对任意组 $g \in \mathcal{G}$ 及其指标集合 $I_g$（组权重 $W_g \in \mathbb{Q}_{>0}$）：

1. **活跃子集与组内重归一化**：
   $$I_g^{+} = \{j \in I_g : s_j \notin \{\text{NA}, \text{OUT\_OF\_SCOPE}\}\}$$
   - 若 $|I_g^{+}| > 0$，活跃指标精确有理权重为 $w_j' = W_g / |I_g^{+}|$，并记录原始分母 $|I_g|$ 与活跃分母 $|I_g^{+}|$ 及剔除原因。
   - 若 $|I_g^{+}| = 0$（空组），**失效闭环（fail-closed）**：不输出点估或区间，置 $I = -1$、$G1 = C$。
2. **状态区间保持**：
   - `KNOWN(v)` $\mapsto [v, v]$；
   - `BOUNDED([a, b])` $\mapsto [a, b] \subseteq [0, 4]$（严格保留紧凑子区间）；
   - `UNKNOWN` $\mapsto [0, 4]$；
   - `CONFLICT([a, b])` $\mapsto [a, b]$（未提供边界时 $[0, 4]$）且**强制绑定硬门禁 $K03_{\text{eff}} = -1$**。
3. **跨模型共享事实防重复计量**：
   - 所有活跃指标必须携带 `fact_ids` 溯源列表；若同一 `fact_id` 同时出现于多个指标且缺少有效 `non_duplication_waiver`，或同时跨 `S` 组（`S01–S04`）与 `R` 组（`R02`）导致严重度重复计量（`IRI5` 下隐性权重膨胀 $+33.33\%$），契约 $\Phi$ 强制置 $K03_{\text{eff}} = -1$ 并记录冲突溯源。

## 3. 配套文件与可复现验证

- JSON Schema：`ricm_irrm_contract_phi.schema.json`（Draft 2020-12）
- 精确有理数参考实现：`contract_phi.py`
- 单元测试：`test_contract_phi.py`
- 确定性输出（`SEED = 20270102`）：`outputs/p1a_contract_phi_summary.json`、`outputs/p1a_contract_phi_comparison.csv`
