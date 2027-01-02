# 参与研发

开始工作前阅读 [研发治理](governance/README.md)、[工程指南](docs/architecture.md)、[模型与变量](docs/model.md) 和 [数据管理](docs/data-management.md)。规范变更通过新研究提案及独立审议完成，保留原始冻结文件和验收材料。

## 开发与提交

1. 核对当前分支和未提交的内容，在冻结目录之外完成工程变更。
2. 记录变更范围、运行环境、命令、原始输出和未验证事项。验收须核对实际结果。
3. 明确标记构造测试数据。提交前检查文件、日志和附件，确保不含真实案件、评审员身份、凭证或未解盲数据。
4. 在 PR 中说明变更类别、规范影响、基线一致性、验证结果、风险和未完成事项。普通工程由负责人直接批准，无须重复行政登记；科学研究按适用审议要求执行。

工程验收、真实试评授权、实证验证和正式发布分别办理。

### 项目维护者的提交身份

在本仓以清然身份提交时，使用 `清然 <github@qingran.vip>`；`qingranawa` 是对应的 GitHub 账号，不用作 Git 作者名。其他贡献者使用自己的真实提交身份。在本仓设置身份即可，不改全局配置：

```sh
git config --local user.name '清然'
git config --local user.email github@qingran.vip
```

[`.mailmap`](.mailmap) 仅统一支持该文件的 Git 工具所显示的历史身份；它不会改写提交、签名或标签，也不会给旧邮箱补做 GitHub 账号认证。

项目采用分域许可：软件源代码、参考计算引擎及测试和自动化工具适用 [Apache-2.0](LICENSE)，原创研究报告、模型规范、测量手册及项目文档适用 [CC BY-SA 4.0](LICENSE-CC-BY-SA-4.0)。贡献者提交材料时须确保有权按相应许可证授权；第三方材料须保留原有版权及许可声明。具体适用范围见 [README](README.md#许可证--licensing)。

分支归属、分级验收及提案编号见[模块化研发治理](governance/README.md#模块化研发治理)。

运行 `python -m engineering governance` 和 `python -m unittest engineering.governance_test` 检查治理结构；校验边界和分支路径规则见[治理检查说明](governance/quality-gates.md)。

## 跨分支固定对象复演

跨模块候选若锁定独立研发分支的 Git 对象，普通全引用克隆可取得该历史；非浅单分支克隆仍可能缺件。以候选锁登记的提交、路径、文件模式、blob 和 SHA-256 为准，从本仓官方远端补取精确提交，不使用随分支更新的源码替代，也不自动重写锁。

JR02 v0.6 工程候选脚本位于 `JIRRM/dev`，由 [PR #239](https://github.com/qingran-meow/M-RIA/pull/239) 合入固定候选 `6a270b39c69397914a97a475a97ff046db6049ba`。`main` 的工作树不包含 `v0.6` 脚本；补取共享 Git 对象并不会切换工作树。共享准入源来自 JIRRM 固定基线，共享账本来自已合入 ENG/dev 的 #223。

以下命令从当前仓库根目录开始，使用 Python 3.10 或更高版本（macOS、Linux 或 Windows Git Bash）；如本机命令为 `python3`，将示例中所有 `python` 命令换为该解释器。每一步通过后再继续。先选择未占用的独立工作树路径（下例为 `../wt-jr02-v06`），检出固定候选而非跟随变动分支；随后才补取共享依赖对象。浅克隆如缺少校验所需祖先历史，应先补齐原始历史，不能跳过祖先或摘要校验。候选变更须同步更新固定提交及对应复演依据。

```sh
git remote get-url origin  # 核对为 qingran-meow/M-RIA 官方仓库
git fetch --no-tags origin 6a270b39c69397914a97a475a97ff046db6049ba
git worktree add --detach ../wt-jr02-v06 6a270b39c69397914a97a475a97ff046db6049ba
cd ../wt-jr02-v06
test "$(git rev-parse HEAD)" = 6a270b39c69397914a97a475a97ff046db6049ba
test -f research/JIRRM/proposals/R-JR02-001/v0.6/verify_dual_objects.py
test -f research/JIRRM/proposals/R-JR02-001/v0.6/check_candidate.py
test -f research/JIRRM/proposals/R-JR02-001/v0.6/test_dual_objects.py
test -f research/JIRRM/proposals/R-JR02-001/v0.6/test_candidate.py

git fetch --no-tags origin fc1c6e6cc68625f0ae7f9e29de25a17e8fa29b57 0612dd7b8b3f820ead9b2db212092ed297c755eb
git ls-tree fc1c6e6cc68625f0ae7f9e29de25a17e8fa29b57 -- engineering/autonomous_research.py
python -B research/JIRRM/proposals/R-JR02-001/v0.6/verify_dual_objects.py
python -B -OO research/JIRRM/proposals/R-JR02-001/v0.6/verify_dual_objects.py
python -B research/JIRRM/proposals/R-JR02-001/v0.6/check_candidate.py
shared=$(mktemp -d)
git show 0612dd7b8b3f820ead9b2db212092ed297c755eb:engineering/autonomous_admission.py > "$shared/autonomous_admission.py"
git show fc1c6e6cc68625f0ae7f9e29de25a17e8fa29b57:engineering/autonomous_research.py > "$shared/autonomous_research.py"
export JR02_SHARED_ADMISSION="$shared/autonomous_admission.py" JR02_SHARED_LEDGER="$shared/autonomous_research.py"
cd research/JIRRM/proposals/R-JR02-001/v0.6
python -B -m unittest -q test_dual_objects test_candidate
python -B -OO -m unittest -q test_dual_objects test_candidate
```

账本的固定 blob 为 `66e96dd846265f457631dd4a86923cbbf617e087`，SHA-256 为 `8d3b4b1b63c81c53c61ccfcfc34aabb522ed65bb7c43821969d08dd3c7026a40`；准入源 SHA-256 为 `47cdc4d014c615d81076b9ac64d6a71caf1470e20b440bf5147e839167204474`。双对象验证器仍独立验证全部固定输入及现行映射；缺件、摘要不符或来源偏移均保持拒绝。实际复演见 [PR #239 技术复核](https://github.com/qingranawa/M-RIA/pull/239#discussion_r5074236196)。预期是工程输入验证和构造测试通过、候选状态未启动；不产生研究派发、计量收据或科学验收。
