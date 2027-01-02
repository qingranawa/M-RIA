# M-RIA 独立科学研究与理论复核交付集（2027-01-02）

- **核验与研究时间**：2027-01-02 19:56–20:19 UTC+8（亚洲/上海时间）
- **核验基线（完整 40 位 Commit SHA）**：
  - `main`: `e7e9ea35d2479bd4f59eb071f5c9c8990b42837a`
  - `IRRM/dev`: `610bdcde35a4c726dce450a7dbf7e2a0f2ee25ac`
  - `JIRRM/dev`: `6a270b39c69397914a97a475a97ff046db6049ba`
  - `RICM/dev`: `148292d91077b2311cfd70bab2181f822d0693a8`
  - `ENG/dev`: `bf0569ed6ae361cbc0fc98a37deb4e783e0409aa`
  - `CORE/dev`: `a4dceac8f842fade184a0f4ef870d51e93165af8`
  - `research-validation/dev`: `a8b06d61dc9d49d9629910b888762932184d7426`
- **治理与验证边界声明**：
  - 本交付集为独立理论复核与可复现计算研究，**不修改任何 331 项冻结基线原件**，**不计入 RES-001.01 任何前瞻性预算批次**，**不虚构 JR02 / RICM 已退役历史台账余额（均保持 `null`）**，**不构成任何模型的正式科学验收或发布结论**。
  - 所有验证结论严格区分为 `理论证明`、`计算验证`、`模拟验证` 与 `构造案例验证`；当前仓库 0 真实案件、0 独立人类评审员，`真实实证验证` 明确处于缺失/阻断状态。

## 交付清单（8 项）

1. [`01_M-RIA_当前科学研究状态核验报告.md`](01_M-RIA_当前科学研究状态核验报告.md)
2. [`02_M-RIA_科学理论与数学模型独立复核报告.md`](02_M-RIA_科学理论与数学模型独立复核报告.md)
3. [`03_IRRM_JIRRM_RICM_理论关系研究报告.md`](03_IRRM_JIRRM_RICM_理论关系研究报告.md)
4. [`04_科学文献与证据索引.md`](04_科学文献与证据索引.md)（机读版：[`04_literature_index.json`](04_literature_index.json)、[`04_literature_index.csv`](04_literature_index.csv)）
5. [`05_数学推导及形式化规范.md`](05_数学推导及形式化规范.md) / [`05_数学推导及形式化规范.tex`](05_数学推导及形式化规范.tex)
6. [`experiments/`](experiments/EXPERIMENT_MANIFEST.json)：4 项可复现 Python 计算实验（`SEED = 20270102`，运行 `python3 -B experiments/run_all_experiments.py`）
7. [`07_研究问题_缺陷与风险登记表.md`](07_研究问题_缺陷与风险登记表.md)（机读版：[`07_issue_defect_risk_register.csv`](07_issue_defect_risk_register.csv)）
8. [`08_后续研究立项建议及优先级排序.md`](08_后续研究立项建议及优先级排序.md)
