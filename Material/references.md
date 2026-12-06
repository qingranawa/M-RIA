# 文献与研究依据

日期：2026-11-30。继承 v0.1 的文献目录，针对 R03 补充核心论点的原文位置与适用条件。本轮为针对性文献研究，未进行系统综述的全库筛选、双人评价或荟萃分析。

## 1. 核心依据

| 编号 | 文献 | 已核对位置及范围 | 论点与适用边界 |
|---|---|---|---|
| L01 | Liesiö, J., Kee, T., & Malo, P. (2024). Modeling project interactions in multiattribute portfolio decision analysis: Axiomatic foundations and practical implications. EJOR 316(3), 988–1000. [DOI](https://doi.org/10.1016/j.ejor.2024.02.015) · [机构存档](https://research.aalto.fi/en/publications/modeling-project-interactions-in-multiattribute-portfolio-decisio/) | 原文 §3，pp. 991–992，式9–13，假设1–3、定理1及证明概要。机构存档核对出版信息 | 效用模型采用标准期望效用公理及特定偏好限制。尤其假设2要求存在优于空组合基准的单项目结果。JIRI 不继承这些假设，支持活动也未必有独立价值。该文说明需要论证交互模型的偏好基础 |
| L02 | UK Department for Communities and Local Government (2009). Multi-criteria analysis: a manual. [官方 PDF](https://www.gov.uk/government/uploads/system/uploads/attachment_data/file/7612/1132618.pdf) | 第5章 §5.4.4.4，pp.36–37；§5.6，pp.44–45 | 加权聚合需要检验偏好独立性、尺度和重复计量。相互独立的偏好是重要条件，不能仅据相关性或评分量程证明适用性 |
| L03 | Government Analysis Function (2024). An Introductory Guide to Multi-Criteria Decision Analysis (MCDA). [官方指南](https://analysisfunction.civilservice.gov.uk/policy-store/an-introductory-guide-to-mcda/) | Value model、Mutual Preferential Independence、Assessing weights / Swing weighting | 综合价值的区间尺度及权重应联系明确的绩效范围。固定配置是差分的必要管理条件，但并不证明尺度具备区间测量效度 |
| L04 | Grabisch, M., & Roubens, M. (1999). An axiomatic approach to the concept of interaction among players in cooperative games. International Journal of Game Theory 28, 547–565. [DOI](https://doi.org/10.1007/s001820050125) · [作者公开稿](https://www.researchgate.net/publication/24058687_An_Axiomatic_Approach_to_the_Concept_of_Interaction_among_Players_in_Cooperative_Games) | 作者公开修订稿 1998-10-08，§1 pp.1–3、§2.1 p.3 | 局部二阶差分是交互分析的基础；文中博弈函数定义于全部子集并规定空集为零。JR01 只研究可比方案的局部差分，不采用全域分摊公理 |
| L05 | Rothery, C., 等 (2020). Value of Information Analytical Methods: Report 2 of the ISPOR Value of Information Analysis Emerging Good Practices Task Force. Value in Health. [DOI](https://doi.org/10.1016/j.jval.2020.01.004) · [原文](https://www.valueinhealthjournal.com/article/S1098-3015%2820%2930036-X/fulltext) | 样本信息价值部分，式8及其后的期望效用说明；期刊与 ISPOR 出版信息 | 信息价值取决于决策集合、后果效用及信息的概率模型。数学论证§7 的非负性另行推导。K02/N02 可借鉴信息与决定的关系，不能将 IRI 解释为期望效用 |
| L06 | OECD (2008). Handbook on Constructing Composite Indicators: Methodology and User Guide. [DOI](https://doi.org/10.1787/9789264043466-en) · [官方 PDF](https://www.oecd.org/content/dam/oecd/en/publications/reports/2008/08/handbook-on-constructing-composite-indicators-methodology-and-user-guide_g1gh9301/9789264043466-en.pdf) | 第6步 Weighting and aggregation，印刷 pp.31–32，补偿性讨论；p.30 归一化表 | 线性聚合允许指标补偿，权重解释涉及权衡。联合合规门槛与指数分开，并在 JR03 比较不同聚合方法 |
| L07 | OECD (2020). Regulatory Impact Assessment. OECD Best Practice Principles for Regulatory Policy. [DOI](https://doi.org/10.1787/7a9638cb-en) · [原则正文](https://www.oecd.org/en/publications/regulatory-impact-assessment_7a9638cb-en/full-report/component-5.html) | Best practice principles、评估最低组成及比例性 | 决策问题、替代方案、实施及评估深度须明确。为研究流程提供参考，不证明微型组织模型有效 |
| L08 | OECD (2020). A closer look at proportionality and threshold tests for RIA. [官方 PDF](https://www.oecd.org/content/dam/oecd/en/publications/support-materials/2020/02/regulatory-impact-assessment_0bf78a03/Proportionality-and-threshhold-tests-RIA.pdf) | p.5 建议1–8，p.15–16 Suggestions for proportionality in RIA | 在早期明确问题及替代方案，按影响及组织能力安排研究资源。共同研究规模与审查成本需相称 |

核心判断分别有可定位的原始论文正文、作者稿或正式方法指南支持。L01 与 L02 的 PDF 页面图像请求失败，依据可获取的正文文本复核。L06 归一化表及 L08 p.5 已通过页面图像核对。L05 的 PubMed/PMC 直接访问部分受验证码限制，使用期刊正文检索结果及 ISPOR 官方出版说明。未宣称全部来源逐页阅读全文。所有引申至 M-RIA 的结论均为本提案研究判断。

## 2. 继承文献及补充线索

以下为 v0.1 目录中继续保留的背景文献。本次未取得或未全面复核全文，不单独承担 v0.2 的关键命题推导。后续采用其具体算法时须复核原文。

- Keeney, R. L., & Raiffa, H. (1976; Cambridge reissue 1993). Decisions with Multiple Objectives: Preferences and Value Tradeoffs. [Cambridge](https://www.cambridge.org/core/books/decisions-with-multiple-objectives/DEF338459C327778C3F8C4C4A682032F)。本版关于尺度及加法条件使用 L02、L03 的可定位方法说明，不声称已证明其全部公理。
- Stummer, C., & Heidenberger, K. (2003). Interactive R&D portfolio analysis with project interdependencies and time profiles of multiple objectives. [DOI](https://doi.org/10.1109/TEM.2003.810819)。
- Liesiö, J., Salo, A., Keisler, J. M., & Morton, A. (2021). Portfolio decision analysis: Recent developments and future prospects. [DOI](https://doi.org/10.1016/j.ejor.2020.12.015)。
- Milgrom, P., & Roberts, J. (1990). The Economics of Modern Manufacturing: Technology, Strategy, and Organization. [作者存档](https://web.stanford.edu/~milgrom/publishedarticles/The%20Economics%20of%20Modern%20Manufacturing.pdf)。本版局部差分的符号及界通过直接代数推导。
- Grabisch, M. (1996). The application of fuzzy integrals in multicriteria decision making. [DOI](https://doi.org/10.1016/0377-2217(95)00176-X)。
- Howard, R. A. (1966). Information Value Theory. [DOI](https://doi.org/10.1109/TSSC.1966.300074)。本版信息价值条件使用 L05 及独立推导。
- Liesiö, J., Mild, P., & Salo, A. (2008). Robust portfolio modeling with incomplete cost information and project interdependencies. [DOI](https://doi.org/10.1016/j.ejor.2007.06.049)。
- Shapley, L. S. (1953). A Value for n-Person Games. [DOI](https://doi.org/10.1515/9781400881970-018)。

## 3. 本轮检索记录

- Liesiö Kee Malo 2024 modeling project interactions multiattribute portfolio decision analysis axiomatic foundations pdf theorem 1
- Grabisch Roubens axiomatic approach concept interaction among players cooperative games 1999 pdf finite difference
- multiattribute value theory additive value preferential independence interval scale UK multi criteria analysis manual swing weights pdf
- value of information decision analysis expected value sample information decision alternatives open access tutorial formula
- OECD regulatory impact assessment proportionality threshold tests RIA 2020 alternatives resources
- OECD handbook constructing composite indicators 2008 compensability weights aggregation chapter
- ISPOR value of information analytical methods report 2 2020 authors DOI expected value sample information

纳入标准为相关理论命题明确、出版来源可核验、能够获取关键正文或正式方法说明。摘要不足以支持关键模型前提时保留为背景线索。未记录全部搜索命中数，不作全面性声明。

## 4. 仓库依据

基线 `d93a84873b0b404760439ebeefefe08d593ec0ce`：RP-001 Rev.3 §2–8，RP-002 v0.2 §1–7，RP-003 v0.2 §2–5，RP-004 v0.3 §3–7，RP-006 v0.2 联合审议表，docs/model.md、docs/governance.md、docs/strategy.md、docs/research-directions.md、reviews/STATUS.md。前一版已读取相关章节。本轮重新核对远程基线及历史文件一致性，未逐页重读全部历史提案和审议归档。
