# 治理检查

`python -m engineering governance` 核验系列状态及维护模块、提案和历史映射、版本目录、正式成果登记、依赖、Markdown 路径及标题锚点。`python -m unittest engineering.governance_test` 运行正常与负向用例。历史完整性另由 `baseline_anchor.py` 和 `baseline_check.py` 独立检查。

机器登记见 [governance_registry.json](governance_registry.json)。系列状态使用 `reserve`、`existing`、`approved` 或 `governance`；已存在模块须指向历史依据，新启动须在所属模块 reviews 登记结构化 `decision`，包含 id、status=approved、path、actor、date、scope。新提案按[提案管理](../docs/governance/proposals.md)登记全部版本、路径、系列及状态，并同步 Markdown 表。

`formal_results` 与提案登记分离。每项包含 `id`、`module`、`module_version`、`path`、`proposal`、`proposal_version`、`source_review`、`scope`、`baseline`、`dependencies`、`decision` 和 `files`。基线和依赖含 `commit`、`path`、`version`、`proposal`、`scope`；来源审议含 `status=accepted`、`proposal`、`version`、`path`、`actor`、`date`、`scope`，按来源版本独立登记，后续提案版本变化不覆盖原依据；裁定含 `id`、`status`、`actor`、`date`、`scope`、`path`；文件清单逐项含 `path`、`sha256`。全部 formal 文件须登记并核对摘要。当前真实登记为空，隔离测试不构成发布。

CI 从 PR 事件取得编号、状态、目标和实际变更路径，检查[例外登记](governance_registry.json)的范围及失效条件。PR #6 的例外为待审，只允许提交审议，不代表合并批准；关闭后失效。其他 PR 不继承。例外须按[分支管理](../docs/governance/branch-management.md)经有权主体审议。机器检查无法证实审议依据的真实性、科学性或授权，不能替代独立审阅；外部链接内容不由此验证。
