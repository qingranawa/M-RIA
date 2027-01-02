# 05. 非破坏性只读 CORE/ENG 诊断适配器规范与兼容边界

> **候选状态**：CANDIDATE ONLY（承接 Issue #267 任务 4；**零修改 331 项冻结基线文件**，不触碰 `engineering/baseline_registry.json` 或 `results/registry.json`）。参考实现见 `reference_impl/mria_phase4_diagnostics.py`；测试见 `reference_impl/test_mria_phase4.py`。

## 1. 现有 CORE/ENG 冻结接口核查（只读）

通过只读核查 `engineering/v003_irrm.py`、`engineering/eng_v002.py` 与 `research/IRRM/proposals/RP-004/v0.3/demo.py`，冻结引擎输出遵循两类稳定载荷契约：

1. **`IRRM-FROZEN-EXPLANATION/1`**（由 `engineering/v003_irrm.py:_replay()` 输出）：包含 `format`、`arms`（键为 `A/B/C/D`，含 `bounds` 与 `G1`）、`H/K/FS/V01_V07` 及完整的 `provenance`（`archive_sha256`、`run_sha256`、`baseline_registry_sha256`）；
2. **`RP-004/RAW`**（由冻结引擎 `result.json` 输出）：包含 `results[arm]`（含 `bounds` 与 `G1`）。

## 2. 只读适配器契约（`MRIA-PHASE4-READONLY-DIAGNOSTIC/1`）

候选适配器 `build_readonly_diagnostic_report(engine_payload, ...)` 严格执行以下非破坏性边界：

1. **零原地修改**：入口首先对 `engine_payload` 执行深拷贝快照（`copy.deepcopy`），单元测试强制断言调用前后原始载荷逐字节相等；
2. **零基线耦合**：适配器完全位于 `research/candidates/phase4_causal_and_recalibration_20270102/reference_impl/` 内，不对 `engineering/` 任何冻结文件产生写依赖或导入副作用；
3. **四项统一只读诊断输出**：
   - `contract_phi_v2_and_sigma`：输出 Contract $\Phi$ v2 的 VIF 与保守 Cauchy–Schwarz 90% 区间；若提供 $N \ge 4$ 历史配对残差，则附加经重尾与小样本守卫的 $\Sigma$-收窄区间及宽度缩减比；
   - `walley_idm_panel`：调用 Phase 3 `walley_idm_aggregate`，在 $M=3$ 等小评审团下自动输出 `INDETERMINATE` 与 `NON_IDENTIFIABLE_SMALL_PANEL` 告警；
   - `ex_post_synthetic_control`：若提供事后面板，输出合成控制 ATT、RMSPE 比值、精确空间置换 $p$-值、`INSUFFICIENT_DONOR_POOL`（$J < 19$）与 `CONVEX_HULL_VIOLATION` 告警；
   - `online_drift_gate`：若提供 ex-ante/ex-post 流，输出最新 CUSUM 门禁状态（`NOMINAL` / `WATCH` / `DRIFT_ALERT`）、告警期次与原始/重校准 Winkler 区间评分。
4. **显式治理标签**：每份诊断报告强制携带 `candidate_only: true`、`formal_acceptance: false` 与 `modifies_frozen_baseline: false`，防止下游误作正式验收结果。

## 3. 新旧模型差异与后续迁移边界

| 维度 | 现有冻结基线（RP-004 v0.3 / v003_irrm） | Phase 4 只读诊断适配器（Candidate） | 兼容性结论 |
|---|---|---|---|
| 冻结核心算法与哈希 | 331 文件完全冻结，SHA-256 锁定 | **完全不修改、不覆盖** | 100% 向后兼容 |
| 跨模块不确定性 | 单模块独立边界 | Contract $\Phi$ v2 VIF + 守卫式 Fisher-$z$ $\Sigma$ 收窄 | 纯附加诊断字段 |
| 小评审团可识别性 | 无显式 $M=3$ 不可识别告警 | Walley IDM 强制输出 `NON_IDENTIFIABLE_SMALL_PANEL` | 纯附加告警字段 |
| 事后因果与漂移闭环 | 尚未接入 | 合成控制 + Fisher 置换 + CUSUM/Winkler 门禁 | 仅在提供事后数据时激活，缺失时返回 `UNAVAILABLE` |
