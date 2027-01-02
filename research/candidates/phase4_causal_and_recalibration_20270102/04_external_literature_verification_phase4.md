# 04. Phase 4 外部核心与挑战性学术文献独立核验报告

> **核验说明**：以下 **16 篇** 文献均于 2027-01-02 通过 Crossref 官方 REST API（`https://api.crossref.org/works/<doi>`）逐条完成 HTTP 200 元数据核验，结构化机器索引见同目录 `04_external_literature_verification_phase4.json`。本核验主动纳入了直接挑战合成控制、收缩协方差与参数推断有效性的对抗性文献（Ferman & Pinto 2021；Young 2019；Arkhangelsky et al. 2021；Ben-Michael et al. 2021）。

| 编号 | 作者与年份 | 题名与期刊 | 核验 DOI | 对 M-RIA Phase 4 的核心作用 / 挑战 |
|---|---|---|---|---|
| 1 | Abadie (2021) | *Using Synthetic Controls: Feasibility, Data Requirements, and Methodological Aspects*, JEL | `10.1257/jel.20191450` | 确立小样本合成控制可行性、凸包与安慰剂检验规范 |
| 2 | Abadie, Diamond & Hainmueller (2010) | *Synthetic Control Methods for Comparative Case Studies*, JASA | `10.1198/jasa.2009.ap08746` | 空间安慰剂 RMSPE 比值随机化检验原始文献 |
| 3 | Young (2019) | *Channeling Fisher: Randomization Tests...*, QJE | `10.1093/qje/qjy029` | 精确 Fisher 置换检验并挑战小样本渐近显著性 |
| 4 | **Ferman & Pinto (2021)** | *Synthetic controls with imperfect pretreatment fit*, Quantitative Economics | `10.3982/qe1596` | **直接挑战 SC**：证明事前拟合不完美/凸包失效时 SC 存在持续偏差（`exp01` 复现） |
| 5 | **Arkhangelsky et al. (2021)** | *Synthetic Difference-in-Differences*, AER | `10.1257/aer.20190159` | **竞争替代范式**：带截距平移与时间权重的 SDID（建议 Phase 5 纳入对照） |
| 6 | **Ben-Michael, Feller & Rothstein (2021)** | *The Augmented Synthetic Control Method*, JASA | `10.1080/01621459.2021.1929245` | **竞争替代范式**：岭回归增广 SC，用于缓解凸包外推偏差（建议 Phase 5 纳入） |
| 7 | Firpo & Possebom (2018) | *Synthetic Control Method: Inference, Sensitivity Analysis and Confidence Sets*, JCI | `10.1515/jci-2016-0026` | 合成控制置换置信集与敏感性分析 |
| 8 | Rosenbaum (2002) | *Observational Studies*, Springer | `10.1007/978-1-4757-3692-2` | 隐藏混杂优势比 $\Gamma$ 敏感性界限 |
| 9 | **Ledoit & Wolf (2004)** | *A well-conditioned estimator for large-dimensional covariance matrices*, JMA | `10.1016/s0047-259x(03)00096-4` | **经 `exp02` 批判性检验**：向 $\mu I$ 收缩在 $\rho \ge 0.6$ 下系统性欠覆盖 |
| 10 | Fisher (1915) | *Frequency Distribution of the Values of the Correlation Coefficient...*, Biometrika | `10.1093/biomet/10.4.507` | Fisher-$z$ 方差稳定相关置信界基础 |
| 11 | Efron & Tibshirani (1994) | *An Introduction to the Bootstrap*, CRC | `10.1201/9780429246593` | 有限样本非参数 Bootstrap 置信域 |
| 12 | Gneiting & Raftery (2007) | *Strictly Proper Scoring Rules, Prediction, and Estimation*, JASA | `10.1198/016214506000001437` | 严格恰当概率与区间评分理论基石 |
| 13 | Brier (1950) | *Verification of Forecasts Expressed in Terms of Probability*, MWR | `10.1175/1520-0493(1950)078<0001:vofeit>2.0.co;2` | Brier 概率评分原始定义 |
| 14 | Winkler (1972) | *A Decision-Theoretic Approach to Interval Estimation*, JASA | `10.1080/01621459.1972.10481224` | Winkler 区间评分原始定义 |
| 15 | Page (1954) | *Continuous Inspection Schemes*, Biometrika | `10.1093/biomet/41.1-2.100` | CUSUM 序贯变点检测原始方案 |
| 16 | Hinkley (1971) | *Inference about the change-point from cumulative sum tests*, Biometrika | `10.1093/biomet/58.3.509` | Page–Hinkley 累积和变点统计推断 |
