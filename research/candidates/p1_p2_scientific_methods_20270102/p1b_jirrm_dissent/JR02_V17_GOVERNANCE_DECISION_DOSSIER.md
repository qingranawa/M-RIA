# JR02 缺失原件（`cases-v17.json` 与第 4 位 Sol 评审）治理裁决简报

> **治理与资源红线**：本简报基于 `JIRRM/dev` 提交 `6a270b3` 下 `research/JIRRM/validation/reproducibility/jr02-recovery-preflight/legacy-disposition.json` 编制，**不重置或突破旧 16 AI 小时（57,600 AI-sec）上限，不虚构任何未核实余额，亦不向任何新批次结转余额（`credited_to_new_batch_ai_seconds = 0`）**。

## 1. 核验事实摘要（来自 `legacy-disposition.json`）

- **旧批次编号**：`JR02-V01-LEGACY-2026-12-06`（`R-JR02-001 v0.1`）
- **旧池上限**：57,600 AI-sec（16 AI 等效小时）；`verified_total_ai_seconds = null`，`verified_remaining_ai_seconds = null`；当前状态 `open_unreconciled`，建议处置 `retired_unreconciled`。
- **目标缺失原件清单**：
  1. `v17_fixture`（`cases-v17.json`）：**missing**；已知历史目标 SHA-256 为 `913963b6f31f1475007a0b9cafdb3765162992de0fb1933ee908385f6535c0ef`；
  2. `v17_validator`：**missing**；
  3. `v17_preregistration`：**missing**；
  4. `v17_full_run_records`：**missing**；
  5. `v17_fourth_sol_review`（第 4 位 Sol 评审）：**missing**；
  6. 仅部分恢复项：`prior_sol_rounds_1_3 = partially_recovered_verified`，`v17_terminal_summary = observed_not_reproduced`，`legacy_active_time_receipts = incomplete`。

## 2. 供项目负责人（清然）二选一的正式裁决选项

| 选项 | 裁决动作 | 适用前提 | 治理与科学后果 |
|---|---|---|---|
| **选项 A：定向寻回与哈希核验恢复** | 由项目负责人从外部历史存档/本机备份寻回 `cases-v17.json` 及第 4 位 Sol 评审原件，逐字节核验 SHA-256 精确命中 `913963b6f31f1475007a0b9cafdb3765162992de0fb1933ee908385f6535c0ef` | 确有可验证的历史原件备份，且不事后补写/伪造任何原始时间凭证或第 4 位评审 | 仅恢复 v17 历史运行的可复现审计链；**仍不得**在缺少完整活跃时间凭证时反推旧池剩余余额 |
| **选项 B：正式封存归档（推荐默认）** | 批准 `legacy-disposition.json` 的 `retired_unreconciled` 建议，正式关闭 `JR02-V01-LEGACY-2026-12-06`（结转余额严格为 `0`），将 v17 终端摘要永久标记为 `observed_not_reproduced`（不可作为科学结论依据） | 无法在合理时限内找齐原始 SHA-256 匹配原件与第 4 位 Sol 评审 | 彻底切断历史未结算证据污染；后续 JIRRM 理论与合成验证在经正式锁定审批的独立新批次（如 `JR02-V03-PROSPECTIVE-2026-12-26-A`，上限 7,200 AI-sec）中从零记账开展 |

## 3. 建议裁决记录字段

请项目负责人在 PR 评审或正式治理签核中明确勾选 **选项 A** 或 **选项 B**；在正式签核前，本分支保持旧池余额为 `null` 且不启动任何自动消耗批次。
