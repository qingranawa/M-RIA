# M-RIA P1 & P2 候选科学研究方法包（2027-01-02）

> **治理与科学纪律声明**：
> - 本目录全部内容属于 **候选理论/方法学与计算研究（理论证明 / 计算验证 / 模拟验证 / 构造案例验证）**。
> - **零冻结基线修改**：不触碰 `engineering/baseline_registry.json` 登记的任何 331 项冻结原件。
> - **零越权声明**：不宣称任何模型通过正式科学验收、参数冻结、版本发布、真实实证验证或启动 RICM-2。
> - **零虚构资源余额**：不消耗、转移或虚构 RES-001.01 自动批次余额、JR02 旧 16 AI 小时池或 RICM 旧池余额。

## 目录结构

| 模块 | 目录 | 核心交付内容 |
|---|---|---|
| **P1a** | `p1a_contract_phi/` | 状态保持跨模型接口契约 $\Phi$（`contract_phi.py`、Draft 2020-12 JSON Schema、规范、单元测试）+ `RICM1_REMEDIATION_DOSSIER.md`（逐条回应 RICM-1 首轮独立 AI 审议 3.1–3.4 补正条件） |
| **P1b** | `p1b_jirrm_dissent/` | JIRRM 少数重大异议保护算子（等权基线、少数警报否决、不确定性惩罚 Choquet 区间算子）与组合信度套件（Krippendorff's $\alpha$、Gwet's AC1、std、$\rho_U$、A1 共模尾界）+ `JR02_V17_GOVERNANCE_DECISION_DOSSIER.md` |
| **P2a** | `p2a_irrm_weights_semantic_gate/` | IRRM 权重去集中化帕累托研究（未校准预登记候选权重，不动冻结权重）+ MQG/EQC 语义证据绑定门禁原型（在 `engineering/m5_round4.py` 上实现 19/19 错配 100% 拦截、13/13 合法基线零误拒） |
| **P2b** | `p2b_micro_org_calibration/` | 微型组织事前—事后影响校准预研工具包（检出率调整 Clopper-Pearson 上界防零投诉谬误、精确小样本 MDE 表、Winkler 区间校准评分；不启动 RICM-2） |

## 确定性复现命令（`SEED = 20270102`）

```bash
# 1. 运行全部 4 个候选包的单元测试
python3 -B -m unittest discover -s research/candidates/p1_p2_scientific_methods_20270102 -p "test_*.py" -v

# 2. 生成全部确定性 JSON/CSV 核验产物与 VERIFICATION_MANIFEST.json
python3 -B -c "import importlib.util, sys; from pathlib import Path; sys.path.insert(0, '.'); import research.candidates"
python3 -B research/candidates/p1_p2_scientific_methods_20270102/run_all_verifications.py

# 3. 运行仓库基线与治理门禁校验
python3 -B engineering/baseline_check.py
python3 -B -m engineering integrity
```
