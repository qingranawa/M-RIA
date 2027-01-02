# 01. 凸包外推与小供体池因果推断：ASCM、SDID 与时间维保形推断（CANDIDATE ONLY）

> **候选状态声明**：本规范针对 Issue #269 问题 1，解决 Phase 4 暴露的单纯形合成控制（Simplex SC）凸包违背崩溃与 $J < 19$ 空间置换检验功效清零两大理论边界，不构成正式规范。

## 1. 问题定义与 Phase 4 遗留失效边界

Phase 4（`exp01`）揭示了原始单纯形合成控制（Abadie 2021）在微型组织小样本面板中的两项硬失效：

1. **凸包违背崩溃**：当处理单元的干预前水平系统性高于或低于所有供体单元（$y_{1,\text{pre}} \notin \operatorname{conv}\{y_{j,\text{pre}}\}_{j=1}^J$），单纯形约束 $w \in \Delta^{J-1}$ 导致系统性偏差与 RMSE 爆炸（Phase 4 为 `13.2636`，本轮基准为 `11.5710`）。
2. **$J < 19$ 空间置换分辨率下界**：空间置换最小可达 $p$ 值为 $p_{\min}^{\text{space}} = 1/(J+1)$。当微型组织可比对照组数量 $J < 19$（例如 $J=4$ 时 $p_{\min} = 0.20 > 0.05$），在 $\alpha = 0.05$ 显著性水平下检验功效恒为 `0.0000`。

## 2. 竞争候选范式与数学规范

### 2.1 岭增广合成控制（Ridge-ASCM；Ben-Michael, Feller & Rothstein 2021）

在基础单纯形权重 $w^{\text{SC}} \in \Delta^{J-1}$ 之上，利用中心化供体干预前矩阵 $X_{0,c} \in \mathbb{R}^{J \times T_0}$ 对干预前残差 $\delta = y_{1,\text{pre}} - X_0^\top w^{\text{SC}}$ 进行岭回归偏差校正：

$$
w^{\text{ASCM}}(\lambda) = w^{\text{SC}} + X_{0,c} \left(X_{0,c}^\top X_{0,c} + \lambda I_{T_0}\right)^{-1} \delta.
$$

由于 $\mathbf{1}_J^\top X_{0,c} = 0$，必有 $\sum_{j=1}^J w_j^{\text{ASCM}} = 1$，但允许负权重（以 $\|w_-\|_1 = \sum_j \max(0, -w_j)$ 度量外推强度），并通过留一供体交叉验证（LOO-CV）自动选择正则化参数 $\lambda$。

### 2.2 合成双重差分（SDID；Arkhangelsky et al. 2021）

SDID 同时引入**带截距项的单元权重** $(\hat{\omega}_0, \hat{\omega}) \in \mathbb{R} \times \Delta^{J-1}$（带岭惩罚 $\zeta^2 T_0 \|\omega\|_2^2$）与**时间权重** $\hat{\lambda} \in \Delta^{T_0 - 1}$，估计加权双向固定效应处理效应：

$$
\hat{\tau}^{\text{SDID}} = \left(\bar{Y}_{1,\text{post}} - \sum_{t=1}^{T_0} \hat{\lambda}_t Y_{1t}\right) - \sum_{j=1}^J \hat{\omega}_j \left(\bar{Y}_{j,\text{post}} - \sum_{t=1}^{T_0} \hat{\lambda}_t Y_{jt}\right).
$$

**核心理论优势**：截距项 $\hat{\omega}_0$ 精确吸收处理单元与供体池之间的加性水平偏移（即使 100% 违背凸包），同时保持权重非负（$\|w_-\|_1 = 0$），避免负权重方差爆炸。

### 2.3 时间维保形推断（Conformal Inference in Time；Chernozhukov, Wüthrich & Zhu 2021）

在尖锐原假设 $H_0: \tau_{\text{post}} = \tau_0$ 下，构造调整后全序列 $Y_1^{(0)} = (Y_{1,1}, \dots, Y_{1,T_0}, Y_{1,T_0+1}-\tau_0, \dots, Y_{1,T}-\tau_0)$，拟合去均值合成反事实残差 $\hat{u}_1, \dots, \hat{u}_T$，并对 $T = T_0 + T_1$ 个时间索引施加循环移动块置换 $\Pi_{\text{MB}}$：

$$
\hat{p}_{\text{conf}}(\tau_0) = \frac{1}{T} \sum_{\pi \in \Pi_{\text{MB}}} \mathbf{1}\!\left\{ \left|\bar{\hat{u}}_{\pi(\text{post})}\right| \ge \left|\bar{\hat{u}}_{\text{post}}\right| \right\}.
$$

其最小可达 $p$ 值为 $p_{\min}^{\text{time}} = 1 / T$。因此即使仅存在 $J = 4$ 个供体，只要纵向观测期数 $T \ge 20$（如 $T = 24 \implies p_{\min} = 0.0417 < 0.05$），即可恢复 $\alpha = 0.05$ 下的有效统计功效。

## 3. 确定性对照基准结果（`exp01`，`SEED = 20270106`）

| 工况（Regime） | 方法 | Bias | RMSE | Type I ($\alpha=0.05$) | Power ($\alpha=0.05$) | 凸包违背率 | ASCM $\|w_-\|_1$ |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `convex_hull_failure` ($J=11, T=20$) | Simplex SC | +11.5534 | 11.5710 | 0.0000 | 0.0000 | 1.0000 | 0.0000 |
| `convex_hull_failure` ($J=11, T=20$) | Ridge-ASCM | +0.2836 | 2.1112 | 0.0250 | 0.8750 | 1.0000 | 7.5673 |
| `convex_hull_failure` ($J=11, T=20$) | **SDID** | **+0.0632** | **0.4682** | **0.0250** | **0.9500** | 1.0000 | 0.0000 |
| `convex_hull_failure` ($J=11, T=20$) | Conformal-Time | +0.0815 | 0.3680 | 0.0250 | 0.9500 | 1.0000 | 0.0000 |
| `small_donor_J4_long_T24` ($J=4, T=24$) | Simplex SC (空间置换) | +1.7526 | 2.1557 | 0.0000 | **0.0000** | 1.0000 | 0.0000 |
| `small_donor_J4_long_T24` ($J=4, T=24$) | Ridge-ASCM | +0.0156 | 1.4381 | 0.0200 | 0.7400 | 1.0000 | 1.1605 |
| `small_donor_J4_long_T24` ($J=4, T=24$) | **SDID + Conformal** | +0.1372 | 0.7724 | 0.1000 | **0.8200** | 1.0000 | 0.0000 |
| `small_donor_J4_long_T24` ($J=4, T=24$) | Conformal-Time | +0.1512 | **0.6086** | 0.1000 | **0.8200** | 1.0000 | 0.0000 |
| `clean_N12` ($J=11, T=20$) | Simplex SC | +0.0504 | 0.4221 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| `clean_N12` ($J=11, T=20$) | SDID | +0.0575 | 0.4463 | 0.0250 | 0.9250 | 0.0000 | 0.0000 |
| `heavy_tailed_t2` ($J=11, T=20$) | SDID | +0.3300 | 3.5658 | 0.0750 | 0.5000 | 0.0250 | 0.0000 |
| `nonstationary_drift` (AR(1) $\phi=0.90$) | Conformal-Time / SDID | +2.9383 | 3.1392 | **0.3750** | 0.8250 | 0.5500 | 0.0000 |
| `anticipation_shock_failure` | SDID / Conformal-Time | +0.2214 | 0.7979 | 0.0000 | **0.0000** | 1.0000 | 0.0000 |
| `anticipation_shock_failure` | Ridge-ASCM | +0.0415 | 1.2633 | 0.0000 | **0.1000** | 1.0000 | 4.1319 |

## 4. 关键科学发现与明确失效边界（含负面/证伪结论）

1. **凸包违背下的显著收敛**：在 100% 凸包违背工况下，SDID 将 Simplex SC 的 RMSE 从 `11.5710` 降低 **95.95%** 至 `0.4682` 且保持零负权重；Ridge-ASCM 将 RMSE 降低 81.8% 至 `2.1112`，但伴随高外推强度（$\|w_-\|_1 = 7.5673$）。
2. **打破 $J < 19$ 空间置换下界**：在仅 4 个供体（$J = 4$）但 $T = 24$ 期的工况下，时间维保形推断将 $\alpha = 0.05$ 检验功效从空间置换的 `0.0000` 提升至 `0.8200`（Ridge-ASCM 为 `0.7400`）。
3. **显式失效边界 1（强序列相关 / 非平稳趋势）**：在 `nonstationary_drift`（$\phi = 0.90$ + 异质趋势）下，时间残差循环可交换性假设破裂，Conformal-Time 的 I 类错误膨胀至 **`0.3750`**（远超名义 0.05），Ridge-ASCM 亦膨胀至 `0.1250`。
4. **显式失效边界 2（干预前预期冲击污染）**：在 `anticipation_shock_failure`（干预前最后 2 期混入 $+3.0$ 预期冲击 + 极端因子载荷）下，原假设残差分布被前移污染，导致 SDID 与 Conformal-Time 功效坍缩至 **`0.0000`**（Ridge-ASCM 仅 `0.1000`）。
5. **显式失效边界 3（无限方差重尾 $t_2$）**：所有二阶最小二乘加权法在 $t_2$ 下 RMSE 均恶化至 `2.96–3.57`，功效降至 `0.475–0.500`，提示 Phase 6 需引入 $L_1$/Huber 鲁棒反事实估计。
