# 05. Candidate v5 集成规范、Phase 4→Phase 5 差异分析与只读适配器协议（CANDIDATE ONLY）

> **候选状态声明**：本规范定义 Candidate v5（Phase 5）与 Candidate v4（Phase 4）及冻结基线引擎的差异与兼容边界。**零修改 331 项冻结基线文件**，不冻结任何正式参数。

## 1. Phase 4 → Phase 5 核心方法学差异对比

| 研究维度 | Phase 4（Candidate v4） | Phase 5（Candidate v5） | 实证量化增量（`SEED = 20270106`） | 剩余未解/新暴露边界 |
| :--- | :--- | :--- | :--- | :--- |
| 因果反事实估计 | 单纯形 SC（`convex_hull_failure` RMSE `11.5710`） | **SDID**（截距+单元/时间权重）+ **Ridge-ASCM**（LOO-CV） | 凸包违背 RMSE 降 **95.95%** 至 `0.4682`（SDID），`2.1112`（ASCM） | 强非平稳 AR(1) 漂移下仍偏误（RMSE `2.77–3.14`） |
| 小供体因果推断 | 空间置换（$J < 19 \implies \text{Power}=0$） | **时间维保形推断**（$p_{\min} = 1/T$） | $J=4, T=24$ 下 $\alpha=0.05$ 功效从 `0.0000` 升至 **`0.8200`** | 非平稳 AR(1) 下 I 类错误膨胀至 `0.3750`；预期冲击下功效归零 |
| Contract $\Phi$ v2 联合界 | 已知 $\sigma_k$ + Fisher-$z$ UCB（未知 $\sigma_k$ 下跌至 `86.11%`） | **Joint $\chi^2$+Fisher-$z$ / Studentized Bootstrap / Heavy-Tail Guard** | 全 32 单元覆盖率恢复至 **`>= 93.71%`**（Bootstrap）与 **`>= 96.15%`**（Heavy-Tail） | Heavy-Tail Guard 在 $t_3$ 下宽度达真实 CS 界 `2.1610x` |
| 在线漂移门禁 | 单阈值 CUSUM + 连续 EWMA（平稳期 `-21.33%`，FAR `87.5%`） | **Anytime E-Process** + **Hysteresis-Cooldown Deadband CUSUM**（含 `CONSERVATIVE_WIDE`） | 平稳期退化归零（`-0.06%` / `+0.02%`），FAR 降至 `0.83%–1.67%`；振荡告警降 16%–63% | `tiny_stream_N10` 短流灵敏度下降；E-过程晚突变延迟 `ARL1=6.75` |
| 只读诊断协议 | `MRIA-PHASE4-READONLY-DIAGNOSTIC/1` | **`MRIA-PHASE5-READONLY-DIAGNOSTIC/1`** | 严格深拷贝输入，向后兼容 `IRRM-FROZEN-EXPLANATION/1` 与 Phase 4 | 仅只读诊断，不写回冻结引擎 |

## 2. 只读 CORE/ENG 适配器接口契约（`MRIA-PHASE5-READONLY-DIAGNOSTIC/1`）

- **入口函数**：`run_phase5_readonly_diagnostics(engine_payload, ...)`（`reference_impl/mria_phase5_diagnostics.py`）。
- **不可变性保证**：入口立即对 `engine_payload` 执行 `copy.deepcopy`；输出显式声明 `candidate_only: true` 与 `frozen_baseline_modified: false`（由单元测试 `TV5-06` 强制断言）。
- **模块解耦**：四个诊断子块（`joint_sigma_rho_bounds`、`causal_ascm_sdid_conformal`、`antichatter_drift_gate`、`small_panel_idm_guard`）均为可选按需计算，无外部依赖（纯 Python 3.11+ stdlib）。

## 3. 持续受阻于外部条件的事项（如实保留，严禁虚构）

- **真实微型组织实证验证（`GJ-1` / `RES-001.01` / M5-E）**：当前仍为 **0 真实微型组织制度案例、0 独立人类评审员**。
- **仅实证可识别参数（`P3-C01`–`P3-C06`）**：严禁在缺乏真实实证样本前冻结。
- **Issue #250（`CONTRIBUTING.md` 合入 `main`）**：仍待负责人使用 GitHub Verified 签名密钥推送本地 bundle 至 `governance/integration`。
