# M-RIA Phase 5 候选科学研究交付包（ASCM/SDID、联合 $(\sigma, \rho)$ 置信界与抗抖动漂移门禁）

> **候选状态声明（CANDIDATE ONLY）**：本目录所有数学规范、LaTeX 推导、参考实现、测试向量与基准实验均属于 **[Issue #269](https://github.com/qingran-meow/M-RIA/issues/269) 登记的候选科学研究交付件**，**不构成正式规范、不冻结任何科学参数、不宣布实证验证通过、亦零修改 331 项冻结基线文件**。外部实证阻断项（0 真实微型组织制度案例、0 独立人类评审员、`P3-C01`–`P3-C06` 仅实证可识别参数、Issue #250 签名提交）维持未解阻并如实留痕。

## 目录结构

- `01_ascm_sdid_and_conformal_time.md` / `.tex`：岭增广合成控制（ASCM，Ben-Michael et al. 2021）、合成双重差分（SDID，Arkhangelsky et al. 2021）与时间维保形推断（Conformal Inference in Time，Chernozhukov et al. 2021）的数学规范、6 类工况对照基准及明确失效边界。
- `02_joint_sigma_rho_confidence_bounds.md` / `.tex`：Contract $\Phi$ v2 在边际标准差 $\sigma_k$ 与跨模块相关 $\rho_{ij}$ 联合未知时的有限样本置信界（$\chi^2$-方差 + Bonferroni Fisher-$z$、学生化 Bootstrap 与重尾守卫联合界）及对插件式 $\hat{\sigma}_k$ 欠覆盖的证伪证明。
- `03_antichatter_eprocess_drift_gate.md`：面向非平稳跨期政策漂移的随时有效 E-过程（Anytime-Valid Mixture E-Process，Ramdas et al. 2023；Grünwald et al. 2024）与滞回冷却死区 CUSUM 抗抖动漂移门禁协议。
- `04_external_literature_verification_phase5.md` / `.json`：13 篇经 Crossref REST API 实时 DOI 核验的外部核心与挑战性学术文献索引。
- `05_candidate_v5_integration_and_diff.md`：Phase 4（Candidate v4）至 Phase 5（Candidate v5）新旧方法差异、兼容性分析与 `MRIA-PHASE5-READONLY-DIAGNOSTIC/1` 只读适配协议。
- `reference_impl/`：纯 Python 3.11+ 标准库参考实现（`mria_phase5_methods.py`、`mria_phase5_diagnostics.py`）、标准测试向量（`test_vectors_v5.json`）与单元测试（`test_mria_phase5.py`）。
- `experiments/`：固定种子 `SEED = 20270106` 的确定性基准脚本（`exp01`–`exp03`）、总控脚本（`run_all_phase5_experiments.py`）、输出数据（`outputs/`）与 SHA-256 校验清单（`EXPERIMENT_MANIFEST.json`）。

## 可复现运行命令

```bash
python3 research/candidates/phase5_ascm_joint_bounds_and_antichatter_20270103/experiments/run_all_phase5_experiments.py
python3 -m unittest -v research.candidates.phase5_ascm_joint_bounds_and_antichatter_20270103.reference_impl.test_mria_phase5
```
