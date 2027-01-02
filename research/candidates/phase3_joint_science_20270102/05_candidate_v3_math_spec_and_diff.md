# 05 M-RIA Candidate v3 形式化数学规范、参考算法与版本差异分析

> **状态声明**：`CANDIDATE SPECIFICATION v3 — NOT FORMAL PRODUCTION SPEC`。参考实现见 [mria_candidate_v3.py](./reference_impl/mria_candidate_v3.py)，标准/对抗/边界测试向量见 [test_vectors_v3.json](./reference_impl/test_vectors_v3.json)（6/6 单元测试通过）。

## 1. 形式化数学规范

给定单次制度评估输入：IRRM 五维评分向量 $x \in [0, 4]^5$、JIRRM 审议分 $S_J \in [0, 100]$、RICM 构念/预期分 $S_R \in [0, 100]$、模块误差标准差 $\sigma = (\sigma_I, \sigma_J, \sigma_R)$、可选跨模块相关矩阵 $\Sigma$ 以及可选 $M$ 人二元评审投票 $v \in \{0, 1\}^M$：

1. **精确 IRRM 评分**：$S_I = 25 \sum_{j=1}^5 w_j x_j$（使用 `fractions.Fraction` 精确有理数计算，候选权重 $w = (\tfrac{14}{100}, \tfrac{26}{100}, \tfrac{24}{100}, \tfrac{18}{100}, \tfrac{18}{100})$）。
2. **ELECTRE-TRI 非补偿否决信度**：对参考轮廓 $b = (2.8, 2.8, 2.8, 2.5, 2.5)$ 与阈值 $(q=0.25, p=0.75, v=1.80, \lambda=0.65)$ 计算综合一致性 $C(x, b)$ 与各维不协调度 $d_j(x, b)$，合成信度 $\sigma_{\mathrm{EL}}(x, b)$；若 $\max_j d_j = 1$ 或 $\sigma_{\mathrm{EL}} < \lambda$，则触发硬否决 `FAIL`。
3. **Contract Φ v2 联合不确定性传播**：
   $$S_{\mathrm{joint}} = w_I S_I + w_J S_J + w_R S_R, \quad \sigma_{\mathrm{corr}} = \begin{cases} \sqrt{w_M^\top \Sigma w_M}, & \Sigma \text{ 已知且半正定}, \\ \sum_{k} w_{M,k} \sigma_k, & \Sigma \text{ 未知（保守 Cauchy--Schwarz 上界）}. \end{cases}$$
   输出 90% 预测区间 $[\max(0, S_{\mathrm{joint}} - 1.645\sigma_{\mathrm{corr}}),\, \min(100, S_{\mathrm{joint}} + 1.645\sigma_{\mathrm{corr}})]$ 与方差膨胀比 $\mathrm{VIF} = \sigma_{\mathrm{corr}}^2 / \sum_k (w_{M,k}\sigma_k)^2$。
4. **Walley IDM 小评审团门禁**：按 $M_{\mathrm{eff}} = M / (1 + (M-1)\rho_{\mathrm{cm}}^{\mathrm{upper}})$ 计算 $[\underline{P}, \overline{P}] = [k_{\mathrm{eff}}/(M_{\mathrm{eff}}+s),\, (k_{\mathrm{eff}}+s)/(M_{\mathrm{eff}}+s)]$；若 $M_{\mathrm{eff}} \le s$，显式触发 `NON_IDENTIFIABLE_SMALL_PANEL` 告警并强制返回 `INDETERMINATE`。
5. **三态最终裁定**：`FAIL`（ELECTRE 否决 / 评审团否决 / 区间上界 $< T$）> `INDETERMINATE`（评审团不可认证 / 区间跨越阈值 $T$）> `PASS`（区间下界 $\ge T$ 且校准概率 $\ge 0.50$）。

## 2. 参考算法伪代码

```text
ALGORITHM EvaluateCandidateV3(x, S_J, S_R, sigmas, rho_matrix, panel_votes, rho_cm_upper, T=70):
  1. S_I <- ExactFraction(25 * dot(W_CAND_V3, x))
  2. electre <- ElectreTriCredibility(x, profile=(2.8,2.8,2.8,2.5,2.5), q=0.25, p=0.75, v=1.80, lam=0.65)
  3. phi <- ContractPhiV2((S_I, S_J, S_R), W_MOD=(0.45,0.30,0.25), sigmas, rho_matrix)
  4. panel <- WalleyIDM(panel_votes, s=2.0, rho_cm_upper) if panel_votes is not None else None
  5. p_cal <- min(NormalCDF((phi.joint_score - T) / max(1.0, phi.std_corrected)), electre.credibility)
  6. IF electre.veto_triggered OR (panel != None AND panel.decision == FAIL) OR phi.ci90_high < T:
       RETURN FAIL
  7. IF (panel != None AND panel.decision == INDETERMINATE) OR phi.ci90_low < T:
       RETURN INDETERMINATE
  8. RETURN PASS
```

## 3. 新旧模型差异与兼容性迁移分析（v0.4 vs Candidate v2 vs Candidate v3）

| 维度 | 冻结基线 M-RIA v0.4 | Candidate v2（Phase 2） | Candidate v3（Phase 3，本规范） | 向后兼容性与迁移策略 |
|---|---|---|---|---|
| 权重与精度 | 集中权重（P01=31.25%），浮点 | 去集中精确分数（P=14%） | 继承去集中精确分数（P=14%） | 与 v2 完全兼容；与 v0.4 需双轨并行对照 |
| 非补偿否决 | 无否决（CFAR 84.18%） | 硬底线 `min(x) <= 1.0`（CFAR 13.80%） | ELECTRE-TRI 平滑不协调否决（CFAR 12.79%） | 严格收紧边界区 `(1.0, 1.1]`；可作为可选插件挂载 |
| 跨模块不确定性 | 隐含独立假设（VIF 最高 2.54× 低估） | 单模块 CTT 误差 + 固定滞回灰区 | Contract Φ v2（精确 $\Sigma$ / 保守 Cauchy–Schwarz 上界） | 新增只读 `phi_v2` 诊断字段，不破坏旧输入结构 |
| 小评审团聚合 | 等权多数决 | 无正则 Dawid-Skene EM + 异议否决 | Walley IDM 信度集 + 不可识别告警（建议 $M \ge 5$ 时再辅以贝叶斯 DS） | 新增 `INDETERMINATE` 状态；消费端需支持三态门禁 |
| 事后校准工具 | 点阈值准确率 | 模拟对照 | 严格恰当评分（Brier / Winkler）+ 精确 Fisher 置换检验 | 纯增量诊断层，零破坏性 |
