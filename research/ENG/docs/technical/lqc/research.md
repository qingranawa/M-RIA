# MQG / LQC 技术调研与工具选型

## 研究问题

在不改变科学协议和冻结原件的前提下，哪些中文和英文写作问题值得由可复现的机械检查提醒，哪些只能由读过证据的人判断？

## 现有机制

调查锚点：主线 [ae3254b](https://github.com/qingranawa/M-RIA/tree/ae3254bfe8eb6e981f35eab3f4f346fc86ec0caa)，原型从工程分支 [9bdd2fe](https://github.com/qingranawa/M-RIA/tree/9bdd2fe57d9f93bf6504f2d8a1ad7dbc188a6ba9) 独立开展。

- [CI 清单](../../../../../docs/ci/checks.md)与[验收矩阵](../../../../../engineering/ci/acceptance-matrix.json)：DCI-01 检查 Markdown，DCI-02 检查术语，DCI-03–06 检查编号、引用、链接与版本冻结。DCI-07–10 处理数字与统计构件映射、章节、追溯图和可复现打包。
- [当前文档工作流](https://github.com/qingranawa/M-RIA/blob/ae3254bfe8eb6e981f35eab3f4f346fc86ec0caa/.github/workflows/docs.yml)调用研究文档检查，另有受控轻量治理路径与外链 advisory。[检查实现](../../../../../research/validation/docs_check.py)能认出明确证据 ID 和统计占位符，不能判断某段结论是否以修辞回避证据。
- [发行说明规范](https://github.com/qingranawa/M-RIA/blob/ae3254bfe8eb6e981f35eab3f4f346fc86ec0caa/docs/governance/review-management.md#github-release-发行说明规范)已要求保留实质限制、避免防御型括注和夸大。LQC 把其中可机械定位的一小部分落实为提示，不重复术语字典及完整性检查。
- [冻结基线](../../../../../engineering/baseline_registry.json)、[数据管理](../../../../../docs/data-management.md)及 [RP-006 候选协议原件](../../../../../research/IRRM/proposals/RP-006/v0.2/README.md)继续掌管原件、授权、统计与正式研究。LQC 不判断模型通过、不改科学阈值、不重写历史。

## 工具比较

版本与维护状态以 2026-12-24 查得的上游正式发行、标签和仓库元数据为准；有维护活动不等于中文成熟。没有运行第三方工具或模型比较实验，下表的准确性栏是适用性判断，不是评测排名。

| 工具 | 英文与中文适配 | 定制和输出 | 运行、许可、维护 | 本项目选择 |
| --- | --- | --- | --- | --- |
| Vale | 英文写作规则和标记作用域成熟；中文可自建字面规则，用 nonword 避免默认词边界假设。现成中文语义覆盖未证实。 | YAML 模式、作用域、JSON；支持规则测试。 | [MIT，v3.33.1](https://github.com/vale-cli/vale/releases/tag/v3.33.1)，2026-12-22 发布；Go 二进制会带来版本与样式包固定成本，无逐样本 API 费。样式包分别核对许可。 | 首选替代执行器，等现有规则与中文 span 实测后再引入。 |
| textlint | 英语有社区规则；可解析 Markdown/纯文本并运行中文自编规则。规则生态不保证对中文防御性表达有效。 | Node AST、插件、规则和格式化输出；词典与上下文可定制。 | [MIT，v16.2.1](https://github.com/textlint/textlint/releases/tag/v16.2.1)，2026-12-24 发布；该[版本声明](https://github.com/textlint/textlint/blob/v16.2.1/packages/textlint/package.json) Node 22.12+。锁定插件与依赖，不能信任 PR 自带插件。 | 若日后需要更完整 Markdown AST 或已有 Node 写作链，再与 Vale 对照。 |
| proselint | 英语惯用法与写作启发式；未发现通用中文规则库。 | CLI JSON、逐规则开关，规则可扩展；不以长上下文推断证据强度。 | [BSD-3-Clause，v0.16.0](https://github.com/amperser/proselint/releases/tag/v0.16.0)，2025-11-14 发布；镜像 2026-09-04 仍有推送。该版 [Python 3.10+ 与 RE2 依赖](https://github.com/amperser/proselint/blob/v0.16.0/pyproject.toml)。 | 作英语对照工具；不作唯一双语扫描器。 |
| LanguageTool | [官方列出英语及中文支持](https://help.languagetool.org/hc/en-us/articles/39254526141463-What-languages-does-LanguageTool-support)；有[中文模块](https://github.com/languagetool-org/languagetool/tree/v6.8/languagetool-language-modules/zh)，不可把语法命中当结论评价。 | 本地 Java、规则 XML、结构化 API；适于拼写和语法，不适于证据外推的真值判定。 | [LGPL-2.1-or-later](https://github.com/languagetool-org/languagetool#license)核心；[v6.8 标签](https://github.com/languagetool-org/languagetool/tree/v6.8)可查，发行 API 未给 latest，仓库 2026-12-24 有活动。源码构建声明 Java 17；第三方资源各查许可。[公共 API](https://dev.languagetool.org/public-http-api)不允许自动化请求。 | 若确需一般语法，对授权文本本地自托管；CI 不向公共 API 发文档。 |
| LLM 语义复核 | 可读双语上下文、比较同义改写与论证跨度；会误判严谨限定或缺失上下文。 | 固定模型/提示版本、引文与举证建议、结构化各类风险。输出不完全确定，必须允许弃权。 | 版本变化、延迟和按输入/输出计价；还要评估提供方条款、数据边界、保留与预算。本轮 0 次外部请求。 | 只在另行批准的手动复核中辅助，永不单独阻断，不当作者鉴定或科学裁定。 |
| 本地标准库原型 | 双语窄模式与码点定位；漏掉同义、近重复和跨句推断。 | Python 确定性 JSON，独立语料、可重放。 | 沿用项目 Python，0 新依赖，0 外部请求；语料与规则本仓维护。 | 推荐先做本地编辑辅助，再以证据决定影子试点。 |

主要文档：[Vale 作用域](https://vale.sh/features/markup)、[Vale existence](https://docs.vale.sh/checks/existence)、[textlint 项目及规则接口](https://github.com/textlint/textlint)、[proselint 使用指南](https://github.com/amperser/proselint/blob/v0.16.0/README.md)、[LanguageTool 源码及 API](https://github.com/languagetool-org/languagetool)。LLM 的位置、冗长度和自偏好问题见 [Zheng 等，2023](https://arxiv.org/abs/2306.05685)；基于表单的评测思路见 [Liu 等，2023](https://arxiv.org/abs/2303.16634)。这些实验不证明在 M-RIA 文档上的效度。

## 取舍

- 机械规则优先发现句式信号，但 LQC 的对象是读者能否找到结论、依据和适用范围，不是某个词出现与否。标题套话、中文词表和英文语法不能代替上下文验证。
- 将语义问题分成校核单位：原主张、给出的证据、缺失的条件、负责裁定的人。没有证据槽位而同一句出现“构造测试证明所有真实组织有效”，只能建议核对，不等于认定实际结论造假。
- 人工优先检查“看起来很严谨但证据不支持”的错误。对于中文或英文中必要的缺证、不确定性、风险、许可限制、法定免责声明，提示不得要求删除真实限定。

## 局限

工具尚未在同一真人标注集上开展正面对比。原型在冻结样本上的初筛结果见[验证报告](validation.md)；能抓字面模板而不能可靠抵抗改写。现阶段不推荐将任一工具设为生产级必需状态。
