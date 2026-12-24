# RICM-1 文献证据与比较设计依据

| 项目 | 说明 |
| --- | --- |
| 批次 | RICM1-LITERATURE-001，第一阶段文献工作稿 |
| 输入基线 | 实际启动登记关联提交 `4629513f1adb53bc8565f57e92317713d95bca2d`；历史冻结快照 `b0a6226df168b782d35c174708a57e9255de2c92` |
| 项目依据 | [R-RICM-001 v0.1 原提案](../proposals/R-RICM-001/v0.1/proposal.md) · [历史基线考据](../proposals/R-RICM-001/v0.1/baseline-audit.md) |
| 版本说明 | 2026-12-24 定向检索与证据提取；本文供构念字典、锚点及候选方法比较协议引用 |

## 研究问题

1. 在同一规则版本、组织、比较场景和观察窗下，哪些信息足以分别描述六个影响构念？哪些变化只是同一后果被多次记录？
2. 当材料不足以支持单点等级时，如何同时报告证据约束和审查建议，而不把审查建议当成事实结论？
3. 哪些候选方法适合进入以后获准的比较？如何分别识别锚点不清、评审不一致、共享证据误差和真实效度不足？

## 方法

### 检索与纳入

从原提案三项来源（O01–O03）及既有预研核对的十项一手来源（A01–A10）复核起步。既有统计补引（V01–V02）只用于解释一致性统计。针对锚点内容、构念区分和测量误差来源三个剩余缺口，先用题名、摘要或开头初筛，再登记三项补充提取对象（N01–N03）；补充登记时间为 2026-12-24 14:53:34 UTC，登记摘要 SHA-256 为 `cb809e4d443d279f429acf5792dbbfebb98fd74c5b2ae56b51388e9ba760bec6`。筛选不计为证据入列；补项使用下表列出的实际阅读范围。

复跑时先按来源 ID 的 DOI、报告号、正式机构及章节定位，再用下列英文检索词组补查；法域和领域词用来筛选来源，不用于限定 RICM 的适用范围。

| 检索主题 | 用于定位或复查的词组 |
| --- | --- |
| 监管影响评估、分群与反事实 | `OECD Regulatory Impact Assessment proportionality`；`European Commission Better Regulation Toolbox December 2025 Tool 18 identification impacts`；`EPA economic analysis guidelines 2024 baseline`；`Canada Policy on Cost-Benefit Analysis 7.6 distributional analysis`；`RPC opinions and ratings explained` |
| 序数、分级方法与证据边界 | `Stevens 1946 ordinal scales`；`Corrente Greco Slowinski ELECTRE Tri hierarchical postprint`；`Manski 1990 nonparametric bounds treatment effects`；`HM Treasury multicriteria decision analysis swing weighting` |
| 评审一致性、内容与区分效度 | `Cohen 1968 weighted kappa`；`Feinstein Cicchetti high agreement low kappa`；`Kane validating interpretations uses test scores`；`Terwee 2018 COSMIN Delphi content validity relevance comprehensiveness comprehensibility`；`Campbell Fiske 1959 convergent discriminant validation` |
| 误差、敏感性和分组留出 | `NIST TN 1297 classification components uncertainty type B`；`Saltelli 2019 sensitivity analysis one at a time`；`Roberts 2017 cross validation hierarchical variables block`；`Harrington Morgenstern Nelson 2000 regulatory cost estimates 28 rules` |

**纳入**：项目原提案来源、正式机构原文、期刊原件、作者稿或可信机构保存的原文，且能定位至少一项与第一阶段有关的主张。对正文不可读而有出版社摘要的来源，只提取摘要能支撑的命题，并标明未核对部分。**排除**：二手转述、无法核实出处或版本的记录、仅有关键词相关而不能支撑问题的材料、同篇的重复转载、需获取非公开数据的材料，以及与期刊版样本口径不符的旧版数字。检索为定向取证，检索排名会变；不报告不可复核的命中数或覆盖率，不把这些结果称作系统综述。

**记录方式**：每项区分「资料在其原用途下支持什么」与「本项目据此拟做什么」。指导文件说明程序惯例，方法论文说明逻辑或统计性质，经验论文只能说明其原样本。正文、作者稿与摘要分开记录；下表全部为意译或本文分析，仅链接原件。

## 结果

### 来源、阅读范围与可用主张

| ID | 一手来源、版本与实际阅读范围 | 支持的用途；不能据此确认的事项 |
| --- | --- | --- |
| O01 | OECD（2020），[Regulatory Impact Assessment](https://www.oecd.org/en/publications/regulatory-impact-assessment_7a9638cb-en.html)，官方正文的执行摘要与最佳实践建议 | 把预期影响、备选方案、证据获取和事后检查纳入相称的分析程序；没有本项目四级刻度，也没有证明审查深度能预测风险。 |
| O02 | European Commission（2025-12），[Better Regulation Toolbox](https://commission.europa.eu/document/download/9c8d2189-8abd-4f29-84e9-abc843cc68e0_en?filename=BR%20toolbox%20-%20December%202025.pdf)，官方 PDF，工具 12、18 的相称性、受影响群体与影响类别段落 | 区分分析投入与规制本身的相称性，先列直接、间接及分群影响，再判断其重要程度；不将欧盟职责、范围或门槛作为本项目规则。 |
| O03 | HM Treasury，[Use of multi-criteria decision analysis in options appraisal of economic cases](https://www.gov.uk/government/publications/green-book-supplementary-guidance-use-of-multi-criteria-decision-analysis/use-of-multi-criteria-decision-analysis-in-options-appraisal-of-economic-cases)，官方说明：用途、适用情形、摆动赋权及结果敏感性 | 正式量化需说明准则跨度、作何权衡、对假设如何敏感；备选方案排序和划分影响等级不是同一个测量任务。 |
| A01 | U.S. EPA（2024），[Guidelines for Preparing Economic Analyses，3rd ed.，EPA-240-R-24-001](https://nepis.epa.gov/Exe/ZyPURL.cgi?Dockey=P101CYXL.TXT)，官方正文 §1.1、§5.2 | 反事实是同一时期不采纳拟议规制会怎样，不必等同于历史上的上一份快照；可以拆分影响大小和分布，不能直接引用指南估出本项目成本或因果效应。 |
| A02 | Treasury Board of Canada（2018 政策文本），[Policy on Cost-Benefit Analysis](https://www.canada.ca/en/government/system/laws/developing-improving-federal-regulations/requirements-developing-managing-reviewing-regulations/policy-cost-benefit-analysis.html)，官方正文 §§3、5、6.1、7.6 | 对照基准只计变化部分，给出成本承担者与分群分布；作为比较材料，不把加拿大的法域、金额或分流规定移植进来。 |
| A03 | UK Regulatory Policy Committee（2025），[RPC opinions and ratings explained](https://www.gov.uk/government/publications/rpc-opinion-template-explanation/rpc-opinions-and-ratings-explained)，官方正文总览、选项及影响评估/事后复核和评级段 | 监管评估的证据质量可以单独审查，不等于政策优劣或影响程度；支持把证据评价和程序建议分列。 |
| A04 | Stevens（1946），[DOI: 10.1126/science.103.2684.677](https://doi.org/10.1126/science.103.2684.677)，[期刊原件](https://faculty.ucmerced.edu/jvevea/classes/290_21/readings/week%208/Stevens%201946.pdf#page=2)，表 1 与 ordinal 段 | 保序重编码保留序位、不保留等距或比例；支持检查结果是否依赖任意编号，不等于所有序数统计均不可使用。 |
| A05 | Corrente、Greco、Słowiński（2016），[DOI: 10.1016/j.ejor.2015.12.053](https://doi.org/10.1016/j.ejor.2015.12.053)，[作者稿](https://pure.port.ac.uk/ws/portalfiles/portal/5001301/GRECO_Multiple_Criteria_Hierarchy_Process_for_ELECTRE_Tri_methods_Postprint.pdf) §2、§4.5 | 参考剖面、支持/反对及否决为非补偿分类提供比较对象；交互作用和冗余需明确处理。该文没有给出本项目采用否决的根据、阈值或权重。 |
| A06 | Kane（2013），[Validating the Interpretations and Uses of Test Scores](https://doi.org/10.1111/jedm.12000)，仅核对出版社摘要，未核对正文论证与例证 | 效度针对具体解释和使用，各推断需要证据；某项指标好用或一致，不能自动证明分级解释或程序使用有效。 |
| A07 | Manski（1990），[Nonparametric Bounds on Treatment Effects](https://www.jstor.org/stable/2006592)，[期刊原件扫描](https://ipcid.org/evaluation/outros_temas/Manski%20-%20Nonparametric%20Bounds.pdf#page=1) 引言与 §I | 当观测和假设不能确定一点时，报告可支持的范围及其假设；借鉴的是保留边界，不是把因果推断的界限公式或概率解释移植到序数类别。 |
| A08 | Roberts 等（2017），[DOI: 10.1111/ecog.02881](https://doi.org/10.1111/ecog.02881)，期刊正文摘要及 Box 2 的步骤 2–3 | 分组留出应贴合数据依赖和目标外推范围；随机拆散相近场景容易乐观。组块外推也可能加难，不能把一个组块方案当作通用验证。 |
| A09 | Saltelli 等（2019），[DOI: 10.1016/j.envsoft.2019.01.012](https://doi.org/10.1016/j.envsoft.2019.01.012)，[作者稿](https://nora.nerc.ac.uk/id/eprint/522586/1/N522586JA.pdf) 摘要与 §2 | 单因素排查与考察因素交互的全局敏感性目标不同；联合输入的可辩护性是后者前提，不能为缺乏观测的变量指定任意分布。 |
| A10 | Harrington、Morgenstern、Nelson（2000），[On the Accuracy of Regulatory Cost Estimates](https://onlinelibrary.wiley.com/doi/abs/10.1002/%28SICI%291520-6688%28200021%2919%3A2%3C297%3A%3AAID-PAM7%3E3.0.CO%3B2-X)，期刊版出版社摘要，未核查正文和样本选择细节 | 摘要报告所选 28 条规制的直接成本事前/事后比较，并指出总成本和单位成本的偏差表现不同；支持分记作用量与单位成本，不提供本项目误差率或调整系数。 |
| V01 | Cohen（1968），[Weighted kappa，DOI: 10.1037/h0026256](https://doi.org/10.1037/h0026256)，作者摘要的索引文本与书目；未核对完整推导 | 可按分歧程度给一致性统计不同权重；用于诊断时需预先说明权重，并列原始分歧，不代替接受门槛或效度检查。 |
| V02 | Feinstein、Cicchetti（1990），[High agreement but low kappa: I](https://pubmed.ncbi.nlm.nih.gov/2348207/)，NLM 收录的作者摘要；未核对正文 | 二分类下边际分布可能使原始一致率与 κ 给出不同印象；提醒报告分布、分母与混淆矩阵，不将该结果直接推广成任一序数 κ 的性质。 |
| N01 | Campbell、Fiske（1959），[DOI: 10.1037/h0046016](https://doi.org/10.1037/h0046016)，[期刊原件](https://www.sfu.ca/~palys/Campbell%26Fiske-1959-Convergent%26DivergentValidation.pdf#page=1) pp. 81–83、表 1 | 不同测量途径的收敛与本应不同构念的区分应同时检查；共用名册或分类方法可能制造表面一致，不提供适用于本项目的相关系数阈值。 |
| N02 | Terwee 等（2018），[COSMIN content validity Delphi study，DOI: 10.1007/s11136-018-1829-0](https://doi.org/10.1007/s11136-018-1829-0)，[期刊全文](https://pmc.ncbi.nlm.nih.gov/articles/PMC5891557/) 的方法、结果及内容标准段 | 可借鉴相关性、覆盖、可理解性、回应选项与观察窗的分项检查；这是患者报告结局工具的方法研究，不能声称其医学验证可直接转给规制锚点。 |
| N03 | Taylor、Kuyatt，[NIST TN 1297](https://www.nist.gov/pml/nist-technical-note-1297)（1994 版），官方正文 [§2](https://www.nist.gov/pml/nist-technical-note-1297/nist-tn-1297-2-classification-components-uncertainty) 与 [§4](https://www.nist.gov/pml/nist-technical-note-1297/nist-tn-1297-4-type-b-evaluation-standard-uncertainty) | 对实际测量量记录单位、估计来源和不确定分量的取得方式；不能把非统计来源等同偏差，把信息空缺换算为概率，或赋予等级数值误差条。 |

### 六个构念及可区分的记录规则

初始记录单位沿用原提案：规则版本、组织、受影响组、预登记比较场景和观察窗；另列基准版本及假定执行程度。先处理每组的预期限制、好处、负担及证据缺口，再说明对全规则的含义。群体人数不清时，可描述已知范围与漏查原因，不用全体平均掩去少数群体的严重影响。足以支持法律文本的来源，不一定足以支持实施频率、实际接触或后果恢复。

| 构念 | 候选观察口径、单位和证据 | 区分检查及适用依据 |
| --- | --- | --- |
| 人数与分布 | 去重直接受影响人数、各组分母、比例和覆盖日期分别记；间接群体及重叠身份另列。依据版本化条件和汇总名册，估计须列上下界所需假设。 | 用「人数相同、分布不同」的配对构造说明组内集中；两份转引同一名册不作为独立证据。同一受影响人不得跨组简单求和。O02、A01、A02、N01。 |
| 适用范围 | 组织单元、行为类型、职责链和适用例外；条款的名义覆盖与实际触达分开记，说明直接或间接。用红线和职责/流程图支持。 | 在人数相同、职责拓扑不同时，本维可变，不能因此重复增加人数；同一规定在多个文件出现不是新增适用单元。O02、A01、N01。 |
| 限制强度 | 相对基准列明哪种活动、权限或权益如何受限，证据定位到条文和实际执行路径；另记具体受影响组和严重限制。 | 在范围及人数固定时比较程序摩擦、附条件、实际无法行使的差异，不按文本语气或正当性裁决；群体利益不能抵销另一组严重限制。O02、A03、A04、N02。 |
| 持续时间 | 区分政策有效期、个人暴露时长、重复频次和累积影响，使用原单位并列出观察窗；定期复核不是确定终止。 | 「规则仅实行一天、后果延续」和「长期有效、实际接触少」分开描述；不能借单一制度日期推算恢复性。A01、A02、N03。 |
| 执行成本 | 相同观察窗下，执行方与受影响方分别记录增量人时、货币单位、次数和价格基期；记录计价范围与成本承担转移，不强制货币化。 | 把操作次数/适用量与每次资源分开；可逆性所需恢复成本可交叉引用同一后果，不可在聚合中重复当作独立负担。O02、A01、A02、A10、N03。 |
| 可逆性 | 单列制度能否撤销、影响能否修复、恢复时间和资源及残留状态；从退出、恢复或申诉路径及所需条件取证。 | 「可撤回文本、无法恢复机会」与「自动停止且可完全恢复」须分开。无恢复材料不等于永久不可逆、可恢复也不等于已恢复。A03、A06、A07、N02（均是设计类比，不直接规定恢复等级）。 |

**共用证据与等级表述。** 建议在构念字典保留一个稳定的后果编号；同一后果可以向不同维度提供不同信息，但一次观测不能因转述或多维链接变成多份独立支持。候选锚点分别描述必要证据、准入边界、相邻等级的可辨认反例及观察窗。只有出现支持「影响很低」的证据才考虑 L0。缺证、证据冲突、超范围/不适用分别记录；不把不确定性当作第七维或把缺证当作零。分别记录有正向证据支撑的具体主张（含可定位证据），以及在明确情景、假设和证据约束下仍相容、尚未排除的类别集合；集合可以非连续。因缺证而未排除某级，不等于该级已有正向证据。展示上下界时保留原集合与冲突说明；没有形成可靠约束时标记未决。这不是置信区间，审查加深、补证或缩小范围也不是实证等级。A03、A04、A06、A07、N03。

### 方法比较与以后可检验的预登记项

| 候选方法 | 第一阶段为何保留或暂不采用 | 首要检查 |
| --- | --- | --- |
| 可定位的定性证据＋序数锚点 | 优先细化比较规程：对边界和缺证给可复核的理由，不需要把四级作等距数值；锚点可理解不等于分级有效。A04、A06、N02。 | 对每级锚点做相关性、覆盖、措辞和时间窗检查；用只改变一个构念的成对样例，另查未预料维度是否被共用证据带动。 |
| 冻结区间工具作为历史对照 | 对同一组已编码序数区间可给可复算历史结果；不是从原始材料到锚点的测量器。冻结对象和解释以基线考据为准，不改实现。 | 历史例中上界较高可以触发更深审查，但宽区间不证明高等级；即使已有最高端点锁住输出，其他维度缺证也仍需登记。 |
| 非补偿参考剖面或偏序比较 | 作为有独立比较价值的候选：不靠多数轻影响抵销严重限制，可保留不可比；不能从文献直接设定否决线。A04、A05。 | 检查剖面能否表述为共同方向，重大反向证据能否改变支持范围，以及结果是否随不可比处理或重复构念而反转。 |
| 分项量化＋程序触发的混合方案 | 原单位量化可解释规模，程序触发可隔离证据缺口；规则多可能过度转介或难以复核。此处不设触发阈值。O01–O03、A03、N03。 | 分别比较严重降级、未决/转介率和复核时间；报告主导原因，不让资料更多仅因记录条目增加而升档。 |
| 加权加总的量化对照 | 不作为当前默认方法。只有证明基数尺度和补偿权衡后才值得作为比较基准；直接给 L0–L3 编号加权无法支持表达的稳健性。O03、A04。 | 比较任何采用的保序重编码、独立证据合并与假设扰动；出现排序倒转须说明是测量偏差还是明确允许的权衡。 |

后续获准时预先锁定样例、预期、分歧处理和复核分母；按共享政策事实、版本、比较基准及锚点来源等场景族隔离锚点开发和独立留出。参考结果应由未参与锚点修订的来源或合规评审另建，不能拿同一规则产生的标签作真值。列出逐级交叉表、相邻及跨两级分歧、严重影响被降级的定向分歧、未决/冲突/不适用数量与分母，以及追溯缺陷和复核耗时。有足够类别和独立单元后再决定一致性统计与不确定区间的具体形式；采用加权 κ 时同时报告权重、原始分歧及两侧边际。未来考察敏感性时区分测量误差、基准变更和效果异质性；有共同原因的输入应联动，不用独立扰动代替。A06、A08、A09、V01、V02、N01、N03。

## 局限

- 资料能够支持定义与比较设计，尚不能确定锚点是否足以覆盖实际规制、构念之间是否在现场可独立观察、什么程度的一致性或严重降级率可接受，也不能说明哪一种候选方法实证表现更好。
- O01–O03、A01–A03 的程序和 A10 的研究源自不同监管环境；A06、N01–N03 的效度或计量概念跨域借用。尤其缺少直接说明小组织中如何观察可逆性、残留后果和隐性群体影响的一手证据。此三项应优先纳入后续边界草案和将来经授权的证据核对。
- 摘要限定了 A06、A10、V01、V02 的主张力度；未以工作论文的不同样本代替 A10 期刊版。定向检索没有系统检索或质量双编码的覆盖程度，亦不能作为已获独立复核的证明。
- 本批交付供第一阶段独立技术复核；未执行模型、样本评分、构造实验或真人研究，没有产生验证结果、参数、分级函数或科学验收结论。
