# MQG / LQC v0.1.0 双语规则目录

允许真正影响决策的限定存在。优先把发现、证据、适用范围和下一行动写清楚；机器提示没有权力把“未验证”改成“通过”。

| ID | 判断目标 | 中文问题例／英文问题例 | 保留或转人工 | 原型 |
| --- | --- | --- | --- | --- |
| LQC-01 | 套话、模板开场 | 值得注意的是，这一点十分重要。／It is worth noting that this is particularly important. | “值得注意的是，Windows 有 1 项预期跳过”有实际信息；不因引导词而报警。 | WARN，窄整句 |
| LQC-02 | 防御性语言、同义免责声明叠列 | 不构成保证，不构成背书，不构成承诺。／Not a guarantee, not an endorsement, and not a commitment. | 科学效度、GJ-1 裁定、数据许可是不同边界；许可证、真实风险保留。若防御与实质内容混合则人工压缩而非删除。 | WARN，同一句至少三项不同泛化声明 |
| LQC-03 | 空洞总结、低信息结尾 | 综上所述，这为未来发展奠定了坚实基础。／In conclusion, this lays a solid foundation for future work. | 若同句真实报告数值、对照、失败于何处或下个决策，不判无信息。 | WARN，窄整句 |
| LQC-04 | 回避问题、没有承担判断 | 这一问题不宜一概而论，仍需结合实际情况综合研判。／It depends on the specific circumstances and should be considered in context. | “取决于是否在解盲前复核；该时间戳尚未取得”是必要的不确定性，保留。 | WARN，窄整句 |
| LQC-05 | 同义或字面重复 | 验证队列须隔离。验证队列须隔离。／The checker validates source hashes. The checker validates source hashes. | 引文、代码、版式表格、合法规范分节重复允许。跨段同义重复人工判断，不依长度惩罚。 | WARN，当前仅相邻相同句，至少 12 码点 |
| LQC-06 | 机械排比、过度结构化、不必要的否定式管理表述 | 三段并列反复描述同一个提交。／Separate bullets repeat policy, procedure and process without distinguishing tasks. | 正反例、三类研究边界、强制门禁和成熟文档模板属结构信息。合并重复行动，不删方法。 | 人工，不因否定词或列表数报警 |
| LQC-07 | 科学证据越界 | 构造测试证明该模型在所有真实组织中均有效。／Synthetic tests prove this model is effective in all real organizations. | “不能证明真实组织的有效性”写清边界；假设、不确定声明和问句不作为肯定断言。图表、上下文或真实授权证据由人核对。 | WARN，窄同句正向证据冲突 |
| LQC-08 | 虚假严谨、术语堆砌、无依据结论 | 使用四层动态多尺度矩阵递归校准，因而模型必然可靠。／Our robust multidimensional approach establishes reliability. | 术语在定义/方法/出处已有可核查意义时保留，不判断长度或形容词密度；要求模型、数据、误差和论证链。 | 人工；可选语义审核，默认关闭 |

每条 WARN 含句子原文位置与下一步建议，不给作者贴“AI 写作”标签。词语如“可能”“未取得”“预期跳过”“不代表”“尚待验收”、技术否定以及合法限制本身均不是缺陷。规则和豁免按版本评审，不更改冻结原文。
