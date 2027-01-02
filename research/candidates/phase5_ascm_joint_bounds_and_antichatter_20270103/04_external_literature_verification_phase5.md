# 04. Phase 5 外部学术文献 DOI 实时核验索引（13 篇，Crossref REST API）

> **核验说明**：全部 13 篇外部核心与挑战性学术文献均于 **2027-01-03（UTC+8）** 通过 Crossref REST API（`https://api.crossref.org/works/<doi>`）实时返回 HTTP 200 并核验标题、作者、年份与期刊，零伪造 DOI。结构化元数据见 `04_external_literature_verification_phase5.json`。

| 编号 | DOI | 年份 | 作者 | 标题 | 期刊 | 在 Phase 5 中的科学角色（支持 / 挑战） |
| :--- | :--- | ---: | :--- | :--- | :--- | :--- |
| P5-REF-01 | `10.1080/01621459.2021.1929245` | 2021 | Ben-Michael, E.; Feller, A.; Rothstein, J. | The Augmented Synthetic Control Method | Journal of the American Statistical Association | 核心：Ridge-ASCM 凸包外推与负权重偏差校正 |
| P5-REF-02 | `10.1080/01621459.2021.1920957` | 2021 | Chernozhukov, V.; Wüthrich, K.; Zhu, Y. | An Exact and Robust Conformal Inference Method for Counterfactual and Synthetic Controls | Journal of the American Statistical Association | 核心：时间维循环移动块保形推断（突破 J<19 下界） |
| P5-REF-03 | `10.3982/QE1596` | 2021 | Ferman, B.; Pinto, C. | Synthetic controls with imperfect pretreatment fit | Quantitative Economics | 挑战：干预前拟合不完美时 SC 的偏差与渐近失效 |
| P5-REF-04 | `10.1214/23-STS894` | 2023 | Ramdas, A.; Grünwald, P.; Vovk, V.; Shafer, G. | Game-Theoretic Statistics and Safe Anytime-Valid Inference | Statistical Science | 核心：随时有效安全推断（SAVI）与 E-过程理论 |
| P5-REF-05 | `10.1093/jrsssb/qkae011` | 2024 | Grünwald, P.; de Heide, R.; Koolen, W. | Safe testing | Journal of the Royal Statistical Society Series B: Statistical Methodology | 核心：安全检验（Safe Testing）与 Ville 不等式门禁 |
| P5-REF-06 | `10.1214/20-AOS1991` | 2021 | Howard, S.; Ramdas, A.; McAuliffe, J.; Sekhon, J. | Time-uniform, nonparametric, nonasymptotic confidence sequences | The Annals of Statistics | 核心：时间一致非参数置信序列 |
| P5-REF-07 | `10.1080/01621459.2021.1979561` | 2021 | Cattaneo, M.; Feng, Y.; Titiunik, R. | Prediction Intervals for Synthetic Control Methods | Journal of the American Statistical Association | 挑战：合成控制有限样本预测区间不确定性边界 |
| P5-REF-08 | `10.1257/jel.20191450` | 2021 | Abadie, A. | Using Synthetic Controls: Feasibility, Data Requirements, and Methodological Aspects | Journal of Economic Literature | 基准：合成控制可行性、数据要求与凸包局限综述 |
| P5-REF-09 | `10.1093/biomet/41.1-2.100` | 1954 | PAGE, E. | CONTINUOUS INSPECTION SCHEMES | Biometrika | 基准：经典 CUSUM 连续检验理论 |
| P5-REF-10 | `10.1257/aer.20190159` | 2021 | Arkhangelsky, D.; Athey, S.; Hirshberg, D.; Imbens, G.; Wager, S. | Synthetic Difference-in-Differences | American Economic Review | 核心：SDID 双向固定效应与截距抗水平偏移 |
| P5-REF-11 | `10.1214/aoms/1177703732` | 1964 | Huber, P. | Robust Estimation of a Location Parameter | The Annals of Mathematical Statistics | 挑战：重尾误差下 M-估计与二阶损失失效依据 |
| P5-REF-12 | `10.1080/01621459.1972.10481224` | 1972 | Winkler, R. | A Decision-Theoretic Approach to Interval Estimation | Journal of the American Statistical Association | 核心：严格恰当 Winkler 区间评分规则 |
| P5-REF-13 | `10.1080/01621459.1994.10476870` | 1994 | Politis, D.; Romano, J. | The Stationary Bootstrap | Journal of the American Statistical Association | 参考：平稳块 Bootstrap 时间相关重采样基础 |
