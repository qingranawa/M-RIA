# Agent 协作规范

遵守 [参与研发](CONTRIBUTING.md) 和 [仓库治理](governance/README.md)，科学研究、冻结原件及发行验收要求保持不变。

## Git 提交身份与签名

- 执行清然授权的项目维护提交时，Author 与 Committer 均使用 `清然 <github@qingran.vip>`。`qingranawa` 是 GitHub 账号名，不作为 Git 作者或提交者姓名。
- 提交前核对远端归属、目标分支及工作树，并以 `git var GIT_AUTHOR_IDENT`、`git var GIT_COMMITTER_IDENT` 验证两种实际身份；发现局部 Git 配置或环境变量覆盖时先纠正，再提交。
- 保留项目现有签名、质量检查及发布要求。明确要求 OpenPGP/GPG 的场景不得用 SSH 替代；允许 SSH 时须实际验证签名。不得为了完成提交而关闭签名、替换未获授权的密钥或绕过质量门禁。
- 提交后运行 `git log -1 --format='%H %an <%ae> | %cn <%ce> | %G?'`、`git verify-commit HEAD`，并核对推送后的 SHA、GitHub 账号关联及签名验证状态。
- 真实其他贡献者、自动化机器人以及平台生成的合并提交保留实际身份，不将其伪装为清然。历史记录、签名和标签不得未经授权重写。
- 同时遵循本机共享 Agent 规范 `~/.agents/git-workflow.md`（Windows 为 `%USERPROFILE%\.agents\git-workflow.md`）；项目更严格的规定优先。
