# 治理检查

`python -m engineering governance` 检查机器登记的系列、历史映射、提案路径及版本、模块入口、状态及关联审议路径、依赖提交与文件、模块 formal 文件和 Markdown 本地路径。`python -m unittest engineering.governance_test` 执行正向及负向用例。CI 的 PR 上下文同时检查 head 和 base；本地可用 `--head` 与 `--base` 指定。

机器登记见 [governance_registry.json](governance_registry.json)，变更时应同步维护[系列](../docs/governance/series.md)、[提案](../docs/governance/proposals.md)和[审议状态](../reviews/STATUS.md)。历史完整性由 `baseline_anchor.py` 与 `baseline_check.py` 独立检查，不能通过更新登记册掩盖差异。自动检查只能验证登记字段和文件存在等结构条件；无法证明研究科学性、裁定真实性、授权或裁定内容与成果一致，不能替代人工独立审阅。Markdown 检查本地目标路径及页内标题锚点，不验证外部网页或引用文本真实性。

例外须按[分支管理](../docs/governance/branch-management.md)经有权主体书面批准并留存记录；自动分支检查仍会失败，须由审议者核对例外及实际 CI 处置。治理迁移、模块研发、模块到 release、release 到 main 和 main 向模块同步均有明确路径。已有改革前 PR #3 保留原目标，其例外和迁移不由本检查自行批准。
