# RICM-1 首轮独立 AI 审议补正案卷（候选研究草案）

> **治理边界声明**：本案卷针对 `RICM/dev` 分支 `research/RICM/reviews/scientific/ricm-1-first-batch-adjudication-2026-12-25.md` 提出的 4 项首要补正条件（第 3.1–3.4 节）形成可审查的候选补正方案，**不构成正式出口裁定、不替代独立真人科学审议、不消耗任何 RES-001.01 前瞻预算余额、亦不启动 RICM-2**。

## 1. 审议输入溯源

- 源审议材料：`RICM/dev` 提交 `148292d` 下 `research/RICM/reviews/scientific/ricm-1-first-batch-adjudication-2026-12-25.md`（针对 PR #120 合并提交 `c8c864a`）。
- 审议结论摘要：保留首批六路候选材料，但在补正第 3.1–3.4 节科学比较口径并完成资源总对账前，不裁定满足 RICM-1 阶段出口；现行诊断保持 `NOT_AUTHORIZED`、`executable=false`。

## 2. 逐项补正矩阵（对应第 3.1–3.4 节）

| 审议条目 | 原审指出的具体缺陷 | 候选补正协议与工程/数学落地 | 对应验证件 | 仍待负责人/真人裁定项 |
|---|---|---|---|---|
| **3.1 历史基准的适格输入与共同分母** | 历史实现（`RP-004 v0.3 irrm_engine.py`）仅接受非空整数区间，无法表示 `NA`、`UNKNOWN`、`CONFLICT` 或非连续联合可行域；将 `NA` 写 0 或删除观察会给历史基线带来无说明优势 | 1) 强制采用全资格分母报告四元组：（不可表示数、拒判数、实际可核覆盖率、共同可比域条件比较）；2) 通过契约 $\Phi$ 的 `group_denominators` 字段永久保留原始分母与活跃分母；3) 任何外置编码须单独锁定并声明约束投影/外包，不得冒充历史原实现能力 | `p1a_contract_phi/contract_phi.py`、`ricm_irrm_contract_phi.schema.json` | 正式预登记阶段由独立审议方确认共同可比域清单 |
| **3.2 恢复能力与影响是否存在** | 构念字典 `R-L0` 同时混入“无实质后果”与“有后果但停止即直接恢复”，导致“端点不适用（NA）”“观测无后果”“有后果但可直接恢复”三类事实输出同一标签 | 拆分三列独立事实记录：`endpoint_applicable (bool)`、`substantive_consequence_observed (KNOWN_NONE / KNOWN_PRESENT / UNKNOWN)`、`recovery_action_required (NONE_DIRECT / REVERSIBLE_ACTION / IRREVERSIBLE / NA / UNKNOWN)`；规定仅有 `R-L0` 不得推出整案无影响，直接恢复后果须在强度与持续时间维继续保留 | `p1a_contract_phi/SPEC_CONTRACT_PHI.md`、Schema 状态显式分离 | `R-L0` 与 `NA` 的正式分类决策规则仍留待独立真人审议选定 |
| **3.3 对照执行假设必须成对锁定** | 仅用单一场景 ID 无法区分“固定执行条件下的规则文本对照”与“含遵守率变化的情景对照”，易将情景变化误记为证据更新 | 在接口 Schema 顶层强制要求 `comparison_id` 与 `baseline_version`，并规定：只要 `R0` 或 `R1` 的执行条件/遵守率假设发生变化，必须生成新的 `comparison_id`，禁止在旧键下增删证据记录；文本效应与实施情景效应分轨标注 | `ricm_irrm_contract_phi.schema.json`（`comparison_id` 必填） | 正式比较协议中的执行假设证据分级标准 |
| **3.4 外推与统计可行性** | 依赖图无已知边不证明组件独立；共享参考流程/同席位模型会产生共模系统误差；小样本下给定 $(c, \alpha, 1-\beta)$ 可能无可行样本量解 | 1) 在 `p1b_jirrm_dissent` 中提供共模相关 $\rho$ 下的 Beta-Binomial 尾界与 A1 尖锐上界诊断，拒绝“无边即独立”假设；2) 在 `p2b_micro_org_calibration` 中提供精确小样本 MDE 与检出率 $q_{\text{det}}$ 下的 Clopper-Pearson 上界工具，无合规样本量解时明确输出 `INFEASIBLE` 而非反复试错；3) 定向压力集仅报告设计覆盖率，禁止外推现实误判率 | `p1b_jirrm_dissent/jirrm_dissent_operators.py`、`p2b_micro_org_calibration/micro_org_calibration.py` | 独立抽样总体定义及真实组织数据授权（当前硬阻断） |

## 3. 阶段出口边界重申

- 本补正案卷仅为同阶段（RICM-1）候选补正材料，供未参与起草的独立评审方复核。
- 资源边界：不触碰已封存的 RICM 旧资源池，不擅自启用 `RICM1-AUTO-20261226-A`（3,600 AI-sec）。
