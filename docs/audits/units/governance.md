# ENG-002：工程治理与基线单元

审计基准 `8f1306406757b27118dafba798c40e8147e790dc`；Linux Python 版本与采集命令、退出码见 `../evidence-governance/environment.json`。本文件仅是单元记录，整体结论由总报告综合。

2026-11-28 补充：G-02 的候选工作流已固定经官方上游查询的完整 SHA；G-01 仍需管理员处理。详细当前状态见 [集中补正记录](../ENG-002-candidate.md)。下列保留原基准审计记录。

## 对照与覆盖

| 要求 | 结果 | 证据及限度 |
|---|---|---|
| 历史迁移快照路径、blob、模式及 SHA-256 | PARTIAL | `engineering/baseline_anchor.py:10,48` 把迁移提交的四个目录 Git 树与 HEAD 和登记摘要比较；实际运行结果见 `../ENG-002-evidence/0.stdout`：331/331，失败 0。独立临时 Git 仓库负例见下。尚未独立人工逐一确认 331 个路径的研究状态。 |
| 工作树冻结文件内容与清单、ZIP CRC | PARTIAL | `engineering/baseline_check.py` 对登记文件算摘要，并检查 SHA256SUMS 及 ZIP CRC；已有运行证据不代表验证 ZIP 来源、真实性或签名。注册表和检查器仍处于同一仓库。 |
| 删除、替换、文件模式、同步改登记 | PASS | 独立 `../tests/test_anchor_independent.py` 创建真实临时 Git 迁移提交，提交文件删除、替换且同步登记摘要、模式改变；检查器均拒绝。删除登记条目也拒绝。Linux 下普通和 `-OO` 均 5 项通过，见 `../evidence-governance/anchor-test{,-oo}.stderr` 和退出码文件。测试使用 unittest 断言；Windows 文件模式用例会跳过。 |
| 优化模式断言保护 | PARTIAL | `engineering/regression.py:57` 用明确的 subprocess 探针检查直接和后代解释器 `optimize=0`，且验证 `AssertionError` 与退出码；通过环境 `PYTHONOPTIMIZE=0` 启动被测脚本。显式 `-O/-OO` 的子进程可覆盖环境变量，后续冻结脚本变动须重查，探针不是对所有可能后代的实时监控。 |
| 实际输出、退出码及证据 | PARTIAL | `engineering/regression.py` 保存 stdout/stderr、退出码和摘要；比较标准输出与冻结报告。测试成功条件未要求 stderr 为空，需人工审视原始 stderr，不能把输出比较当作语义证明。 |
| CI Linux、Windows | PARTIAL | GitHub API 查询 [46003948982](https://github.com/qingranawa/M-RIA/actions/runs/46003948982) 显示基准 SHA 两平台作业及各步骤 success；`../evidence-governance/github-2.stdout` 是响应，未核实下载的 artifact 内容。用户本地 Windows 原始记录未核实。 |
| 工作流权限和供应链 | PARTIAL | `.github/workflows/acceptance.yml:9` 仅授予 contents:read；引用 checkout@v4、setup-python@v5、upload-artifact@v4 为可移动标签，非不可变 commit SHA。未验证第三方 action 的源码及运行时供应链。 |
| main 保护与实际治理 | FAIL | 见 G-01。分支 API 返回 protected=false；详细 protection 和 rules API 返回 403，故不推断 rulesets 全部状态。 |

## 发现

### G-01 — P1：main 分支传统保护未启用；独立审阅和检查未受该保护强制

依据：`docs/audit-eng-001-corrections.md:16-17` 明确指出同仓库检查器需由受保护分支和独立审阅保护，并建议 PR 审查、Windows/Ubuntu 检查必过、禁止强推与删除。位置：GitHub main 的分支设置（非模型源码）。影响：对有写权限的主体，单纯依赖仓库内校验器无法保证变更必须经过独立审查和检查；是否存在其他 rulesets 未能通过 API 核实。复现：`gh api repos/qingranawa/M-RIA/branches/main`，实际返回 `protected: false`、`protection.enabled: false`，`required_status_checks.enforcement_level: off`（完整原始响应见 `../evidence-governance/github-0.stdout`）；预期为通过独立审阅和所需检查的保护策略。详细保护端点返回 403（`github-1.stderr`）；rules 端点返回 403，提示权限或计划限制。建议仓库管理员配置并验证 PR 独立审阅、两平台必需检查及禁止强推/删除，并核对 rulesets 和例外；本轮未更改仓库设置。严重度按工程交付治理阻断评估，并非断言已经发生篡改。

### G-02 — P2：工作流使用可移动 action 标签

依据：原 ENG-002 要求检查 Actions 供应链风险；位置 `.github/workflows/acceptance.yml` checkout@v4、setup-python@v5 和 upload-artifact@v4。最小条件：上游标签指向变化或上游账号被控制，后续工作流运行获得不同代码；实际配置未将这些 action 固定到完整 commit SHA。预期：审查过的不可变版本及受控更新。影响：构造回归环境可能被第三方代码改变；无证据表明目前发生入侵。建议维护者核对 action 来源并固定完整 SHA，建立更新和审阅机制。由于需要逐个核验可信上游提交，本次没有猜测 SHA 或声称已修复。

### 信任边界说明

对已提交历史树的独立锚定可以发现文件与登记摘要同步改变，但 `SOURCE`、检查器、CI 本身可随仓库变更而改变，因此其独立性不是抗有权同时修改全部控制的证明。应在受保护的外部审阅证据中保留迁移 SHA、登记摘要及工作流版本。工程验证不等于实证验证。

补充：`gh run download 46003948982 --repo qingranawa/M-RIA --dir /tmp/eng002-actions` 退出 1，获取 Ubuntu artifact 的存储服务返回 Forbidden；本次未能核验 artifact 原始文件。响应含临时签名 URL，因此不将该原始 stderr 纳入审计仓库。

2026-11-28 通过 GitHub 连接器重新只读查询：`branches/main` 返回 `protected=false`、`protection.enabled=false`；`branches/main/protection` 返回 403 “Resource not accessible by integration”，该连接器缺少管理权限；`rulesets` 返回 403，GitHub 提示升级 GitHub Pro 或将仓库公开以启用该功能。这里不建议为此公开仓库；管理员应按仓库隐私及适用订阅计划，通过具备管理权限的账户检查并配置保护。`rules/branches/main` 在该连接器被 URL 白名单拒绝，未取得有效规则列表。以上信息不证明所有外部组织级保护均不存在。
