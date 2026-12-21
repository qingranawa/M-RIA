# PR #15 开源基础设施变更范围及待审例外

日期：2026-12-14。状态：待独立审议；本记录不是正式裁定或合并授权。

## 原因与范围

[PR #15](https://github.com/qingranawa/M-RIA/pull/15) 补充公开项目文档、引用、复现入口、安全政策与社区协作文件。该变更不涉及模型算法、冻结基线、实证研究状态或正式成果发布。现有自动门禁不允许 docs/open-source-readiness 直接指向 main，因此登记仅供本 PR 提交审议的限定例外，不改变其他分支规则。

允许的变更路径（精确匹配）：

- `.github/ISSUE_TEMPLATE/bug_report.md`
- `.github/ISSUE_TEMPLATE/config.yml`
- `.github/ISSUE_TEMPLATE/feature_request.md`
- `.github/ISSUE_TEMPLATE/research_feedback.md`
- `CITATION.cff`
- `CODE_OF_CONDUCT.md`
- `README.en.md`
- `README.md`
- `SECURITY.md`
- `docs/governance/pr-15-open-source-readiness.md`
- `docs/quickstart.md`
- `engineering/governance_registry.json`

## 责任与验证

维护者提出公开项目补充及修复要求；提交者记录范围与实际验收证据。独立审阅者须核实变更路径、文档准确性、治理检查结果与适用验收要求，有权主体另行决定是否合并。例外关闭后立即失效，不适用于同名分支的新 PR。

原始 CI：[Run 49275425294](https://github.com/qingranawa/M-RIA/actions/runs/49275425294)。Ubuntu 失败制品显示治理检查输出为“PR 目标与分支归属不匹配，例外须经书面审议”，34 项治理负向测试通过。Windows 在相同步骤失败。修订后须核实新 HEAD 的 CI 与独立审阅结果。

两份许可文本已与 SPDX license-list-data 原文逐字核对一致；第三方权利、全部历史和归档审计尚未完成。公开安全审计及正式发布授权不得由本例外替代。
