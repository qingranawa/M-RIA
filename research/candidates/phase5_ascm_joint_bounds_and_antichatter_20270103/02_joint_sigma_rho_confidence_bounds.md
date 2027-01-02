# 02. 边际方差与相关系数联合未知时的有限样本置信界（Contract $\Phi$ v2，CANDIDATE ONLY）

> **候选状态声明**：本规范针对 Issue #269 问题 2，放宽 Phase 4“边际标准差 $\sigma_k$ 已知”假设，推导并验证联合未知 $(\sigma_k, \rho_{ij})$ 时的有限样本安全置信界，不冻结任何正式参数。

## 1. 理论动机与对插件式 $\hat{\sigma}_k$ 的证伪

对于 Contract $\Phi$ v2 跨模块线性合成量 $S = \sum_{k=1}^K a_k X_k$（$K = 3$ 对应 IRRM、JIRRM、RICM），其真实联合方差为：

$$
V_{\text{true}} = \sum_{k=1}^K a_k^2 \sigma_k^2 + 2 \sum_{1 \le i < j \le K} a_i a_j \sigma_i \sigma_j \rho_{ij}.
$$

Phase 4 仅对 $\rho_{ij}$ 施加了 Fisher-$z$ 上置信界而将 $\sigma_k$ 视为已知。当 $\sigma_k$ 与 $\rho_{ij}$ **同时**由同一小样本（$N \in \{10, 15, 20, 30\}$）估计时，样本标准差 $\hat{\sigma}_k$ 的右偏抽样分布会导致严重欠覆盖——**即使使用插件式 Cauchy–Schwarz 上界（$\sum_k |a_k| \hat{\sigma}_k$）在高正相关 $N = 10, \rho = 0.85$ 下亦跌破 90% 覆盖率**。

## 2. 候选联合置信界构造方法

1. **同步 $\chi^2$-方差 UCB + Bonferroni Fisher-$z$ UCB（`Joint_Chi2_FisherZ`）**：将单侧族错误预算 $\delta = 0.10$ 均分为 $\delta_\sigma = 0.05$ 与 $\delta_\rho = 0.05$：
   $$
   \sigma_k^{\text{UCB}} = \hat{\sigma}_k \sqrt{\frac{N - 1}{\chi^2_{N-1;\, \delta_\sigma / K}}}, \qquad
   \rho_{ij}^{\text{UCB}} = \tanh\!\left(\operatorname{atanh}(\hat{\rho}_{ij}) + \frac{z_{1 - \delta_\rho / P}}{\sqrt{\max(N - 3, 1)}}\right),
   $$
   其中 $P = K(K-1)/2$，最终上界与 $\sum_k |a_k| \sigma_k^{\text{UCB}}$ 取较小值以保证不劣于联合 Cauchy–Schwarz 界。
2. **学生化非参数 Bootstrap UCB（`Studentized_Bootstrap`）**：直接对合成序列 $S_m = a^\top X_m$ 的方差估计量构造枢轴统计量 $T^{*(b)} = (s_S^{*2} - s_S^2) / \widehat{\mathrm{SE}}(s_S^{*2})$，利用下分位数 $q_\delta(T^*)$ 构造方差上置信界，无需高斯分布假设。
3. **重尾守卫联合界（`HeavyTail_Guarded_Joint`）**：监测各模块及合成量样本超额峰度 $\hat{\kappa}_{\max}$。当 $\hat{\kappa}_{\max} > 1.5$ 时，按 Satterthwaite/Box 峰度校正公式计算有效自由度 $\nu_{\text{eff}} = \max\left(2,\, \frac{2}{2/(N-1) + \max(0, \hat{\kappa}_{\max})/N}\right)$，并叠加 $t_{\nu_{\text{eff}}; 0.95}/z_{0.95}$ 尾部保护倍率（上限 1.35）。

## 3. 全网格确定性基准结果（`exp02`，$N \in \{10,15,20,30\} \times \rho \in \{0, 0.3, 0.6, 0.85\}$，`SEED = 20270106`）

| 分布 | 方法 | 全 16 单元最低 90% 覆盖率（最差工况） | 最高 90% 覆盖率 | 平均宽度 / 真实 CS 界 | 是否全域满足 $\ge 90\%$ |
| :--- | :--- | ---: | ---: | ---: | :---: |
| 高斯（Gaussian） | `SampleCov_Plugin` | 0.8409 ($N=10, \rho=0.60$) | 0.8950 | 0.7731 | 否（证伪） |
| 高斯（Gaussian） | `PluginSigma_FisherZ` (Phase 4) | **0.8611** ($N=10, \rho=0.85$) | 0.9690 | 0.8870 | **否（证伪）** |
| 高斯（Gaussian） | `CauchySchwarz_Plugin` | **0.8673** ($N=10, \rho=0.85$) | 0.9941 | 0.9864 | **否（证伪）** |
| 高斯（Gaussian） | **`Studentized_Bootstrap`** | **0.9371** ($N=30, \rho=0.30$) | 0.9689 | **1.0673** | **是** |
| 高斯（Gaussian） | `Joint_Chi2_FisherZ` | 0.9717 ($N=30, \rho=0.85$) | 0.9999 | 1.4575 | 是（偏保守） |
| 高斯（Gaussian） | `HeavyTail_Guarded_Joint` | 0.9733 ($N=30, \rho=0.85$) | 0.9999 | 1.5184 | 是（偏保守） |
| 重尾 $t_3$ | `SampleCov_Plugin` | 0.8394 ($N=10, \rho=0.30$) | 0.9002 | 0.6837 | 否（证伪） |
| 重尾 $t_3$ | `PluginSigma_FisherZ` (Phase 4) | **0.8601** ($N=10, \rho=0.85$) | 0.9453 | 0.7832 | **否（证伪）** |
| 重尾 $t_3$ | `CauchySchwarz_Plugin` | **0.8651** ($N=10, \rho=0.85$) | 0.9747 | 0.8824 | **否（证伪）** |
| 重尾 $t_3$ | **`Joint_Chi2_FisherZ`** | **0.9460** ($N=30, \rho=0.85$) | 0.9893 | **1.2867** | **是** |
| 重尾 $t_3$ | `Studentized_Bootstrap` | 0.9386 ($N=10, \rho=0.00$) | 0.9512 | 1.4647 | 是 |
| 重尾 $t_3$ | `HeavyTail_Guarded_Joint` | **0.9615** ($N=30, \rho=0.85$) | 0.9908 | 2.1610 | 是（重尾宽保护） |

## 4. 关键科学结论与权衡边界

1. **直接证伪 Phase 4 插件式 $\hat{\sigma}_k$ 安全性**：当 $\sigma_k$ 需从同一样本估计时，`PluginSigma_FisherZ`（`0.8611` 高斯 / `0.8601` $t_3$）乃至 `CauchySchwarz_Plugin`（`0.8673` / `0.8651`）在 $N = 10, \rho = 0.85$ 均跌破 90% 覆盖率。
2. **确立有限样本安全前沿**：`Studentized_Bootstrap` 在高斯下以最紧凑区间（`1.0673x` CS 宽度）维持 $\ge 93.71\%$ 全域覆盖，在 $t_3$ 下亦保持 $\ge 93.86\%$；`Joint_Chi2_FisherZ` 具备解析闭式证明，全域 $\ge 94.60\%$；`HeavyTail_Guarded_Joint` 在重尾 $t_3$ 下将最低覆盖推升至 `96.15%`，但诚实代价是区间宽度扩大至真实 CS 界的 `2.1610x`（建议用于高安全阈值复核，不宜用于常规窄区间排序）。
