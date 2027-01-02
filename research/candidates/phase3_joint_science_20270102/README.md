# M-RIA Phase 3 联合科学研究与候选规范 v3 交付包（2027-01-02）

> **治理边界与验证类型声明（CANDIDATE — NOT FORMAL PRODUCTION SPEC）**
> - **候选研究定位**：本目录全部成果属于 **候选科学研究、数学规范与参考实现（Candidate Specification v3）**，严禁未经规定审议程序直接替换冻结的 M1–M4 生产规范，亦不构成科学验收、参数冻结或正式发布声明。
> - **冻结基线零修改**：本分支未修改 `engineering/baseline_registry.json` 中登记的 331 项冻结原件，亦未修改 `formal_results/` 或 `results/registry.json`。
> - **验证类型严格区分**：本阶段全部定量结论均属于 `理论证明`、`计算验证` 或 `模拟验证`（固定确定性随机种子 `SEED = 20270104`）。由于当前仍为 **0 真实微型组织制度案例、0 独立人类评审员**，`真实实证验证` 明确保持受阻与未完成状态，不得虚构任何真实样本或人工评审结果。

## 交付清单

| 编号 | 文件 | 对应指令章节 | 核心内容 |
|---|---|---|---|
| 01 | [01_cross_branch_progress_and_dependencies.md](./01_cross_branch_progress_and_dependencies.md) + [JSON](./01_cross_branch_progress_and_dependencies.json) | 第二章 | 全仓库 8 条活动分支科学进度、依赖拓扑与 6 类精确状态盘点 |
| 02 | [02_joint_uncertainty_identifiability_and_double_counting.md](./02_joint_uncertainty_identifiability_and_double_counting.md) + [LaTeX](./02_joint_uncertainty_identifiability_and_double_counting.tex) | 第三章 1, 3 | IRRM–JIRRM–RICM 跨模块重复计量定理、Contract Φ v2、小评审团（$M=3\text{--}5$）可识别性定理与有限样本稳定界 |
| 03 | [03_adversarial_literature_and_paradigm_benchmark.md](./03_adversarial_literature_and_paradigm_benchmark.md) + [Bibliography JSON](./03_verified_bibliography.json) | 第三章 2, 5 | 12 篇经 DOI 核验的外部挑战文献综述与 6 范式 × 5 场景统一对照实验（含 Candidate v2 被证伪/超越场景） |
| 04 | [04_parameter_identifiability_partition.md](./04_parameter_identifiability_partition.md) + [CSV](./04_parameter_identifiability_partition.csv) | 第三章 4 | 联合流水线全部参数的三分法严格划分（解析可导 / 计算可界定 / 严格可证仅实证可识别） |
| 05 | [05_candidate_v3_math_spec_and_diff.md](./05_candidate_v3_math_spec_and_diff.md) | 第四章 | Candidate v3 形式化数学规范、参考算法伪代码、v0.4 vs v2 vs v3 差异与兼容性迁移分析 |
| 06 | [mria_candidate_v3.py](./reference_impl/mria_candidate_v3.py) + [test_vectors_v3.json](./reference_impl/test_vectors_v3.json) + [test_mria_candidate_v3.py](./reference_impl/test_mria_candidate_v3.py) | 第四章 | 零第三方依赖 Python 3.11+ 候选参考实现、标准/对抗/边界测试向量与单元测试套件 |
| 07 | [run_all_phase3_experiments.py](./experiments/run_all_phase3_experiments.py) + [EXPERIMENT_MANIFEST.json](./experiments/EXPERIMENT_MANIFEST.json) | 第三、四章 | 确定性实验脚本（`SEED = 20270104`）、8 份 LF 原始 CSV/JSON 产物与 SHA-256 清单 |
