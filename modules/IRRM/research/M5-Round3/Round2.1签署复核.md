# Round 2.1 正式交付复核（尚未签入）

原 [PR #19](https://github.com/qingranawa/M-RIA/pull/19) 目标 IRRM/dev，开放、非草稿、未合并，当前头仍为 fc4b627b6c304508c27c3d1e831e766b93b2d0eb。 [远端 GitHub Actions](https://github.com/qingranawa/M-RIA/actions/runs/50650501385) 的 Ubuntu、Windows 都成功，仅适用于原头。

独立新检出复核：
- 交接包 SHA-256 7d62680e8fd77272639042d3f070107f70fcdf5d9ed08f12a30da689df0f9c82，补丁 SHA-256 627550939b6f1360f059abe3d820c21ffaa6d1f0d87fe30fa479af70f6da8baa。
- 已通过索引检查与实际应用，精确树 81d1a0023e0c4b76998342c694ef6da481d60659。独立重跑 14 项测试均过，新两份诊断 JSON 逐字节一致，包内前次最终完整冻结回归凭据、研究与签署说明也已对照。补丁目标树不是签名提交 SHA。
- 当前环境没有可确认的已配 GPG 或授权 GitHub CLI。不能生成冒名签名，不读取密钥，不增未签名提交，不重写原四提交；新签署也不能给旧历史追溯补签。
- 维护者使用已有受信 GPG 环境：先正常 fetch 原工作分支，在干净且仍等于上述原头时核补丁 SHA-256，git apply --check --index，再用 git apply --index 应用；校验 git write-tree 等于上述预期树。然后用 git commit -S 与 git verify-commit HEAD，并确认提交树。正常推原分支、确认 GitHub 签名与新 SHA 对应的 Ubuntu/Windows CI，再做正式交付复核；工作区或原头变了则停止，不能靠强推解决。
- Round 3 在独立 IRRM/dev 工作基线，Round 2.1 仅保留本复核记录和证据指针，未并入旧工作资料。
