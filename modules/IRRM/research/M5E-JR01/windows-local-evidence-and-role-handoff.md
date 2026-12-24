# GJ-1 本机证据及角色交接执行单

**仅为执行辅件，不更改冻结规范、准入判据或权限。** 已有负责人报告 PREP-02 Windows 终端 PASS。仍需找到原始文件并独立核验；RP-006 本机回归另外登记。本轮未取得本机原件，也未启动真实评分。Windows/Ubuntu Actions 成功不等于本机验收。

## 1. 找原件，再补跑缺项

1. 在获准 Windows 本机的项目目录及受控档案内找旧 `windows_preflight`。分别检查 PREP-02 正常与继承优化设置的记录、RP-006 本机控制台记录。不要从截图、CI 工件或转述重建 `stdout.bin`、`stderr.bin`、`result.json`，也不要覆盖现有目录。
2. 独立核验已有原件的命令、平台、退出码、生成时间、可信摘要及直接和后代断言探针；若符合 [PREP-02 指南](../../../../research/PREP-02/README.md) 则保留，不重跑。同样独立核验 [RP-006 v0.2](../../../../proposals/RP-006/v0.2/README.md) console 与来源。两个项目可分别关闭，不以一项 PASS 代替另一项。
3. 尚缺的在实际、获准的 Windows 本机运行。用包含本工具及 v0.0.2 Git 对象的正常检出（若为浅克隆，先取得已验收 `release/v0.0.2` 历史）。Python 3.10+、Git，原始字节取自固定提交 `a47c16077f3a48ed6dd15b3e527d3dfd865ff296`，不使用当前工作树中可变的冻结文件。输出置于非仓库、授权人员才可访问的全新目录。

在仓库根目录从 Windows PowerShell 运行：

```powershell
$out = Join-Path $env:LOCALAPPDATA ("M-RIA-evidence-" + (Get-Date -Format "yyyyMMdd-HHmmss"))
py -3 -B engineering/irrm_windows_evidence.py capture --out $out
if ($LASTEXITCODE -ne 0) { throw "验收采集失败：保留本次证据，不覆盖重跑" }
py -3 -B engineering/irrm_windows_evidence.py verify --bundle $out
if ($LASTEXITCODE -ne 0) { throw "完整性核验失败：不关闭事项" }
Get-FileHash -LiteralPath (Join-Path $out "manifest.json") -Algorithm SHA256
```

若只有个别记录缺失，将 `--check prep02-normal`、`--check prep02-inherited-oo`、`--check rp006` 按实际需要加在同一条 capture 命令后。没有 `py` 时用该机验证过的 Python 3.10+ `python`，不打开参数自由执行接口。不同尝试用新目录。时间、平台和进程优化设置取自实际运行。采集工具只运行固定的已冻结构造入口：

| 目录 | 启动参数 | 原件和核对点 |
| --- | --- | --- |
| `prep02-normal` | `preflight.py --out frozen-output`；启动器继承 `PYTHONOPTIMIZE=0` | `frozen-output` 的三份未编辑原件；直接/后代优化级别 0、失败断言退出码 1、事件实际触发 |
| `prep02-inherited-oo` | `-OO preflight.py --out frozen-output`；启动器继承 `PYTHONOPTIMIZE=2` | 三份独立原件；启动器 2、验证子进程和后代为 0，断言仍触发；同一冻结输出 |
| `rp006` | `validate_joint.py`；`PYTHONOPTIMIZE=0` | 单独保存启动器 stdout/stderr 原件；控制台逐行对应冻结预期，CRLF 只在比较时归一 |

归档本次完整目录，包括各运行出口和 `manifest.json`。采集失败时保留失败的输出及 manifest，不填合成 PASS；新尝试另编号。由操作人使用已授权受控渠道，将 manifest 的 SHA-256 与原封目录交独立核验者。核验者从两边比对摘要与冻结树，用 `verify` 复核文件及目录范围、字节、stdout 预期、断言探针和冻结记录 UTC 是否位于本次启动/结束区间；另记实际获准设备、操作者/核验者分离、取得时间、完整性和例外。**程序只核对文件一致性，无法证明物理来源、人员身份或授权**。看到 `WINDOWS_CANDIDATE_PENDING_INDEPENDENT_REVIEW` 仍然没有独立验收；未核验、缺项或同人自核均不关闭。输出目录、设备/人物/机构身份不推送 Git。操作授权之外不访问真实案例。

开发机复验仅可加 `--portable-smoke`，得到 `PORTABLE_SMOKE_ONLY`，无论该开发机是否 Windows 都不计本机证据。该选项只验证采集链路。两种模式均返回 `local_windows_verified=false`、`gj1_passed=false`、`real_trial_authorized=false`。核验工具没有启动或审批操作。

## 2. 把现有空白模板交给对应真人

参照 [GJ-1 准入与证据索引](../../../../docs/gj1.md)、[工作包目录](README.md) 和 [PREP-02 操作材料](../../../../research/PREP-02/README.md)，原表内填实际记录。下表只说明需要交回什么，不代填方案或签名。真实原件始终由有权保管人放在受控区。

| 第一接手人 | 请求清单（空白待填；不在 Git 填姓名或地址） | 核验后才可前进 |
| --- | --- | --- |
| 组织有权代表、资料保管人 | 使用范围编号、限定目的/人群/材料、允许处理阶段与工具、同意和撤回终止条件、访问获准角色、日期、有效期限和哈希 | 保管人独立核对实际许可只覆盖征集/筛查还是准许其他环节。未获准不联系、收件或评分；受理许可不等于 GJ-1 |
| 组织获准的协调员 | PREP-02 初筛表与单案证据包；记录截止版本依据、入排及原始分母、候选队列、同一事项重提/关联簇原因、撤回变化 | 保管者从原件核对校准与验证的案件 ID、关联簇均不重叠。两队列分别锁定与受理，保留不纳入或退出理由；历史结局不进入盲评包 |
| 评审组联络人与独立保管者 | 真实模型组至少 3 人、另独立参照组至少 3 人；每一角色的同意、能力、回避及培训凭据，协调员和保管者不代评 | 保管者在实际权限账号用合成或另行获准的训练例做 AB、BA 两次顺序演练，记录实际顺序与可见性、重复访问和偏差；首次所有记录和参照组不可见结果必须独立复核 |
| 统计与研究负责人、独立复审者 | 使用 RP-006 候选计划与项目执行工作包，回传经独立审议锁定的方案版本/摘要；登记队列及精度、参数网格/损失/并列规则、样本最低值、两类待决上限、预算、停止条件 | 不为缺样本降低门槛，不用既有 10–20 案初期目标替代确定样本量，先实录预登记再冻结分配。验证数据留存独立保管直至 GJ-2 |
| 有权启动裁定主体 | 回传绑定真实许可、计划版本/摘要、适用案件及独立核验意见的正式 GJ-1 裁定，注明有效时间、限制和停止条件 | 在有效裁定和真实准入要求存在前不分配真实评分。GJ-2、解盲、GJ-3 不合并为这一步 |

空白交接回执只在受控区填写：`事项 / 已有或待补 / 许可范围 / 受控索引 / 原件 SHA-256 / 实际时间与时区 / 责任角色 / 独立核验角色 / 缺项或例外 / 有效期 / 决定所依证据`。这不是自动核验字段；不同事项分别记录。两项本机检查完成也不代表组织许可、隔离或真人评审已落实。暂未对外联系或处理真人材料。

## 3. 非本机环境的工程复验

2026-12-25 在可用 Mac（macOS 15.8.3 x86_64、Python 3.11.18）以 `IRRM/dev@6bc60a79dc67fc6e9cb9d6ebb5a52d3cfe567551` 的采集器，按固定输入提交 `a47c16077f3a48ed6dd15b3e527d3dfd865ff296` 运行 `capture --portable-smoke` 和 `verify`。PREP-02 正常、继承 `-OO` 与 RP-006 三项均退出 0，匹配冻结构造输出。PREP-02 两种模式的直接和后代探针均在优化级别 0 实际触发失败断言。另对采集器、资源清单与收据导入运行 37 项单测，全部通过。

同一检出提交的 [托管构造验收](https://github.com/qingranawa/M-RIA/actions/runs/51577998417) 提供 [Ubuntu 原始制品](https://github.com/qingranawa/M-RIA/actions/runs/51577998417/artifacts/17764368639) 及 [Windows 原始制品](https://github.com/qingranawa/M-RIA/actions/runs/51577998417/artifacts/17764388394)。核对服务端 ZIP SHA-256、ZIP 完整性、本次检出树 `f67a48473e89bd0d9c53dc60a28d0a523b1daff2` 及两边冻结原件 331/331。Mac 与两个托管平台的 PREP-02 13 个功能字段逐值一致，三项 stdout 在仅将 CRLF 转为 LF 后逐字节相同、stderr 均为空。保留未归一的原始输出，不把运行环境元数据差异抹去。

这组对照支持冻结输入和构造程序的跨平台工程等价性。托管 Windows 制品声明 `HOSTED_PORTABLE_ONLY`，Mac 证据声明 `PORTABLE_SMOKE_ONLY`；两者都不证明项目指定 Windows 实机的来源、原件保管或核验者独立性。该机离线时可先用上述对照确认工程链路，不重复消耗托管资源；恢复后仍按第 1 节找真实原件，只补跑缺项。改用其他设备作为正式证据须另按现行协议审议。组织许可、真实案件、真人、实际盲评隔离、预登记与 GJ-1 正式裁定不因工程复验通过而改变。
