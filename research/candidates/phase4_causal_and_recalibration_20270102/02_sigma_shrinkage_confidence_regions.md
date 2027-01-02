# 02. 跨模块误差相关矩阵 $\Sigma$ 的小样本非参数置信域估计与 Contract $\Phi$ v2 收窄边界

> **候选状态**：CANDIDATE ONLY（承接 Issue #267 任务 2；未冻结、未构成正式规范）。参考实现见 `reference_impl/mria_phase4_causal.py`；确定性实验输出见 `experiments/outputs/exp02_sigma_shrinkage_confidence.csv`（`SEED = 20270105`）。

## 1. 研究动机：为何需要收窄 Contract $\Phi$ v2，又为何必须严防欠覆盖

Phase 3 确立的 **Contract $\Phi$ v2** 在跨模块共享证据相关矩阵 $\Sigma$ 未知时，采用最坏情况 Cauchy–Schwarz / Fréchet 上界 $\sigma_{\mathrm{CS}} = \sum_{k=1}^K w_k \sigma_k$。当真实相关系数 $\rho = 0$ 时，该上界虽保证绝对保守覆盖，但会造成高达 **41.7%** 的区间宽度冗余（对 $w=(0.4,0.3,0.3), \sigma=(4,4,4)$，$\sigma_{\mathrm{true}}=2.3324$ 而 $\sigma_{\mathrm{CS}}=4.0000$）。

然而，当仅有 $N \in [10, 30]$ 条历史配对观测时，直接采用样本协方差或经典收缩估计量是否安全？本节对比 6 种估计器：

1. **`SampleCov`**：无偏样本协方差矩阵插值 $w^\top \hat{S} w$；
2. **`LedoitWolf`**：Ledoit & Wolf（2004）向缩放单位阵 $\mu I_K$ 的解析最优线性收缩；
3. **`FisherZ_UCB`**：基于 Fisher（1915）方差稳定变换的 Bonferroni 调整单侧上置信界 $r_{ij}^{\mathrm{UCB}} = \tanh(\operatorname{atanh}(\hat{r}_{ij}) + z_{1-\alpha/P}/\sqrt{N-3})$；
4. **`Bootstrap_UCB`**：带有限样本修正 $\sqrt{N/(N-1)}$ 的非参数 Bootstrap 上分位数（Efron & Tibshirani 1994）；
5. **`CauchySchwarz`**：Contract $\Phi$ v2 保守上界；
6. **`Guarded_Rec`**：带小样本（$N < 15$）与重尾峰度（超额峰度 $> 2.5$）自动回退守卫的收窄估计器 $\min(\hat{\sigma}_{\mathrm{FZ}}, \sigma_{\mathrm{CS}})$。

## 2. 确定性对照实验结果（`exp02_sigma_shrinkage_confidence.csv`，`SEED=20270105`）

在 $K=3, w=(0.4,0.3,0.3), \sigma=(4,4,4)$，每次条件 $200$ 次重复 $\times 20$ 个样本外预测抽样下，代表性结果如下：

| 分布 | $N$ | $\rho_{\mathrm{true}}$ | 方法 | 估计均值 $\hat{\sigma}$ | 相对 CS 宽度缩减 | $P(\hat{\sigma} \ge \sigma_{\mathrm{true}})$ | 90% 经验预测覆盖率 |
|---|---:|---:|---|---:|---:|---:|---:|
| Gaussian | 10 | 0.00 | SampleCov | 2.3127 | 42.18% | 0.520 | **0.8815 (欠覆盖)** |
| Gaussian | 10 | 0.60 | **LedoitWolf** | 2.9122 | 27.20% | **0.075** | **0.8347 (严重欠覆盖)** |
| Gaussian | 10 | 0.85 | **LedoitWolf** | 3.4257 | 14.36% | **0.000** | **0.8618 (系统欠覆盖)** |
| Gaussian | 10 | 0.60 | FisherZ_UCB | 3.7874 | 5.31% | 0.965 | **0.9335** |
| Gaussian | 10 | 0.85 | Bootstrap_UCB | 4.1051 | **-2.63% (反超 CS)** | 0.990 | 0.9305 |
| Gaussian | 20 | 0.00 | **Guarded_Rec** | 3.1042 | **22.40%** | **1.000** | **0.9665** |
| Gaussian | 20 | 0.60 | **LedoitWolf** | 3.1483 | 21.29% | **0.080** | **0.8592 (欠覆盖)** |
| Gaussian | 20 | 0.60 | **Guarded_Rec** | 3.7431 | **6.42%** | **0.995** | **0.9223** |
| Gaussian | 30 | 0.00 | **Guarded_Rec** | 3.0008 | **24.98%** | **1.000** | **0.9563** |
| Gaussian | 30 | 0.60 | **LedoitWolf** | 3.2385 | 19.04% | **0.120** | **0.8755 (欠覆盖)** |
| Gaussian | 30 | 0.60 | **Guarded_Rec** | 3.6993 | **7.52%** | **0.995** | **0.9217** |
| Heavy-tail $t_3$ | 20 | 0.00 | **Guarded_Rec** | 3.5251 | **11.87%** | **1.000** | **0.9762** |
| Heavy-tail $t_3$ | 20 | 0.60 | **LedoitWolf** | 2.8452 | 28.87% | **0.005** | **0.8978 (欠覆盖)** |
| Heavy-tail $t_3$ | 20 | 0.60 | **Guarded_Rec** | 3.8169 | **4.58%** | **0.970** | **0.9427** |

## 3. 核心科学发现（含关键证伪结论）

1. **证伪“直接采用 Ledoit–Wolf 收缩即可安全替代 Cauchy–Schwarz”的假设**：
   Ledoit & Wolf（2004）默认向缩放单位阵 $\mu I_K$ 收缩，其数学本质是将非对角正相关项 $2\sum_{i<j} w_i w_j \sigma_i \sigma_j \hat{\rho}_{ij}$ 向 **0** 压缩。当跨模块共享证据引发中高正相关（$\rho \in \{0.60, 0.85\}$）时，Ledoit-Wolf 的均方误差虽低，但其联合标准差估计**系统性向下偏倚**：在 Gaussian $N=10, \rho=0.85$ 下 $P(\hat{\sigma}_{\mathrm{LW}} \ge \sigma_{\mathrm{true}}) = 0.000$，经验 90% 覆盖率在 $N=10, \rho=0.60$ 跌至 **83.47%**，即便 $N=30, \rho=0.60$ 仍仅 **87.55%**（未达 90%）。
2. **确立安全收窄的精确有限样本条件**：
   - 当 $N < 15$ 或样本最大超额峰度 $> 2.5$（重尾信号）时，**强制回退至 Contract $\Phi$ v2 保守 Cauchy–Schwarz 上界**；
   - 当 $N \ge 15$ 且通过峰度守卫时，采用 **Bonferroni Fisher-$z$ 上置信界并截断于 Cauchy–Schwarz 上界**（`min(std_fz, std_cs)`），在全部 32 组 $(N, \rho, \text{分布})$ 组合中实现 **100% 满足 $\ge 90.8\%$ 经验预测覆盖率**（最高 99.4%），并在低相关下安全缩减区间宽度 **22.4%–25.0%**（$\rho=0$）、中相关下缩减 **6.4%–7.5%**（$\rho=0.6$）。
3. **Bootstrap 上界的边界修正**：
   非参数 Bootstrap 上界在 $N=10, \rho=0.85$ 处因 $\sqrt{N/(N-1)}$ 膨胀出现 `-2.63%`（反超 Cauchy–Schwarz 上界），证明任何经验上置信界在工程实现中均必须硬性施加 $\min(\cdot, \sigma_{\mathrm{CS}})$ 截断。
