# M-RIA Phase 4 候选科学研究交付包（小样本因果置换、$\Sigma$ 非参数置信域与在线漂移重校准）

> **候选状态声明（CANDIDATE ONLY）**：本目录所有数学规范、参考实现、测试向量与基准实验均属于 **Issue #267 登记的候选科学研究交付件**，**不构成正式规范、不冻结任何科学参数、不宣布实证验证通过、亦零修改 331 项冻结基线文件**。外部实证阻断项（0 真实微型组织案例、0 独立人类评审员、`P3-C01`–`P3-C06` 仅实证可识别参数）仍维持未解阻并如实留痕。

## 目录结构

- `01_small_n_causal_sc_and_permutation.md` / `.tex`：小样本（$N = 10\text{--}30$）合成控制（Abadie 2021）+ 精确 Fisher 空间置换推断（Young 2019）+ Rosenbaum（2002）敏感性界限数学规范与 5 类不利微型组织工况压力测试（含负面/失败边界证明）。
- `02_sigma_shrinkage_confidence_regions.md`：跨模块误差相关矩阵 $\Sigma$ 的小样本非参数置信域估计与 Contract $\Phi$ v2 安全收窄边界（含 Ledoit-Wolf 向单位阵收缩在中高相关下系统性欠覆盖的证伪结论）。
- `03_online_drift_recalibration_protocol.md`：非平稳跨期政策漂移下的 ex-ante（IRRM）$\leftrightarrow$ ex-post（RICM）在线重校准与 CUSUM/Winkler 告警协议（含平稳期过追踪惩罚与快振荡失效边界）。
- `04_external_literature_verification_phase4.md` / `.json`：14 篇经 Crossref DOI 独立核验的外部核心与挑战性文献索引。
- `05_readonly_core_eng_adapter_spec.md`：零破坏性只读 CORE/ENG 诊断适配器规范与兼容边界。
- `reference_impl/`：纯 Python 3.11+ 标准库参考实现（`mria_phase4_causal.py`、`mria_phase4_diagnostics.py`）、标准测试向量（`test_vectors_v4.json`）与单元测试（`test_mria_phase4.py`）。
- `experiments/`：固定种子 `SEED = 20270105` 的确定性基准脚本（`exp01`–`exp03`）、总控脚本（`run_all_phase4_experiments.py`）、输出文件（`outputs/`）与 SHA-256 清单（`EXPERIMENT_MANIFEST.json`）。

## 可复现运行命令

```bash
python3 research/candidates/phase4_causal_and_recalibration_20270102/experiments/run_all_phase4_experiments.py
python3 -m unittest research.candidates.phase4_causal_and_recalibration_20270102.reference_impl.test_mria_phase4
```
